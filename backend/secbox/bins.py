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


def render_wrapper(core: str, box: str, cmd: str) -> str:
    return (
        "#!/bin/sh\n"
        f"{MARKER} box={box} cmd={cmd}\n"
        f"exec {shlex.quote(core)} run {shlex.quote(box)} -- {shlex.quote(cmd)} \"$@\"\n"
    )


def _read_marker(path: Path) -> dict | None:
    """Liest Box und Befehl aus einem secbox-Wrapper, sonst None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(512)
    except OSError:
        return None
    match = re.search(rf"^{MARKER} box=(\S+) cmd=(\S+)$", head, re.MULTILINE)
    return {"box": match.group(1), "cmd": match.group(2)} if match else None


def write_wrapper(core: str, box: str, cmd: str, force: bool = False) -> dict:
    validate_command(cmd)
    target = bin_dir() / cmd
    if target.exists() or target.is_symlink():
        owner = _read_marker(target)
        if owner is None:
            raise SecboxError(f"{target} gibt es schon und gehört nicht zu secbox")
        if owner["box"] != box:
            raise SecboxError(f"'{cmd}' ist schon aus der Box '{owner['box']}' exportiert")
    # Gibt es den Befehl auch nativ auf dem Host? Dann darauf hinweisen, wer gewinnt
    other = shutil.which(cmd, path=os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep) if Path(p) != bin_dir()))
    if other and not force:
        # Systembefehle nicht stillschweigend verdecken (z. B. ls, python)
        raise SecboxError(f"'{cmd}' gibt es schon auf deinem System ({other})")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{cmd}.secbox-tmp")
    tmp.write_text(render_wrapper(core, box, cmd), encoding="utf-8")
    tmp.chmod(0o755)
    os.replace(tmp, target)
    in_path = str(bin_dir()) in os.environ.get("PATH", "").split(os.pathsep)
    return {"name": box, "cmd": cmd, "file": str(target), "host_also_has": other or "",
            "bin_dir_in_path": in_path}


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
