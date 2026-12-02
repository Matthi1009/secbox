"""Container-Runtime (Docker oder Podman) erkennen und aufrufen."""

import shutil
import subprocess
from collections.abc import Callable, Iterable

from . import SecboxError

SUPPORTED = ("podman", "docker")


class Runtime:
    def __init__(self, name: str, path: str):
        self.name = name
        self.path = path

    @property
    def is_podman(self) -> bool:
        return self.name == "podman"

    def cmd(self, *args: str) -> list[str]:
        return [self.path, *args]

    def run(self, *args: str, check: bool = True, text: bool = True,
            input: str | bytes | None = None) -> subprocess.CompletedProcess:
        """Führt einen Runtime-Befehl aus und sammelt die Ausgabe."""
        try:
            proc = subprocess.run(self.cmd(*args), capture_output=True, text=text, input=input)
        except OSError as exc:
            raise SecboxError(f"{self.name} konnte nicht gestartet werden: {exc}") from exc
        if check and proc.returncode != 0:
            err = proc.stderr if text else proc.stderr.decode(errors="replace")
            raise SecboxError(_clean_error(err) or f"{self.name} {args[0]} ist fehlgeschlagen")
        return proc

    def stream(self, *args: str, on_line: Callable[[str], None]) -> int:
        """Führt einen Befehl aus und reicht jede Ausgabezeile (stdout+stderr) weiter."""
        return stream_command(self.cmd(*args), on_line)


def stream_command(command: Iterable[str], on_line: Callable[[str], None]) -> int:
    try:
        proc = subprocess.Popen(list(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, text=True, errors="replace", bufsize=1)
    except OSError as exc:
        raise SecboxError(f"Befehl konnte nicht gestartet werden: {exc}") from exc
    assert proc.stdout is not None
    # text=True wandelt auch \r in Zeilenumbrüche um, Fortschrittsbalken kommen also zeilenweise an
    with proc.stdout:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                on_line(line)
    return proc.wait()


def _clean_error(stderr: str) -> str:
    lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    msg = lines[-1]
    for prefix in ("Error response from daemon: ", "Error: ", "error: "):
        if msg.startswith(prefix):
            msg = msg[len(prefix):]
    return msg


def detect(preferred: str = "") -> Runtime:
    """Wählt die Runtime: Einstellung > Podman > Docker."""
    if preferred:
        if preferred not in SUPPORTED:
            raise SecboxError(f"Unbekannte Runtime '{preferred}' (erlaubt: docker, podman)")
        path = shutil.which(preferred)
        if not path:
            raise SecboxError(f"{preferred} ist nicht installiert")
        return Runtime(preferred, path)
    for name in SUPPORTED:
        path = shutil.which(name)
        if path:
            return Runtime(name, path)
    raise SecboxError("Weder Docker noch Podman ist installiert")
