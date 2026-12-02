"""Optionale Nutzer-Einstellungen aus ~/.config/secbox/config.json."""

import json
import os

from . import paths

DEFAULTS = {
    "runtime": "",          # "docker", "podman" oder leer = automatisch
    "terminal": "",         # z. B. "kitty"; leer = automatisch
    "autostop_delay": 30,   # Sekunden ohne laufende App, bis die Box stoppt (0 = nie)
}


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
    for key in ("runtime", "terminal"):
        if not isinstance(cfg[key], str):
            cfg[key] = DEFAULTS[key]
    return cfg
