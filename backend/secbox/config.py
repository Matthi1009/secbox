"""Optionale Nutzer-Einstellungen aus ~/.config/secbox/config.json."""

import json
import os

from . import paths

DEFAULTS = {
    "runtime": "",          # "docker", "podman" oder leer = automatisch
    "terminal": "",         # z. B. "kitty"; leer = automatisch
    "autostop_delay": 30,   # Sekunden ohne laufende App, bis die Box stoppt (0 = nie)
    "update_channel": "stable",  # "stable" = nur Releases (Tags vX.Y.Z), "main" = jeder neue Stand
    "shared_dir": "",       # Ordner für gemeinsame Ordner der Boxen; leer = ~/secbox (pro Box ~/secbox/<box>)
}
CHANNELS = ("stable", "main")


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(paths.config_dir() / "config.json", encoding="utf-8") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            cfg.update({k: v for k, v in user.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    # Umgebungsvariablen haben Vorrang (praktisch für Tests und Skripte)
    if os.environ.get("SECBOX_RUNTIME"):
        cfg["runtime"] = os.environ["SECBOX_RUNTIME"]
    if os.environ.get("SECBOX_AUTOSTOP_DELAY", "").isdigit():
        cfg["autostop_delay"] = int(os.environ["SECBOX_AUTOSTOP_DELAY"])
    # Müllwerte aus der Datei nicht zum Absturz werden lassen
    try:
        cfg["autostop_delay"] = max(0, int(cfg["autostop_delay"]))
    except (TypeError, ValueError):
        cfg["autostop_delay"] = DEFAULTS["autostop_delay"]
    for key in ("runtime", "terminal", "shared_dir"):
        if not isinstance(cfg[key], str):
            cfg[key] = DEFAULTS[key]
    if cfg["update_channel"] not in CHANNELS:
        cfg["update_channel"] = DEFAULTS["update_channel"]
    return cfg


def save(key: str, value) -> None:
    """Einen Wert in config.json setzen; andere Einträge (auch unbekannte) bleiben erhalten."""
    path = paths.config_dir() / "config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as exc:
        from . import SecboxError
        raise SecboxError(f"{path} ist kaputt, bitte von Hand prüfen ({exc})") from exc
    data[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
