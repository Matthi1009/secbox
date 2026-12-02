"""Selbst-Update: prüft das Git-Repo, aus dem installiert wurde, und aktualisiert per `git pull` + install.sh.

install.sh schreibt ~/.local/share/secbox/SOURCE (repo=, url=, branch=, rev=). Die Prüfung fragt mit
`git ls-remote origin` nur den neuesten Commit ab: ohne API und Token, höchstens alle 15 Minuten, ohne Netz
einfach "unknown". Das eigentliche Update läuft im Terminal (siehe `secbox update`), weil install.sh
die Dateien der laufenden Oberfläche austauscht.

Sicherheit: Werte aus SOURCE gehen nie ungeprüft an git. Die Gegenstelle ist immer "origin" des Repos
(die gespeicherte URL ist nur zur Info), der Zweig muss ein gültiger Zweigname sein, und das Repo muss
ein absoluter Pfad sein, der dir gehört.
"""

import fcntl
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import VERSION, SecboxError, paths
from .runtime import stream_command

CHECK_INTERVAL = 15 * 60
UNKNOWN_INTERVAL = 60           # nicht erreichbar: bald wieder versuchen (z. B. WLAN kommt gleich)
PULL_TIMEOUT = 600
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,100}$")
_VERSION_RE = re.compile(r'^VERSION\s*=\s*"([^"]+)"', re.M)
# ANSI-Sequenzen und sonstige Steuerzeichen (außer Tab) aus Ausgaben entfernen
_CONTROL_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]|[\x00-\x08\x0b-\x1f\x7f]")
# Hintergrund-Prüfung: git darf nie nachfragen (kein Terminal) und nicht ewig hängen
_CHECK_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true", "SSH_ASKPASS": "true",
              "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=8", "LC_ALL": "C"}
# Repo-eigene Einstellungen, die Befehle starten könnten, abschalten; langsame Verbindungen abbrechen
_GIT_SAFE = ["-c", "core.fsmonitor=false", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=30"]


def source_file() -> Path:
    return paths.data_dir() / "SOURCE"


def cache_file() -> Path:
    return paths.cache_dir() / "update-check.json"


def read_source(path: Path | None = None) -> dict:
    """SOURCE-Datei lesen: einfache key=value-Zeilen."""
    try:
        text = (path or source_file()).read_text(encoding="utf-8")
    except OSError:
        return {}
    out = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in ("repo", "url", "branch", "rev"):
            out[key.strip()] = value.strip()
    return out


def clean(text: str) -> str:
    return _CONTROL_RE.sub("", text)


def _git(repo: str, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", *_GIT_SAFE, "-C", repo, *args], capture_output=True, text=True,
                              timeout=timeout, env={**os.environ, **_CHECK_ENV}, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "Zeitüberschreitung")
    except OSError as exc:
        return subprocess.CompletedProcess(args, 127, "", str(exc))


def valid_branch(branch: str) -> bool:
    return bool(_BRANCH_RE.match(branch)) and branch != "HEAD" and ".." not in branch \
        and not branch.endswith((".lock", "/", "."))


def _repo_problem(repo: str) -> str:
    """Leer, wenn das Repo benutzbar ist, sonst der Grund."""
    if not repo:
        return "nicht aus einem Git-Klon installiert"
    path = Path(repo)
    if not path.is_absolute():
        return "ungültiger Repo-Pfad in SOURCE"
    try:
        st = path.stat()
    except OSError:
        return f"Repo nicht mehr gefunden unter {repo}"
    if not path.is_dir() or not (path / ".git").exists():
        return f"Repo nicht mehr gefunden unter {repo}"
    if st.st_uid != os.getuid():
        return f"{repo} gehört einem anderen Nutzer"
    return ""


def _read_cache(rev: str) -> dict | None:
    try:
        data = json.loads(cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("rev") != rev or data.get("version") != VERSION:
        return None
    limit = UNKNOWN_INTERVAL if data.get("state") == "unknown" else CHECK_INTERVAL
    age = time.time() - float(data.get("checked", 0))
    return data if 0 <= age < limit else None


def _write_cache(data: dict) -> None:
    try:
        cache_file().parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_file().with_name(f"{cache_file().name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data) + "\n", encoding="utf-8")
        os.replace(tmp, cache_file())
    except OSError:
        pass   # ohne Cache wird eben beim nächsten Mal wieder gefragt


def _version_at(repo: str, ref: str) -> str:
    res = _git(repo, "show", f"{ref}:backend/secbox/__init__.py")
    m = _VERSION_RE.search(res.stdout) if res.returncode == 0 else None
    return m.group(1) if m else ""


def check(force: bool = False) -> dict:
    """Gibt es eine neuere Version? state: available | current | unknown | missing | unsupported."""
    src = read_source()
    rev, repo, branch = src.get("rev", ""), src.get("repo", ""), src.get("branch", "")
    result = {"state": "unsupported", "version": VERSION, "rev": rev, "latest_version": "", "latest_rev": "",
              "commits": [], "repo": repo, "checked": int(time.time())}
    if not repo or not _SHA_RE.match(rev):
        return result   # nicht aus einem Git-Klon installiert: kein Update per Knopf möglich
    problem = _repo_problem(repo)
    if problem:
        return {**result, "state": "missing", "reason": problem}
    if not valid_branch(branch):
        return {**result, "state": "missing", "reason": f"ungültiger Zweig „{clean(branch)}“ (losgelöster HEAD?)"}

    if not force and (cached := _read_cache(rev)):
        return cached

    res = _git(repo, "ls-remote", "origin", f"refs/heads/{branch}", timeout=20)
    latest = res.stdout.split()[0] if res.returncode == 0 and res.stdout.strip() else ""
    if not _SHA_RE.match(latest):
        result = {**result, "state": "unknown", "reason": "Gegenstelle nicht erreichbar"}
        _write_cache(result)
        return result

    result.update(state="current" if latest == rev else "available", latest_rev=latest)
    if latest != rev:
        # Änderungen für die Anzeige holen (fetch ändert nur origin/<branch>, nicht deine Dateien)
        if _git(repo, "fetch", "--quiet", "origin", f"refs/heads/{branch}:refs/remotes/origin/{branch}",
                timeout=40).returncode == 0:
            # Installierter Stand ist neuer als GitHub (eigene, noch nicht hochgeladene Commits): aktuell
            if _git(repo, "merge-base", "--is-ancestor", latest, rev).returncode == 0:
                result["state"] = "current"
                _write_cache(result)
                return result
            log = _git(repo, "log", "--format=%s", "-n", "15", f"{rev}..{latest}")
            result["commits"] = [clean(ln)[:200] for ln in log.stdout.splitlines() if ln.strip()] \
                if log.returncode == 0 else []
            result["latest_version"] = clean(_version_at(repo, latest))[:40]
    _write_cache(result)
    return result


class _UpdateLock:
    """Nur ein Update gleichzeitig (zweimal auf den Knopf, Terminal und App parallel …)."""

    def __enter__(self):
        paths.cache_dir().mkdir(parents=True, exist_ok=True)
        self.fh = open(paths.cache_dir() / "update.lock", "w")
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            raise SecboxError("Es läuft schon ein Update") from None
        return self

    def __exit__(self, *exc):
        self.fh.close()


def run_update(emit) -> dict:
    """git pull --ff-only im Repo, danach install.sh. Boxen und Einstellungen bleiben unberührt."""
    src = read_source()
    repo, branch = src.get("repo", ""), src.get("branch", "")
    problem = _repo_problem(repo)
    if problem:
        raise SecboxError(f"Update nicht möglich: {problem}. Bitte secbox neu klonen und ./install.sh ausführen.")
    if not valid_branch(branch):
        raise SecboxError(f"Update nicht möglich: ungültiger Zweig „{clean(branch)}“ in {source_file()}")

    with _UpdateLock():
        head = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if head != branch:
            raise SecboxError(f"Im Repo {repo} ist „{clean(head)}“ ausgecheckt statt des Zweigs „{branch}“")
        # Eigene Änderungen nie überschreiben
        if _git(repo, "status", "--porcelain", "--untracked-files=no").stdout.strip():
            raise SecboxError(f"Im Repo {repo} gibt es ungespeicherte Änderungen. Bitte erst committen oder verwerfen.")
        old = _git(repo, "rev-parse", "HEAD").stdout.strip()

        emit("step", text="Neue Version wird geladen …")
        # Hier darf git nachfragen (läuft im Terminal, z. B. SSH-Hostkey), aber nicht ewig hängen
        code = stream_command(["timeout", str(PULL_TIMEOUT), "git", *_GIT_SAFE, "-C", repo,
                               "pull", "--ff-only", "origin", f"refs/heads/{branch}"],
                              lambda ln: emit("log", text=clean(ln)))
        if code != 0:
            raise SecboxError("git pull ist fehlgeschlagen (siehe oben). Deine Dateien sind unverändert.")
        new = _git(repo, "rev-parse", "HEAD").stdout.strip()

        emit("step", text="Wird installiert …")
        code = stream_command(["sh", str(Path(repo) / "install.sh")], lambda ln: emit("log", text=clean(ln)))
        if code != 0:
            raise SecboxError("install.sh ist fehlgeschlagen (siehe oben)")
        try:
            cache_file().unlink()
        except OSError:
            pass
        return {"from": old, "to": new, "changed": old != new,
                "version": clean(_version_at(repo, "HEAD"))[:40] or VERSION}


def open_in_terminal(term: str) -> dict:
    """Startet `secbox update --hold` in einem Terminalfenster (für den Knopf in der Oberfläche)."""
    from . import box, terminal
    launcher = Path(box.core_path()).with_name("secbox")
    if not launcher.is_file():
        raise SecboxError(f"{launcher} fehlt: bitte ./install.sh im Repo ausführen")
    chosen = terminal.find(term)
    # SECBOX_REOPEN: nach dem Update das Verwaltungsfenster wieder öffnen (der Klick kam von dort)
    subprocess.Popen(terminal.command(chosen, [str(launcher), "update", "--hold"]), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env={**os.environ, "SECBOX_REOPEN": "1"})
    return {"terminal": chosen}
