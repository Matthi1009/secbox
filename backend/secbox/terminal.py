"""Terminal-Emulator des Hosts finden und Kommandozeilen dafür bauen."""

import os
import shutil

from . import SecboxError

# Bekannte Terminals und wie man ihnen einen Befehl übergibt
_STYLES = {
    "kitty": [],
    "foot": [],
    "alacritty": ["-e"],
    "wezterm": ["start", "--"],
    "ghostty": ["-e"],
    "konsole": ["-e"],
    "gnome-terminal": ["--"],
    "ptyxis": ["--"],
    "kgx": ["--"],
    "xfce4-terminal": ["-x"],
    "tilix": ["-e"],
    "xterm": ["-e"],
}
_ORDER = ("kitty", "foot", "alacritty", "wezterm", "ghostty", "konsole",
          "gnome-terminal", "ptyxis", "kgx", "xfce4-terminal", "tilix", "xterm")


def find(preferred: str = "") -> str:
    for name in (preferred, os.environ.get("TERMINAL", "")):
        if name and shutil.which(name):
            return name
    for name in _ORDER:
        if shutil.which(name):
            return name
    raise SecboxError("Kein Terminal gefunden (setze 'terminal' in ~/.config/secbox/config.json)")


def command(term: str, argv: list[str]) -> list[str]:
    path = shutil.which(term) or term
    style = _STYLES.get(os.path.basename(term), ["-e"])
    return [path, *style, *argv]
