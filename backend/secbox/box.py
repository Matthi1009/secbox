"""Boxen verwalten: anlegen, starten, stoppen, Apps ausführen, Pakete installieren."""

import fcntl
import getpass
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable
from pathlib import Path

from . import SecboxError, bins, config, desktop, display, paths, pkgmanager
from .runtime import Runtime

LABEL = "secbox.managed=true"
CONTAINER_PREFIX = "secbox-"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
# Kennung des Leerlauf-Hauptprozesses, damit Auto-Stop ihn von Apps unterscheiden kann
IDLE_MARK = "secbox-idle"
IDLE_SCRIPT = f": {IDLE_MARK}; trap 'exit 0' TERM INT; while :; do sleep 86400 & wait $!; done"

Emit = Callable[..., None]


def validate_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise SecboxError("Name: nur Kleinbuchstaben, Ziffern und '-', max. 31 Zeichen")
    return name


def container_name(name: str) -> str:
    return CONTAINER_PREFIX + validate_name(name)


def host_user() -> tuple[str, int, int]:
    return getpass.getuser(), os.getuid(), os.getgid()


# ---------------------------------------------------------------- Abfragen

def _inspect(rt: Runtime, *ids: str) -> list[dict]:
    if not ids:
        return []
    out = rt.run("inspect", *ids).stdout
    data = json.loads(out or "[]")
    return data if isinstance(data, list) else []


def _memory_bytes(pid: int) -> int | None:
    """RAM über die cgroup lesen: kostet nichts, im Gegensatz zu `docker stats`."""
    try:
        with open(f"/proc/{pid}/cgroup", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("0::"):
                    rel = line.strip()[3:]
                    with open(f"/sys/fs/cgroup{rel}/memory.current", encoding="utf-8") as mf:
                        return int(mf.read().strip())
    except (OSError, ValueError):
        pass
    return None


def _describe(info: dict) -> dict:
    labels = (info.get("Config") or {}).get("Labels") or {}
    state = info.get("State") or {}
    running = bool(state.get("Running"))
    name = labels.get("secbox.name") or info.get("Name", "").lstrip("/").removeprefix(CONTAINER_PREFIX)
    return {
        "name": name,
        "image": labels.get("secbox.image") or (info.get("Config") or {}).get("Image", ""),
        "pkgmgr": labels.get("secbox.pkgmgr", ""),
        "pentest": labels.get("secbox.pentest") == "1",
        "shared": labels.get("secbox.shared", ""),     # leer bei Boxen aus Versionen vor 0.3.0
        "running": running,
        "status": state.get("Status", ""),
        "memory": _memory_bytes(state.get("Pid", 0)) if running and state.get("Pid") else None,
        "created": info.get("Created", ""),
        "exported": len(desktop.list_exported(name)),
        "commands": len(bins.list_wrappers(name)),
    }


def list_boxes(rt: Runtime) -> list[dict]:
    ids = rt.run("ps", "-a", "-q", "--filter", f"label={LABEL}").stdout.split()
    boxes = [_describe(i) for i in _inspect(rt, *ids)]
    return sorted(boxes, key=lambda b: b["name"])


def get_box(rt: Runtime, name: str) -> dict:
    cname = container_name(name)
    proc = rt.run("inspect", cname, check=False)
    if proc.returncode != 0:
        raise SecboxError(f"Box '{name}' gibt es nicht")
    info = json.loads(proc.stdout)[0]
    labels = (info.get("Config") or {}).get("Labels") or {}
    if labels.get("secbox.managed") != "true":
        raise SecboxError(f"Container '{cname}' gehört nicht zu secbox")
    box = _describe(info)
    box["user"] = labels.get("secbox.user") or host_user()[0]
    return box


# ---------------------------------------------------------------- Anlegen

def shared_dir(name: str) -> Path:
    """Gemeinsamer Ordner der Box auf dem Host, z. B. ~/secbox/kali (aufgelöst, ohne Symlinks)."""
    base = config.load()["shared_dir"] or str(Path.home() / "secbox")
    base = os.path.expanduser(base)
    if not os.path.isabs(base):
        raise SecboxError(f"shared_dir muss ein absoluter Pfad sein: {base}")
    path = Path(os.path.realpath(Path(base) / validate_name(name)))
    home = Path(os.path.realpath(Path.home()))
    data = Path(os.path.realpath(paths.data_dir()))
    # Kommas/Platzhalter würden --mount bzw. die Lösch-Ausnahme (find -path) verfälschen
    bad_chars = any(c in str(path) for c in ",*?[\\")
    # Nur unterhalb des eigenen Homes (keine Systemordner), nie das Home selbst und nie in oder über
    # den secbox-Daten (dort löscht `rm --purge` Box-Ordner)
    outside_home = path == home or home not in path.parents
    overlaps_data = path == data or data in path.parents or path in data.parents
    if bad_chars or outside_home or overlaps_data:
        raise SecboxError(f"Ungültiger gemeinsamer Ordner: {path}")
    return path


def _ensure_shared(name: str, user: str, path: str) -> None:
    """Legt den gemeinsamen Ordner und seinen Einhängepunkt im Box-Home an.

    Fehlt der Ordner, startet die Box nicht. Liegt er unter /home/<user> (meist), sieht die Box dort ihr
    eigenes Home: den Einhängepunkt legen wir selbst an, sonst erzeugt Docker ihn als root und er lässt
    sich später nicht mehr löschen.
    """
    if not path:
        return
    Path(path).mkdir(parents=True, exist_ok=True)
    # Liegt das Host-Home woanders (z. B. /var/home), ist der Pfad in der Box nicht im Box-Home:
    # dann legt Docker den Einhängepunkt im Container an, das ist harmlos
    prefix = f"/home/{user}/"
    if path.startswith(prefix):
        box_home = paths.box_home(name).resolve()
        target = box_home / path[len(prefix):]
        # Das Box-Home ist von der Box aus beschreibbar: nie einem Symlink nach draußen folgen
        if box_home not in target.resolve().parents:
            raise SecboxError(f"Ungültiger Einhängepunkt im Box-Home: {target}")
        target.mkdir(parents=True, exist_ok=True)


def workdir_for(box: dict, cwd: str) -> str:
    """Arbeitsordner in der Box: der aktuelle Ordner, wenn er im gemeinsamen Ordner liegt, sonst das Home."""
    shared = box.get("shared", "")
    if shared and cwd:
        real = os.path.realpath(cwd)
        if real == shared or real.startswith(shared.rstrip("/") + "/"):
            return real
    return f"/home/{box['user']}"


def build_create_args(rt: Runtime, name: str, image: str, pkgmgr: str, pentest: bool,
                      user: str, uid: int, gid: int, home: Path, shared: Path | None = None,
                      run_image: str = "") -> list[str]:
    """Argumente für `<runtime> create` (ohne den Befehl selbst).

    shared: gemeinsamer Ordner, in der Box unter demselben Pfad. run_image: tatsächlich gestartetes
    Image (beim Neuaufbau die Sicherung), image bleibt als Herkunft im Label.
    """
    args = [
        "create", "--name", container_name(name),
        "--label", LABEL,
        "--label", f"secbox.name={name}",
        "--label", f"secbox.image={image}",
        "--label", f"secbox.pkgmgr={pkgmgr}",
        "--label", f"secbox.pentest={'1' if pentest else '0'}",
        "--label", f"secbox.user={user}",
        "--entrypoint", "/bin/sh",
        "--security-opt", "label=disable",   # SELinux-Hosts (Fedora): sonst kein Zugriff auf Sockets
        "--mount", f"type=bind,src={home},dst=/home/{user}",
    ]
    if shared:
        args += ["--label", f"secbox.shared={shared}", "--mount", f"type=bind,src={shared},dst={shared}"]
    args += display.create_args(uid, gid)
    args += display.gpu_args()
    if rt.is_podman:
        args += ["--userns=keep-id"]
    if pentest:
        # Host-Netz + Raw-Sockets: nmap-SYN-Scans, Wireshark, Responder usw.
        args += ["--network", "host", "--cap-add", "NET_RAW", "--cap-add", "NET_ADMIN"]
        # Host-Hostname auflösbar machen (sonst warnt sudo bei jedem Aufruf)
        args += ["--add-host", f"{socket.gethostname()}:127.0.1.1"]
    else:
        args += ["--hostname", name]
    args += [run_image or image, "-c", IDLE_SCRIPT]
    return args


def _image_exists(rt: Runtime, image: str) -> bool:
    return rt.run("image", "inspect", image, check=False).returncode == 0


def _detect_pkgmgr(rt: Runtime, image: str) -> str:
    proc = rt.run("run", "--rm", "--entrypoint", "/bin/sh", image, "-c", pkgmanager.DETECT_SCRIPT,
                  check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SecboxError("Kein unterstützter Paketmanager im Image gefunden "
                          f"(unterstützt: {', '.join(pkgmanager.MANAGERS)})")
    return pkgmanager.from_binary(proc.stdout.strip().splitlines()[-1])


def create(rt: Runtime, name: str, image: str, pentest: bool, emit: Emit) -> dict:
    validate_name(name)
    image = image.strip()
    if not image or image.startswith("-") or any(c.isspace() for c in image):
        raise SecboxError("Ungültiger Image-Name")
    cname = container_name(name)
    if rt.run("inspect", cname, check=False).returncode == 0:
        raise SecboxError(f"Box '{name}' gibt es schon")

    emit("step", text=f"Image {image} wird geladen …")
    code = rt.stream("pull", image, on_line=lambda ln: emit("log", text=ln))
    if code != 0:
        if not _image_exists(rt, image):
            raise SecboxError(f"Image '{image}' konnte nicht geladen werden")
        emit("log", text="Download fehlgeschlagen, nutze vorhandenes lokales Image")

    emit("step", text="Paketmanager wird erkannt …")
    pkgmgr = _detect_pkgmgr(rt, image)
    emit("log", text=f"Paketmanager: {pkgmgr}")

    emit("step", text="Box wird angelegt …")
    user, uid, gid = host_user()
    home = paths.box_home(name)
    home.mkdir(parents=True, exist_ok=True)
    shared = shared_dir(name)
    _ensure_shared(name, user, str(shared))
    display.refresh_links()
    rt.run(*build_create_args(rt, name, image, pkgmgr, pentest, user, uid, gid, home, shared))

    try:
        rt.run("start", cname)
        emit("step", text="Box wird eingerichtet (sudo, Nutzer) …")
        code = rt.stream("exec", "--user", "0", cname, "/bin/sh", "-c",
                         pkgmanager.setup_script(pkgmgr), "secbox-setup", user, str(uid), str(gid),
                         on_line=lambda ln: emit("log", text=ln))
        if code != 0:
            raise SecboxError("Einrichtung fehlgeschlagen (siehe Log)")
    except SecboxError:
        # halb fertige Box nicht liegen lassen
        rt.run("rm", "-f", cname, check=False)
        raise
    rt.run("stop", "-t", "2", cname, check=False)
    return get_box(rt, name)


# ---------------------------------------------------------------- Lebenszyklus

def start(rt: Runtime, name: str) -> dict:
    box = get_box(rt, name)
    if not box["running"]:
        _ensure_shared(name, box["user"], box["shared"])
        display.refresh_links()
        rt.run("start", container_name(name))
    return get_box(rt, name)


def stop(rt: Runtime, name: str) -> dict:
    rt.run("stop", "-t", "3", container_name(name))
    return get_box(rt, name)


def snapshot_image(name: str) -> str:
    return f"localhost/secbox-{validate_name(name)}:snapshot"


def recreate(rt: Runtime, name: str, pentest: bool | None, emit: Emit, delay: int) -> dict:
    """Baut die Box mit aktuellen Einstellungen neu auf (gemeinsamer Ordner, Pentest-Netzwerk ändern).

    Installierte Pakete bleiben erhalten: der Container wird erst als Image gesichert (commit) und die
    neue Box daraus gestartet. Home-Ordner, Launcher-Einträge und Befehle bleiben unverändert.
    """
    box = get_box(rt, name)
    cname, backup = container_name(name), container_name(name) + "-alt"
    pentest = box["pentest"] if pentest is None else bool(pentest)
    if rt.run("inspect", backup, check=False).returncode == 0:
        raise SecboxError(f"Es gibt noch eine alte Sicherung {backup}. Bitte erst prüfen und entfernen: "
                          f"{rt.name} rm {backup}")
    # Alles, was scheitern kann, ohne die Box anzufassen: vorher erledigen
    shared = shared_dir(name)
    user, uid, gid = box["user"], *host_user()[1:]
    home = paths.box_home(name)
    home.mkdir(parents=True, exist_ok=True)
    _ensure_shared(name, user, str(shared))
    snap = snapshot_image(name)
    old_snap = rt.run("image", "inspect", "--format", "{{.Id}}", snap, check=False).stdout.strip()

    # Sperre: währenddessen dürfen weder Apps starten noch Auto-Stop oder ein zweites recreate laufen
    with _BoxLock(name):
        emit("step", text="Box wird gesichert (alle installierten Pakete) …")
        rt.run("stop", "-t", "3", cname, check=False)
        code = rt.stream("commit", cname, snap, on_line=lambda ln: emit("log", text=ln))
        if code != 0:
            raise SecboxError("Sicherung fehlgeschlagen, die Box ist unverändert (nur gestoppt)")
        rt.run("rename", cname, backup)

        emit("step", text="Box wird neu aufgebaut …")
        done = False
        try:
            display.refresh_links()
            rt.run(*build_create_args(rt, name, box["image"], box["pkgmgr"], pentest, user, uid, gid, home,
                                      shared, run_image=snap))
            rt.run("start", cname)
            done = True
        finally:
            if not done:
                # Auch bei Strg+C: alte Box zurückholen, nichts geht verloren
                rt.run("rm", "-f", cname, check=False)
                if rt.run("rename", backup, cname, check=False).returncode != 0:
                    emit("log", text=f"Achtung: die alte Box liegt noch als {backup}. Zurückholen mit: "
                                     f"{rt.name} rename {backup} {cname}")
        rt.run("rm", "-f", backup, check=False)
    # Vorherige Sicherung aufräumen (der Tag zeigt jetzt auf die neue, die alte wäre sonst verwaist)
    new_snap = rt.run("image", "inspect", "--format", "{{.Id}}", snap, check=False).stdout.strip()
    if old_snap and old_snap != new_snap:
        rt.run("rmi", old_snap, check=False)
    # Nacharbeiten wie nach jeder Installation (Hinweis-Befehl, ggf. Wireshark-Rechte)
    run_root_script(rt, name, pkgmanager.with_fixups("true", pentest), emit, delay)
    return get_box(rt, name)


def remove(rt: Runtime, name: str, purge: bool) -> dict:
    box = get_box(rt, name)
    if purge:
        # Dateien, die Paket-Skripte als root angelegt haben, kann nur die Box selbst löschen
        try:
            start(rt, name)
            # Den gemeinsamen Ordner NIE mitlöschen: er ist hier eingebunden und gehört dem Nutzer.
            # (-prune wirkt mit -delete nicht, darum ausdrücklich ausnehmen)
            keep = ["!", "-path", box["shared"], "!", "-path", box["shared"].rstrip("/") + "/*"] if box["shared"] else []
            rt.run("exec", "--user", "0", container_name(name), "find", f"/home/{box['user']}",
                   "-mindepth", "1", *keep, "-delete", check=False)
        except SecboxError:
            pass
    rt.run("rm", "-f", container_name(name))
    rt.run("rmi", snapshot_image(name), check=False)   # Sicherung von `recreate`, falls vorhanden
    removed = desktop.remove_exported(name) + bins.remove_wrappers(name)
    desktop.update_database()
    if purge:
        box_dir = paths.boxes_dir() / validate_name(name)
        # Sicherheitsnetz: nur innerhalb des secbox-Datenordners löschen
        if box_dir.resolve().parent == paths.boxes_dir().resolve() and box_dir.is_dir():
            try:
                shutil.rmtree(box_dir)
            except OSError as exc:
                raise SecboxError(f"Box gelöscht, aber ihr Ordner {box_dir} nicht ganz: {exc}") from exc
    return {"name": name, "unexported": removed, "purged": purge}


# ---------------------------------------------------------------- Ausführen

def stdin_is_live() -> bool:
    """True, wenn stdin echte Eingabe liefern kann (Pipe, Datei, Terminal), nicht /dev/null."""
    try:
        st = os.fstat(0)
        null = os.stat(os.devnull)
    except OSError:
        return False
    return not (stat.S_ISCHR(st.st_mode) and st.st_rdev == null.st_rdev)


def exec_args(rt: Runtime, box: dict, argv: list[str], tty: bool, root: bool = False,
              interactive: bool = False, workdir: str = "") -> list[str]:
    user, uid, gid = box["user"], *host_user()[1:]
    args = ["exec"]
    if tty or interactive:
        args.append("-i")   # Eingabe durchreichen (auch bei Pipes: cat liste | nmap -iL -)
    if tty:
        args.append("-t")
    args += ["--user", "0" if root else f"{uid}:{gid}", "-w", "/root" if root else (workdir or f"/home/{user}")]
    env = display.exec_env(user)
    if root:
        # root soll keine Dateien im Home des Nutzers anlegen
        env.update({"HOME": "/root", "USER": "root", "LOGNAME": "root"})
    for key, value in env.items():
        args += ["-e", f"{key}={value}"]
    args += [container_name(box["name"]), *argv]
    return args


def is_idle(top_output: str) -> bool:
    """True, wenn in der Box nur noch der Leerlauf-Prozess läuft.

    Ohne erkennbaren Leerlauf-Prozess (z. B. leere Ausgabe nach einem Fehler) gilt die
    Box als beschäftigt, damit nie eine laufende App gestoppt wird. Zombies zählen nicht.
    """
    lines = [ln for ln in top_output.splitlines()[1:] if ln.strip()]
    if not any(IDLE_MARK in ln for ln in lines):
        return False
    for line in lines:
        if IDLE_MARK in line or re.search(r"\bsleep 86400\b", line) or "<defunct>" in line:
            continue
        return False
    return True


def _top(rt: Runtime, name: str) -> str:
    cname = container_name(name)
    if rt.is_podman:
        proc = rt.run("top", cname, "pid", "args", check=False)
    else:
        proc = rt.run("top", cname, "-eo", "pid,args", check=False)
    return proc.stdout if proc.returncode == 0 else ""


class _BoxLock:
    """Datei-Sperre pro Box: Starten einer App und Auto-Stop schließen sich gegenseitig aus."""

    def __init__(self, name: str, blocking: bool = True):
        self.path = paths.runtime_dir() / f"{validate_name(name)}.lock"
        self.blocking = blocking
        self.fh = None

    def __enter__(self) -> bool:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.fh = open(self.path, "a")
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | (0 if self.blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            return False
        return True

    def __exit__(self, *exc) -> None:
        if self.fh:
            self.fh.close()


def schedule_autostop(name: str, delay: int) -> None:
    """Startet einen losgelösten Prüfprozess, der die Box nach `delay` s ggf. stoppt."""
    if delay <= 0:
        return
    subprocess.Popen([sys.executable, *_self_args(), "_autostop", name, str(delay)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def autostop(rt: Runtime, name: str, delay: int) -> None:
    time.sleep(delay)
    try:
        box = get_box(rt, name)
    except SecboxError:
        return
    if not (box["running"] and is_idle(_top(rt, name))):
        return
    with _BoxLock(name, blocking=False) as locked:
        # Sperre belegt = gerade startet eine App; nochmal prüfen, falls sich etwas geändert hat
        if locked and is_idle(_top(rt, name)):
            rt.run("stop", "-t", "3", container_name(name), check=False)


def _self_args() -> list[str]:
    return [core_path()]


def core_path() -> str:
    """Pfad zum Skript secbox-core (für Launcher-Einträge und Hintergrundprozesse)."""
    env = os.environ.get("SECBOX_CORE", "")
    if env and os.path.isfile(env):
        return env
    if os.path.basename(sys.argv[0]) == "secbox-core":
        return os.path.abspath(sys.argv[0])
    found = shutil.which("secbox-core")
    if found:
        return found
    repo = Path(__file__).resolve().parents[2] / "bin" / "secbox-core"
    if repo.is_file():
        return str(repo)
    raise SecboxError("secbox-core nicht gefunden (SECBOX_CORE setzen oder install.sh ausführen)")


def run(rt: Runtime, name: str, argv: list[str], terminal: bool, term: str, delay: int) -> int:
    """Startet einen Befehl in der Box. Kehrt erst zurück, wenn er beendet ist."""
    if not argv:
        raise SecboxError("Kein Befehl angegeben")
    if terminal and not sys.stdin.isatty():
        # Terminal-App (z. B. nmap-Eintrag) aus dem Launcher: eigenes Terminalfenster öffnen
        from . import terminal as term_mod
        cmd = term_mod.command(term_mod.find(term), [core_path(), "run", name, "--", *argv])
        subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL)
        return 0
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    with _BoxLock(name):
        box = start(rt, name)
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = ""
        proc = subprocess.Popen(rt.cmd(*exec_args(rt, box, argv, tty, interactive=stdin_is_live(),
                                                  workdir=workdir_for(box, cwd))))
        time.sleep(0.5)   # bis die App in `top` auftaucht, darf Auto-Stop nicht zuschlagen
    try:
        code = proc.wait()
    except KeyboardInterrupt:
        code = proc.wait()
    finally:
        schedule_autostop(name, delay)
    return code


SHELL_ARGV = ["/bin/sh", "-c", 'if command -v bash >/dev/null 2>&1; then exec bash -l; else exec sh -l; fi']


def open_terminal(rt: Runtime, name: str, term: str) -> dict:
    from . import terminal as term_mod
    box = get_box(rt, name)
    chosen = term_mod.find(term)
    cmd = term_mod.command(chosen, [core_path(), "shell", name])
    # Im gemeinsamen Ordner starten: dort sind Dateien für Host und Box gleichermaßen da
    _ensure_shared(name, box["user"], box["shared"])
    subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL, cwd=box["shared"] or None,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"name": name, "terminal": chosen}


def run_root_script(rt: Runtime, name: str, script: str, emit: Emit, delay: int) -> None:
    box = start(rt, name)
    try:
        code = rt.stream(*exec_args(rt, box, ["/bin/sh", "-c", script], tty=False, root=True),
                         on_line=lambda ln: emit("log", text=ln))
    finally:
        schedule_autostop(name, delay)
    if code != 0:
        raise SecboxError(f"Befehl fehlgeschlagen (Exit-Code {code})")


def install(rt: Runtime, name: str, pkgs: list[str], emit: Emit, delay: int) -> dict:
    box = get_box(rt, name)
    emit("step", text=f"Installiere {' '.join(pkgs)} …")
    script = pkgmanager.with_fixups(pkgmanager.install_command(box["pkgmgr"], pkgs), box["pentest"])
    run_root_script(rt, name, script, emit, delay)
    return {"name": name, "installed": pkgs}


def upgrade(rt: Runtime, name: str, emit: Emit, delay: int) -> dict:
    box = get_box(rt, name)
    emit("step", text="Box wird aktualisiert …")
    run_root_script(rt, name, pkgmanager.with_fixups(pkgmanager.upgrade_command(box["pkgmgr"]), box["pentest"]),
                    emit, delay)
    return {"name": name}


# ---------------------------------------------------------------- Apps

def _copy_out(rt: Runtime, name: str, path: str) -> tarfile.TarFile | None:
    """Kopiert eine Datei/einen Ordner aus der Box (geht auch bei gestoppter Box)."""
    follow = [] if rt.is_podman else ["-L"]   # Symlinks (Debian-Alternativen) auflösen
    proc = rt.run("cp", *follow, f"{container_name(name)}:{path}", "-", check=False, text=False)
    if proc.returncode != 0 or not proc.stdout:
        return None
    try:
        return tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:")
    except tarfile.TarError:
        return None


def list_apps(rt: Runtime, name: str) -> list[dict]:
    get_box(rt, name)
    tar = _copy_out(rt, name, "/usr/share/applications")
    if tar is None:
        return []
    exported = {e["app"] for e in desktop.list_exported(name)}
    apps = []
    with tar:
        for member in tar.getmembers():
            if not member.isfile() or not member.name.endswith(".desktop"):
                continue
            fh = tar.extractfile(member)
            if fh is None:
                continue
            entry = desktop.parse(fh.read().decode("utf-8", errors="replace"))
            if not desktop.is_launchable(entry):
                continue
            app_id = os.path.basename(member.name)[: -len(".desktop")]
            try:
                command = desktop.exec_argv(entry["Exec"])
            except SecboxError:
                continue
            apps.append({
                "command": command,
                "id": app_id,
                "name": entry.get("Name", app_id),
                "comment": entry.get("Comment", ""),
                "icon": entry.get("Icon", ""),
                "terminal": entry.get("Terminal", "").lower() == "true",
                "categories": entry.get("Categories", ""),
                "exported": app_id in exported,
            })
    return sorted(apps, key=lambda a: a["name"].lower())


def _read_entry(rt: Runtime, name: str, app_id: str) -> dict[str, str]:
    if "/" in app_id or app_id.startswith("."):
        raise SecboxError("Ungültige App-ID")
    tar = _copy_out(rt, name, f"/usr/share/applications/{app_id}.desktop")
    if tar is None:
        raise SecboxError(f"App '{app_id}' nicht gefunden")
    with tar:
        member = next((m for m in tar.getmembers() if m.isfile()), None)
        fh = tar.extractfile(member) if member else None
        if fh is None:
            raise SecboxError(f"App '{app_id}' nicht lesbar")
        return desktop.parse(fh.read().decode("utf-8", errors="replace"))


def _fetch_icon(rt: Runtime, name: str, app_id: str, icon: str) -> str:
    """Sucht das Icon in der Box und kopiert es nach ~/.local/share/secbox/icons."""
    if not icon:
        return ""
    if os.path.isabs(icon):
        candidates = [icon]
    else:
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", icon):
            return ""
        find = (f"find /usr/share/icons /usr/share/pixmaps \\( -name '{icon}.svg' -o "
                f"-name '{icon}.png' -o -name '{icon}.xpm' \\) 2>/dev/null")
        proc = rt.run("exec", "--user", "0", container_name(name), "/bin/sh", "-c", find, check=False)
        candidates = [ln for ln in proc.stdout.split("\n") if ln.strip()]
    best = desktop.pick_icon(candidates)
    if not best:
        return ""
    tar = _copy_out(rt, name, best)
    if tar is None:
        return ""
    with tar:
        member = next((m for m in tar.getmembers() if m.isfile()), None)
        fh = tar.extractfile(member) if member else None
        if fh is None:
            return ""
        target = desktop.icon_path(name, app_id, os.path.splitext(best)[1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(fh.read())
        return str(target)


def export_app(rt: Runtime, name: str, app_id: str, delay: int) -> dict:
    entry = _read_entry(rt, name, app_id)
    was_running = get_box(rt, name)["running"]
    start(rt, name)  # für die Icon-Suche muss die Box laufen
    try:
        icon = _fetch_icon(rt, name, app_id, entry.get("Icon", ""))
    finally:
        if not was_running:
            schedule_autostop(name, min(delay, 5) if delay > 0 else 0)
    target = desktop.exported_path(name, app_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(desktop.render_export(name, app_id, entry, core_path(), icon), encoding="utf-8")
    desktop.update_database()
    return {"name": name, "app": app_id, "file": str(target), "icon": icon}


def unexport_app(name: str, app_id: str) -> dict:
    validate_name(name)
    removed = desktop.remove_exported(name, app_id)
    desktop.update_database()
    return {"name": name, "app": app_id, "removed": removed}


# ---------------------------------------------------------------- Kommandos

def find_commands(rt: Runtime, name: str, cmds: list[str], delay: int) -> list[str]:
    """Welche dieser Befehle gibt es in der Box? (ein einziger Aufruf, Reihenfolge bleibt)"""
    cmds = [bins.validate_command(c) for c in cmds]
    if not cmds:
        return []
    box = get_box(rt, name)
    was_running = box["running"]
    box = start(rt, name)
    # Nur echte Programme (Pfad), keine Shell-Builtins wie test oder time
    script = 'for c in "$@"; do p=$(command -v "$c" 2>/dev/null) && case "$p" in /*) echo "$c";; esac; done; exit 0'
    try:
        found = subprocess.run(rt.cmd(*exec_args(rt, box, ["/bin/sh", "-c", script, "sh", *cmds], tty=False)),
                               capture_output=True, text=True)
    finally:
        if not was_running:
            schedule_autostop(name, min(delay, 5) if delay > 0 else 0)
    have = set(found.stdout.split())
    return [c for c in cmds if c in have]


def export_bin(rt: Runtime, name: str, cmd: str, delay: int, force: bool = False, alias: str = "",
               auto_name: bool = False) -> dict:
    """Macht einen Befehl der Box als Host-Kommando verfügbar (z. B. `nmap`).

    alias: eigener Name auf dem Host; auto_name: bei belegtem Namen <box>-<cmd> nehmen.
    """
    bins.validate_command(cmd)
    if not find_commands(rt, name, [cmd], delay):
        raise SecboxError(f"'{cmd}' gibt es in der Box '{name}' nicht (erst installieren)")
    return bins.write_wrapper(core_path(), name, cmd, force, alias, auto_name)


def unexport_bin(name: str, cmd: str) -> dict:
    validate_name(name)
    return {"name": name, "cmd": cmd, "removed": bins.remove_wrappers(name, bins.validate_command(cmd))}
