"""Alle Pfade an einer Stelle (XDG-konform)."""

import os
from pathlib import Path


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var, "")
    return Path(value) if value and os.path.isabs(value) else Path.home() / default


def data_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / "secbox"


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "secbox"


def cache_dir() -> Path:
    return _xdg("XDG_CACHE_HOME", ".cache") / "secbox"


def boxes_dir() -> Path:
    return data_dir() / "boxes"


def box_home(name: str) -> Path:
    return boxes_dir() / name / "home"


def icons_dir() -> Path:
    return data_dir() / "icons"


def applications_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / "applications"


def runtime_dir() -> Path:
    """Verzeichnis für die Socket-Verweise, die beim Box-Start gemountet werden."""
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if base and os.path.isdir(base):
        return Path(base) / "secbox"
    return Path(f"/tmp/secbox-{os.getuid()}")
