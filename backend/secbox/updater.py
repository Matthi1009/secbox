"""Selbst-Update: prüft das Git-Repo, aus dem installiert wurde, und aktualisiert es + install.sh.

install.sh schreibt ~/.local/share/secbox/SOURCE (repo=, url=, branch=, rev=). Zwei Kanäle
(config.json "update_channel"):
  stable (Standard)  nur Releases: Git-Tags vX.Y.Z. Update = Fast-Forward auf den neuesten Tag.
  main               jeder neue Stand des Zweigs. Update = git pull --ff-only.
Die Prüfung fragt mit `git ls-remote origin` (ohne API und Token) höchstens alle 15 Minuten, ohne Netz
einfach "unknown". Das eigentliche Update läuft im Terminal (siehe `secbox update`), weil install.sh
die Dateien der laufenden Oberfläche austauscht.

Sicherheit: Werte aus SOURCE gehen nie ungeprüft an git. Die Gegenstelle ist immer "origin" des Repos
(die gespeicherte URL ist nur zur Info), der Zweig muss ein gültiger Zweigname sein, Tags müssen genau
vX.Y.Z sein, und das Repo muss ein absoluter Pfad sein, der dir gehört.
"""

import fcntl
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import VERSION, SecboxError, config, paths
from .runtime import stream_command

CHECK_INTERVAL = 15 * 60
UNKNOWN_INTERVAL = 60           # nicht erreichbar: bald wieder versuchen (z. B. WLAN kommt gleich)
GIT_TIMEOUT = 600
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,100}$")
_NUM = r"(?:0|[1-9][0-9]{0,3})"   # nur ASCII-Ziffern, ohne führende Nullen
_SEMVER_RE = re.compile(rf"^({_NUM})\.({_NUM})\.({_NUM})\Z")
_TAG_LINE_RE = re.compile(rf"^([0-9a-f]{{40}})[ \t]+refs/tags/v({_NUM}\.{_NUM}\.{_NUM})\Z")
_CHANGELOG_HEAD_RE = re.compile(rf"^##[ \t]*\[?v?({_NUM}\.{_NUM}\.{_NUM})\]?")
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


def parse_version(text: str) -> tuple[int, int, int] | None:
    m = _SEMVER_RE.match(text or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def latest_tag(ls_remote: str) -> tuple[str, str] | None:
    """Neuester Release-Tag aus `git ls-remote --tags`: (Version, Commit/Tag-SHA) oder None."""
    best = None
    for line in ls_remote.splitlines():
        m = _TAG_LINE_RE.match(line.strip())
        if m and (best is None or parse_version(m.group(2)) > parse_version(best[0])):
            best = (m.group(2), m.group(1))
    return best


def changelog_notes(text: str, installed: str, target: str, limit: int = 15) -> list[str]:
    """Einträge aus CHANGELOG.md für alle Versionen > installed und <= target (neueste zuerst)."""
    have, upto = parse_version(installed) or (0, 0, 0), parse_version(target)
    if not upto:
        return []
    notes, show = [], False
    for line in text.splitlines():
        head = _CHANGELOG_HEAD_RE.match(line)
        if head:
            v = parse_version(head.group(1))
            show = bool(v) and have < v <= upto
            continue
        if line.startswith("#"):
            continue
        item = clean(line.strip().lstrip("-*• ").strip())
        if show and item:
            notes.append(item[:200])
    return notes[:limit]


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


def _channel(channel: str | None) -> str:
    channel = channel or config.load()["update_channel"]
    return channel if channel in config.CHANNELS else "stable"


def _read_cache(rev: str, channel: str) -> dict | None:
    try:
        data = json.loads(cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("rev") != rev or data.get("version") != VERSION \
            or data.get("channel") != channel:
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


def clear_cache() -> None:
    try:
        cache_file().unlink()
    except OSError:
        pass


def _version_at(repo: str, ref: str) -> str:
    res = _git(repo, "show", f"{ref}:backend/secbox/__init__.py")
    m = _VERSION_RE.search(res.stdout) if res.returncode == 0 else None
    return clean(m.group(1))[:40] if m else ""


def _notes_at(repo: str, ref: str, installed: str, target: str) -> list[str]:
    res = _git(repo, "show", f"{ref}:CHANGELOG.md")
    return changelog_notes(res.stdout, installed, target) if res.returncode == 0 else []


def _commit_titles(repo: str, rev: str, ref: str) -> list[str]:
    log = _git(repo, "log", "--format=%s", "-n", "15", f"{rev}..{ref}")
    return [clean(ln)[:200] for ln in log.stdout.splitlines() if ln.strip()] if log.returncode == 0 else []


def _remote_tags(repo: str) -> tuple[str, str] | None | bool:
    """(Version, SHA) des neuesten Releases, None ohne Releases, False wenn nicht erreichbar."""
    res = _git(repo, "ls-remote", "--tags", "--refs", "origin", "refs/tags/v*", timeout=20)
    if res.returncode != 0:
        return False
    return latest_tag(res.stdout)


def _installed_version() -> tuple[int, int, int]:
    return parse_version(VERSION) or (0, 0, 0)


def _tag_fetch_spec(version: str) -> str:
    # Eigener Namensraum: lokale Tags (z. B. frisch von release.sh, noch nicht gepusht) bleiben unberührt.
    # version ist durch _TAG_LINE_RE auf Ziffern und Punkte beschränkt.
    return f"+refs/tags/v{version}:refs/secbox/tags/v{version}"


def _tag_commit(repo: str, version: str) -> str:
    sha = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/secbox/tags/v{version}^{{commit}}").stdout.strip()
    return sha if _SHA_RE.match(sha) else ""


def _fetch_tag(repo: str, version: str, timeout: int = 40) -> str:
    """Holt den Release-Tag und gibt seinen Commit zurück ('' bei Fehler)."""
    if _git(repo, "fetch", "--quiet", "--no-tags", "origin", _tag_fetch_spec(version), timeout=timeout).returncode:
        return ""
    return _tag_commit(repo, version)


def _contains(repo: str, ancestor: str, rev: str) -> bool:
    """Enthält rev den Commit ancestor (gleich oder Nachfolger)?"""
    return _git(repo, "merge-base", "--is-ancestor", ancestor, rev).returncode == 0


def check(force: bool = False, channel: str | None = None) -> dict:
    """Gibt es eine neuere Version? state: available | current | unknown | missing | unsupported."""
    channel = _channel(channel)
    src = read_source()
    rev, repo, branch = src.get("rev", ""), src.get("repo", ""), src.get("branch", "")
    result = {"state": "unsupported", "channel": channel, "version": VERSION, "rev": rev, "latest_version": "",
              "latest_rev": "", "notes": [], "commits": [], "repo": repo, "checked": int(time.time())}
    if not repo or not _SHA_RE.match(rev):
        return result   # nicht aus einem Git-Klon installiert: kein Update per Knopf möglich
    problem = _repo_problem(repo)
    if problem:
        return {**result, "state": "missing", "reason": problem}
    if not valid_branch(branch):
        return {**result, "state": "missing", "reason": f"ungültiger Zweig „{clean(branch)}“ (losgelöster HEAD?)"}

    if not force and (cached := _read_cache(rev, channel)):
        return cached
    result = _check_stable(repo, rev, result) if channel == "stable" else _check_main(repo, rev, branch, result)
    _write_cache(result)
    return result


def _check_stable(repo: str, rev: str, result: dict) -> dict:
    tag = _remote_tags(repo)
    if tag is False:
        return {**result, "state": "unknown", "reason": "Gegenstelle nicht erreichbar"}
    if tag is None:
        return {**result, "state": "current", "reason": "Noch kein Release veröffentlicht"}
    version, sha = tag
    result.update(latest_version=version, latest_rev=sha)
    if parse_version(version) <= _installed_version():
        return {**result, "state": "current"}
    commit = _fetch_tag(repo, version)
    if commit and _contains(repo, commit, rev):
        return {**result, "state": "current"}   # installierter Stand enthält das Release schon
    result["state"] = "available"
    if commit:
        # Volle SHA statt "vX.Y.Z": ein gleichnamiger Zweig könnte sonst Vorrang bekommen
        result["notes"] = _notes_at(repo, commit, VERSION, version)
        if not result["notes"]:
            result["commits"] = _commit_titles(repo, rev, commit)
    return result


def _check_main(repo: str, rev: str, branch: str, result: dict) -> dict:
    res = _git(repo, "ls-remote", "origin", f"refs/heads/{branch}", timeout=20)
    latest = res.stdout.split()[0] if res.returncode == 0 and res.stdout.strip() else ""
    if not _SHA_RE.match(latest):
        return {**result, "state": "unknown", "reason": "Gegenstelle nicht erreichbar"}
    result.update(state="current" if latest == rev else "available", latest_rev=latest)
    if latest != rev:
        # Änderungen für die Anzeige holen (fetch ändert nur origin/<branch>, nicht deine Dateien)
        if _git(repo, "fetch", "--quiet", "origin", f"refs/heads/{branch}:refs/remotes/origin/{branch}",
                timeout=40).returncode == 0:
            # Installierter Stand ist neuer (eigene, noch nicht hochgeladene Commits): aktuell
            if _contains(repo, latest, rev):
                return {**result, "state": "current"}
            result["commits"] = _commit_titles(repo, rev, latest)
            result["latest_version"] = _version_at(repo, latest)
    return result


def set_channel(channel: str) -> dict:
    if channel not in config.CHANNELS:
        raise SecboxError(f"Unbekannter Kanal „{channel}“ (stable oder main)")
    config.save("update_channel", channel)
    clear_cache()
    return {"channel": channel}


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


def _git_stream(repo: str, emit, *args: str) -> int:
    # Hier darf git nachfragen (läuft im Terminal, z. B. SSH-Hostkey), aber nicht ewig hängen
    return stream_command(["timeout", str(GIT_TIMEOUT), "git", *_GIT_SAFE, "-C", repo, *args],
                          lambda ln: emit("log", text=clean(ln)))


def run_update(emit, channel: str | None = None) -> dict:
    """Holt den neuen Stand (Release oder Zweig), danach install.sh. Boxen und Einstellungen bleiben unberührt."""
    channel = _channel(channel)
    src = read_source()
    repo, branch, installed_rev = src.get("repo", ""), src.get("branch", ""), src.get("rev", "")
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

        if channel == "stable":
            emit("step", text="Neuestes Release wird gesucht …")
            tag = _remote_tags(repo)
            if tag is False:
                raise SecboxError("GitHub bzw. die Gegenstelle ist nicht erreichbar")
            if tag is None:
                raise SecboxError("Es gibt noch kein Release (Tag vX.Y.Z)")
            version = tag[0]
            unchanged = {"from": old, "to": old, "changed": False, "installed": False, "version": VERSION}
            if parse_version(version) <= _installed_version():
                return unchanged
            emit("step", text=f"Release {version} wird geladen …")
            if _git_stream(repo, emit, "fetch", "--no-tags", "origin", _tag_fetch_spec(version)) != 0:
                raise SecboxError("Das Release konnte nicht geladen werden (siehe oben)")
            target = _tag_commit(repo, version)
            if not target:
                raise SecboxError(f"Release {version} zeigt auf keinen Commit")
            if _SHA_RE.match(installed_rev) and _contains(repo, target, installed_rev):
                return unchanged   # installierter Stand enthält das Release schon
            if old != target:
                if not _contains(repo, old, target):
                    # Nie unveröffentlichten Stand installieren: im Kanal stable nur genau das Release
                    if _contains(repo, target, old):
                        raise SecboxError(f"Dein Repo ist schon weiter als Release {version} (Entwicklungsstand oder "
                                          "eigene Commits). Wähle unter ⚙ → Über secbox „Jeder neue Stand“ "
                                          "oder führe im Repo ./install.sh aus. Deine Dateien sind unverändert.")
                    raise SecboxError(f"Dein Repo und Release {version} sind auseinandergelaufen (eigene Commits?). "
                                      "Deine Dateien sind unverändert.")
                if _git_stream(repo, emit, "merge", "--ff-only", target) != 0:
                    raise SecboxError(f"Vorspulen auf {version} ist fehlgeschlagen (siehe oben). "
                                      "Deine Dateien sind unverändert.")
        else:
            emit("step", text="Neuer Stand wird geladen …")
            if _git_stream(repo, emit, "pull", "--ff-only", "origin", f"refs/heads/{branch}") != 0:
                raise SecboxError("git pull ist fehlgeschlagen (siehe oben). Deine Dateien sind unverändert.")
        new = _git(repo, "rev-parse", "HEAD").stdout.strip()

        emit("step", text="Wird installiert …")
        code = stream_command(["sh", str(Path(repo) / "install.sh")], lambda ln: emit("log", text=clean(ln)))
        if code != 0:
            raise SecboxError("install.sh ist fehlgeschlagen (siehe oben)")
        clear_cache()
        return {"from": old, "to": new, "changed": old != new, "installed": True,
                "version": _version_at(repo, "HEAD") or VERSION}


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
