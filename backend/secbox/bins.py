"""Befehle aus einer Box als normale Host-Kommandos exportieren (Wrapper in ~/.local/bin)."""

import os
import re
import shlex
import shutil
from pathlib import Path

from . import SecboxError

MARKER = "# secbox-export"
CMD_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


def bin_dir() -> Path:
    value = os.environ.get("XDG_BIN_HOME", "")
    return Path(value) if value and os.path.isabs(value) else Path.home() / ".local" / "bin"


def validate_command(cmd: str) -> str:
    if not CMD_RE.match(cmd or ""):
        raise SecboxError(f"Ungültiger Befehlsname: {cmd!r}")
    return cmd


def render_wrapper(core: str, box: str, cmd: str, name: str = "") -> str:
    """Wrapper-Skript; name = Befehlsname auf dem Host (Standard: wie in der Box)."""
    return (
        "#!/bin/sh\n"
        f"{MARKER} box={box} cmd={name or cmd} run={cmd}\n"
        f"exec {shlex.quote(core)} run {shlex.quote(box)} -- {shlex.quote(cmd)} \"$@\"\n"
    )


def _read_marker(path: Path) -> dict | None:
    """Liest Box und Befehl aus einem secbox-Wrapper, sonst None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(512)
    except OSError:
        return None
    # run= fehlt bei Wrappern älterer Versionen: dann heißt der Befehl in der Box genauso
    match = re.search(rf"^{MARKER} box=(\S+) cmd=(\S+)(?: run=(\S+))?$", head, re.MULTILINE)
    if not match:
        return None
    return {"box": match.group(1), "cmd": match.group(2), "run": match.group(3) or match.group(2)}


def alias_for(box: str, cmd: str) -> str:
    """Ausweichname, wenn der Befehl auf dem Host schon belegt ist, z. B. kali-wireshark."""
    return f"{box}-{cmd}"


def _host_command(name: str) -> str:
    """Pfad eines gleichnamigen Befehls auf dem Host (außerhalb von ~/.local/bin) oder ''."""
    return shutil.which(name, path=os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep) if p and Path(p) != bin_dir())) or ""


def _conflict(box: str, name: str, force: bool) -> str:
    """Warum `name` nicht als Wrapper für diese Box geht ('' = frei)."""
    target = bin_dir() / name
    if target.exists() or target.is_symlink():
        owner = _read_marker(target)
        if owner is None:
            return f"{target} gibt es schon und gehört nicht zu secbox"
        if owner["box"] != box:
            return f"'{name}' ist schon aus der Box '{owner['box']}' exportiert"
    other = _host_command(name)
    if other and not force:
        # Systembefehle nicht stillschweigend verdecken (z. B. ls, python, wireshark vom Host)
        return (f"'{name}' gibt es schon auf deinem System ({other}). "
                f"Exportiere ihn unter einem anderen Namen, z. B. {alias_for(box, name)}")
    return ""


def write_wrapper(core: str, box: str, cmd: str, force: bool = False, name: str = "",
                  auto_name: bool = False) -> dict:
    """Legt ~/.local/bin/<name> an, das <cmd> in der Box startet.

    name: eigener Name auf dem Host. auto_name: ist <cmd> belegt, automatisch <box>-<cmd> nehmen.
    """
    validate_command(cmd)
    explicit = bool(name)
    name = validate_command(name) if name else cmd
    problem = _conflict(box, name, force)
    if problem and auto_name and not explicit:
        name = validate_command(alias_for(box, cmd))
        problem = _conflict(box, name, force)
    if problem:
        raise SecboxError(problem)
    target = bin_dir() / name
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{name}.secbox-tmp")
    tmp.write_text(render_wrapper(core, box, cmd, name), encoding="utf-8")
    tmp.chmod(0o755)
    os.replace(tmp, target)
    return {"name": box, "cmd": name, "run": cmd, "renamed": name != cmd, "file": str(target),
            "host_also_has": _host_command(name), "bin_dir_in_path": bin_dir_in_path()}


def bin_dir_in_path() -> bool:
    return str(bin_dir()) in os.environ.get("PATH", "").split(os.pathsep)


def list_wrappers(box: str | None = None) -> list[dict]:
    result = []
    directory = bin_dir()
    if not directory.is_dir():
        return result
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        info = _read_marker(path)
        if info and (box is None or info["box"] == box):
            result.append({**info, "file": str(path)})
    return result


def remove_wrappers(box: str, cmd: str | None = None) -> int:
    removed = 0
    for item in list_wrappers(box):
        if cmd and item["cmd"] != cmd:
            continue
        Path(item["file"]).unlink(missing_ok=True)
        removed += 1
    return removed
