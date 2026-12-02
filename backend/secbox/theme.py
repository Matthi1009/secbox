"""Farben für die Oberfläche: aus dem Wallpaper (matugen) oder aus einer festen Farbe."""

import colorsys
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

from . import SecboxError, paths

# Diese Farben braucht die Oberfläche (Namen wie bei Material You / matugen)
KEYS = (
    "background", "surface_container", "surface_container_high", "surface_container_highest",
    "on_surface", "on_surface_variant", "primary", "on_primary", "primary_container",
    "on_primary_container", "outline_variant", "error", "error_container", "on_error_container",
    "tertiary",
)
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")
MARK_BEGIN = "# >>> secbox"
MARK_END = "# <<< secbox"
TEMPLATE_NAME = "secbox-colors.json.template"


def matugen_file() -> Path:
    return paths.config_dir() / "matugen.json"


def accent_file() -> Path:
    return paths.config_dir() / "accent.json"


def matugen_config() -> Path:
    return paths.config_dir().parent / "matugen" / "config.toml"


def template_path() -> Path:
    """Vorlage aus der Installation, sonst aus dem Repo."""
    installed = paths.data_dir() / TEMPLATE_NAME
    if installed.is_file():
        return installed
    repo = Path(__file__).resolve().parents[2] / "matugen" / TEMPLATE_NAME
    if repo.is_file():
        return repo
    raise SecboxError("matugen-Vorlage nicht gefunden (install.sh ausführen)")


def validate_hex(color: str) -> str:
    if not HEX_RE.match(color or ""):
        raise SecboxError(f"Ungültige Farbe {color!r} (Format #rrggbb)")
    return color.lower()


# ---------------------------------------------------------------- Paletten

def from_matugen_json(data: dict) -> dict:
    """Wandelt `matugen --json hex` in das secbox-Format {source, mode, dark, light} um."""
    colors = data.get("colors") if isinstance(data, dict) else None
    if not isinstance(colors, dict):
        raise SecboxError("matugen lieferte keine Farben")
    result = {"source": "", "mode": data.get("mode") or "dark", "dark": {}, "light": {}}
    for key in KEYS:
        entry = colors.get(key)
        for mode in ("dark", "light"):
            value = _dig(entry, mode, "color")
            if not HEX_RE.match(value):
                raise SecboxError(f"matugen lieferte keine Farbe für {key}")
            result[mode][key] = value.lower()
    src = _dig(colors.get("source_color"), "default", "color")
    result["source"] = src.lower() if HEX_RE.match(src) else result["dark"]["primary"]
    if result["mode"] not in ("dark", "light"):
        result["mode"] = "dark"
    return result


def _dig(obj, *keys) -> str:
    """Wert aus verschachtelten Dicts holen; alles andere als ein String ergibt ""."""
    for key in keys:
        obj = obj.get(key) if isinstance(obj, dict) else None
    return obj if isinstance(obj, str) else ""


def _hsl(h: float, s: float, light: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, light)), max(0.0, min(1.0, s)))
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))


def fallback_palette(color: str) -> dict:
    """Einfache Näherung ohne matugen: Töne derselben Grundfarbe."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, _, s = colorsys.rgb_to_hls(r, g, b)
    s = max(s, 0.35)
    t = h + 1 / 6   # Nebenfarbe für "läuft"-Anzeigen
    dark = {
        "background": _hsl(h, s * 0.15, 0.07), "surface_container": _hsl(h, s * 0.15, 0.11),
        "surface_container_high": _hsl(h, s * 0.15, 0.15), "surface_container_highest": _hsl(h, s * 0.15, 0.19),
        "on_surface": _hsl(h, 0.12, 0.90), "on_surface_variant": _hsl(h, 0.10, 0.70),
        "primary": _hsl(h, min(s, 0.8), 0.78), "on_primary": _hsl(h, s, 0.18),
        "primary_container": _hsl(h, s * 0.6, 0.30), "on_primary_container": _hsl(h, s, 0.90),
        "outline_variant": _hsl(h, 0.10, 0.28), "error": "#ffb4ab", "error_container": "#93000a",
        "on_error_container": "#ffdad6", "tertiary": _hsl(t, 0.40, 0.75),
    }
    light = {
        "background": _hsl(h, s * 0.3, 0.98), "surface_container": _hsl(h, s * 0.3, 0.94),
        "surface_container_high": _hsl(h, s * 0.3, 0.91), "surface_container_highest": _hsl(h, s * 0.3, 0.88),
        "on_surface": _hsl(h, 0.15, 0.10), "on_surface_variant": _hsl(h, 0.10, 0.35),
        "primary": _hsl(h, s, 0.40), "on_primary": "#ffffff",
        "primary_container": _hsl(h, s, 0.90), "on_primary_container": _hsl(h, s, 0.15),
        "outline_variant": _hsl(h, 0.10, 0.80), "error": "#ba1a1a", "error_container": "#ffdad6",
        "on_error_container": "#410002", "tertiary": _hsl(t, 0.40, 0.35),
    }
    return {"source": color, "mode": "dark", "dark": dark, "light": light}


def _run_matugen(args: list[str]) -> dict:
    tool = shutil.which("matugen")
    if not tool:
        raise SecboxError("matugen ist nicht installiert")
    # --dry-run: keine Templates, kein Wallpaper setzen, keine Hooks
    try:
        proc = subprocess.run([tool, *args, "--json", "hex", "--dry-run"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise SecboxError("matugen hat nicht rechtzeitig geantwortet") from exc
    except OSError as exc:
        raise SecboxError(f"matugen konnte nicht gestartet werden: {exc}") from exc
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip().splitlines()
        raise SecboxError("matugen: " + (msg[-1] if msg else f"Exit-Code {proc.returncode}"))
    start = proc.stdout.find("{")   # manche Versionen schreiben vorher Text aus
    try:
        return json.loads(proc.stdout[start:])
    except ValueError as exc:
        raise SecboxError("matugen lieferte kein gültiges JSON") from exc


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # eigene Temp-Datei pro Aufruf, damit sich zwei gleichzeitige Aufrufe nicht in die Quere kommen
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2) + "\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def generate_from_color(color: str) -> dict:
    color = validate_hex(color)
    if shutil.which("matugen"):
        palette = from_matugen_json(_run_matugen(["color", "hex", color]))
        palette["source"] = color
    else:
        palette = fallback_palette(color)
    _write_json(accent_file(), palette)
    return {"file": str(accent_file()), "source": color, "matugen": bool(shutil.which("matugen"))}


def generate_from_image(image: str) -> dict:
    path = Path(os.path.expanduser(image)).resolve()   # absolut: beginnt nie mit "-"
    if not path.is_file() or path.suffix.lower() not in IMAGE_EXT:
        raise SecboxError(f"Kein Bild gefunden: {image}")
    try:
        # Ohne Terminal fragt matugen sonst nach, wenn ein Bild mehrere Grundfarben hat
        data = _run_matugen(["image", str(path), "--prefer", "saturation"])
    except SecboxError as exc:
        if "prefer" not in str(exc):
            raise
        data = _run_matugen(["image", str(path)])   # ältere matugen-Versionen ohne --prefer
    palette = from_matugen_json(data)
    _write_json(matugen_file(), palette)
    return {"file": str(matugen_file()), "source": palette["source"], "image": str(path)}


# ---------------------------------------------------------------- matugen-Vorlage

def _read_config() -> tuple[Path, str]:
    """Pfad (Symlinks aufgelöst, z. B. bei stow/chezmoi) und Inhalt der matugen-Config."""
    cfg = matugen_config()
    if cfg.is_symlink() or cfg.exists():
        cfg = cfg.resolve()
    try:
        text = cfg.read_text(encoding="utf-8") if cfg.is_file() else ""
    except (OSError, UnicodeError) as exc:
        raise SecboxError(f"matugen-Config nicht lesbar: {exc}") from exc
    return cfg, text


def _parse_toml(text: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SecboxError(f"matugen-Config ist kein gültiges TOML ({exc}), secbox ändert sie nicht") from exc


def _registered_entry(data: dict) -> dict | None:
    templates = data.get("templates")
    entry = templates.get("secbox") if isinstance(templates, dict) else None
    return entry if isinstance(entry, dict) else None


def template_registered(config_text: str | None = None) -> bool:
    """Eingetragen = [templates.secbox] zeigt auf eine vorhandene Vorlagen-Datei."""
    if config_text is None:
        try:
            config_text = _read_config()[1]
        except SecboxError:
            return False
    try:
        entry = _registered_entry(tomllib.loads(config_text))
    except tomllib.TOMLDecodeError:
        return False
    if not entry:
        return False
    # nur unser eigener Eintrag zählt: Vorlage vorhanden und Ausgabe nach matugen.json
    output = os.path.expanduser(str(entry.get("output_path", "")))
    return (os.path.isfile(os.path.expanduser(str(entry.get("input_path", ""))))
            and os.path.abspath(output) == str(matugen_file()))


def _toml_str(value: str) -> str:
    """TOML-String: Literal-String, wenn möglich, sonst Basis-String mit Escapes."""
    if "'" not in value and not any(ord(c) < 0x20 or ord(c) == 0x7F for c in value):
        return f"'{value}'"
    out = []
    for c in value:
        if c in '"\\':
            out.append("\\" + c)
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def template_block(template: Path, output: Path) -> str:
    return (f"\n{MARK_BEGIN} (Farben für secbox)\n[templates.secbox]\n"
            f"input_path = {_toml_str(str(template))}\noutput_path = {_toml_str(str(output))}\n{MARK_END}\n")


def _strip_own_block(text: str) -> str:
    """Entfernt einen alten, von secbox geschriebenen Block (nur wenn Anfang und Ende markiert sind)."""
    start = text.find(MARK_BEGIN)
    end = text.find(MARK_END, start)
    if start < 0 or end < 0:
        return text
    return text[:start].rstrip("\n") + "\n" + text[end + len(MARK_END):].lstrip("\n")


def register_template() -> dict:
    """Trägt die secbox-Vorlage in die matugen-Config ein (mit Backup, nur einmal)."""
    if not shutil.which("matugen"):
        raise SecboxError("matugen ist nicht installiert")
    template = template_path()   # vor dem Backup: fehlt die Vorlage, wird nichts angefasst
    cfg, text = _read_config()
    backup = ""
    if not template_registered(text):
        data = _parse_toml(text) if text.strip() else {}
        if _registered_entry(data) is not None:
            if MARK_BEGIN not in text:
                raise SecboxError("Die matugen-Config hat schon einen eigenen [templates.secbox]-Eintrag")
            text = _strip_own_block(text)   # alter secbox-Block mit ungültigem Pfad: ersetzen
            data = _parse_toml(text) if text.strip() else {}
        templates = data.get("templates")
        if templates is not None and not isinstance(templates, dict):
            raise SecboxError("Unbekanntes Format für 'templates' in der matugen-Config")
        new_text = text.rstrip("\n") + "\n" if text.strip() else ""
        if "config" not in data:
            new_text = "[config]\n\n" + new_text   # matugen 4 verlangt einen [config]-Abschnitt
        new_text += template_block(template, matugen_file())
        if _registered_entry(_parse_toml(new_text)) is None:
            raise SecboxError("Interner Fehler beim Eintragen der Vorlage")
        try:
            cfg.parent.mkdir(parents=True, exist_ok=True)
            if cfg.is_file():
                backup = str(cfg.with_name(f"{cfg.name}.secbox-backup-{time.strftime('%Y%m%d-%H%M%S')}"))
                shutil.copy2(cfg, backup)
            tmp = cfg.with_name(cfg.name + ".secbox-tmp")
            tmp.write_text(new_text, encoding="utf-8")
            if cfg.is_file():
                shutil.copymode(cfg, tmp)
            os.replace(tmp, cfg)
        except OSError as exc:
            raise SecboxError(f"matugen-Config konnte nicht geschrieben werden: {exc}") from exc
    result = {"config": str(cfg), "backup": backup, "generated": False, "wallpaper": ""}
    # Gleich einmal Farben erzeugen, wenn das aktuelle Wallpaper erkennbar ist
    wall = detect_wallpaper()
    if wall:
        try:
            generate_from_image(wall)
            result.update(generated=True, wallpaper=wall)
        except SecboxError:
            pass
    return result


# ---------------------------------------------------------------- Wallpaper erkennen

def parse_awww_query(output: str) -> list[str]:
    """`awww query` / `swww query`: '... currently displaying: image: /pfad/bild.jpg'."""
    return [m.strip() for m in re.findall(r"image:\s*(.+?)\s*$", output, re.MULTILINE)]


def parse_hyprpaper(output: str) -> list[str]:
    """`hyprctl hyprpaper listactive`: 'DP-1 = /pfad/bild.jpg'."""
    return [ln.split("=", 1)[1].strip() for ln in output.splitlines() if "=" in ln]


def _cmd_output(argv: list[str]) -> str:
    if not shutil.which(argv[0]):
        return ""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=3, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def _swaybg_images() -> list[str]:
    found = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if args and os.path.basename(args[0].decode(errors="replace")) == "swaybg":
            for i, arg in enumerate(args[:-1]):
                if arg in (b"-i", b"--image"):
                    found.append(args[i + 1].decode(errors="replace"))
                elif arg.startswith(b"--image="):
                    found.append(arg[len(b"--image="):].decode(errors="replace"))
    return found


def detect_wallpaper() -> str:
    candidates = (parse_awww_query(_cmd_output(["awww", "query"]))
                  + parse_awww_query(_cmd_output(["swww", "query"]))
                  + parse_hyprpaper(_cmd_output(["hyprctl", "hyprpaper", "listactive"]))
                  + _swaybg_images())
    for path in candidates:
        path = os.path.expanduser(path)
        if os.path.isfile(path) and path.lower().endswith(IMAGE_EXT):
            return path
    return ""


# ---------------------------------------------------------------- vorhandene matugen-Ausgaben

def auto_source_candidates() -> list[tuple[Path, str, str]]:
    """Dateien, die matugen auf vielen Desktops sowieso schreibt: (Pfad, Name, Format).

    Formate: "dump" = `matugen --json hex` (colors.X.dark.color), "flat" = {mode, dark, light},
    "gtk" = colors-gtk.css (@define-color). Die neueste gewinnt, so wie bei window_display.
    """
    home = Path.home()
    state = Path(os.environ.get("XDG_STATE_HOME") or home / ".local/state")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
    config = paths.config_dir().parent
    return [
        (matugen_file(), "secbox-Vorlage", "flat"),
        (state / "serpantinum" / "matugen" / "palette.json", "serpantinum", "dump"),
        (config / "widgetdeck" / "theme.json", "WidgetDeck", "flat"),
        (cache / "matugen" / "colors-gtk.css", "GTK (colors-gtk.css)", "gtk"),
    ]


def auto_sources() -> list[dict]:
    found = []
    for path, label, fmt in auto_source_candidates():
        try:
            st = path.stat()
        except OSError:
            continue
        if not path.is_file() or st.st_size == 0:
            continue
        mtime = st.st_mtime
        found.append({"path": str(path), "label": label, "format": fmt, "mtime": mtime})
    return sorted(found, key=lambda s: s["mtime"], reverse=True)


def system_mode() -> str:
    out = _cmd_output(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
    return "light" if "prefer-light" in out else "dark"


def status(quick: bool = False) -> dict:
    """quick: ohne Wallpaper-Suche (für den Start der Oberfläche)."""
    paths.config_dir().mkdir(parents=True, exist_ok=True)   # damit die Oberfläche settings.json schreiben kann
    return {
        "matugen": bool(shutil.which("matugen")),
        "template_registered": template_registered(),
        "matugen_config": str(matugen_config()),
        "matugen_file": str(matugen_file()),
        "accent_file": str(accent_file()),
        "wallpaper": "" if quick else detect_wallpaper(),
        "sources": auto_sources(),
        "system_mode": system_mode(),
    }
