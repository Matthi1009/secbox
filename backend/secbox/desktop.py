"""Desktop-Einträge (.desktop) der Box lesen und auf dem Host exportieren."""

import os
import re
from pathlib import Path

from . import SecboxError, paths

# Feldcodes laut Desktop-Entry-Spezifikation, die wir beim Export entfernen
_FIELD_CODE_RE = re.compile(r"(?<!%)%[fFuUdDnNickvm]")
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")
# Steuerzeichen und Unicode-Zeilentrenner: dürfen nie roh in eine .desktop-Zeile
_CONTROL_RE = re.compile("[\x00-\x1f\x7f\x85\u2028\u2029]")
PREFIX = "secbox-"


_VALUE_ESCAPES = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}


def unescape_value(value: str) -> str:
    """String-Escapes eines Desktop-Werts auflösen (\\s, \\n, \\\\ …)."""
    out, i = [], 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value) and value[i + 1] in _VALUE_ESCAPES:
            out.append(_VALUE_ESCAPES[value[i + 1]])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse(text: str) -> dict[str, str]:
    """Liest die Gruppe [Desktop Entry] (nur unlokalisierte Schlüssel, Werte unescaped)."""
    entry: dict[str, str] = {}
    in_main = False
    # Nur an \n trennen: splitlines() würde auch an \x85, \u2028 … trennen
    for raw in text.split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            in_main = line == "[Desktop Entry]"
            continue
        if in_main and "=" in line:
            key, value = line.split("=", 1)
            key = key.strip()
            if "[" not in key and key not in entry:
                entry[key] = unescape_value(value.strip())
    return entry


def is_launchable(entry: dict[str, str]) -> bool:
    return (entry.get("Type") == "Application"
            and bool(entry.get("Exec"))
            and entry.get("NoDisplay", "").lower() != "true"
            and entry.get("Hidden", "").lower() != "true")


def strip_field_codes(exec_line: str) -> str:
    return _FIELD_CODE_RE.sub("", exec_line).strip()


def split_exec(exec_line: str) -> list[str]:
    """Zerlegt eine (bereits unescapte) Exec-Zeile nach den Regeln der Spezifikation.

    In doppelten Anführungszeichen maskiert ein Backslash nur " ` $ und \\.
    Einfache Anführungszeichen werden wie bei GLib zusätzlich toleriert.
    """
    args: list[str] = []
    cur: list[str] = []
    has_token = False
    quote = ""
    i = 0
    while i < len(exec_line):
        ch = exec_line[i]
        if quote == '"':
            if ch == "\\" and i + 1 < len(exec_line) and exec_line[i + 1] in '"`$\\':
                cur.append(exec_line[i + 1])
                i += 2
                continue
            if ch == '"':
                quote = ""
            else:
                cur.append(ch)
        elif quote == "'":
            if ch == "'":
                quote = ""
            else:
                cur.append(ch)
        elif ch in "\"'":
            quote = ch
            has_token = True
        elif ch.isspace():
            if has_token:
                args.append("".join(cur))
                cur, has_token = [], False
        elif ch == "\\" and i + 1 < len(exec_line):
            cur.append(exec_line[i + 1])
            has_token = True
            i += 2
            continue
        else:
            cur.append(ch)
            has_token = True
        i += 1
    if quote:
        raise SecboxError(f"Exec-Zeile nicht lesbar: {exec_line!r}")
    if has_token:
        args.append("".join(cur))
    return args


def exec_argv(exec_line: str) -> list[str]:
    """Wandelt eine Exec-Zeile in eine Argumentliste um (ohne Feldcodes)."""
    return [a.replace("%%", "%") for a in split_exec(strip_field_codes(exec_line))]


def safe_id(app_id: str) -> str:
    return _SAFE_ID_RE.sub("_", app_id)


# "_" ist in Box-Namen verboten und trennt daher eindeutig Box und App
def exported_path(box: str, app_id: str) -> Path:
    return paths.applications_dir() / f"{PREFIX}{box}_{safe_id(app_id)}.desktop"


def icon_path(box: str, app_id: str, ext: str) -> Path:
    return paths.icons_dir() / f"{box}_{safe_id(app_id)}{ext}"


def clean_value(value: str) -> str:
    """Einfacher Desktop-Wert ohne Steuerzeichen (verhindert eingeschleuste Zeilen)."""
    return _CONTROL_RE.sub(" ", value).replace("\\", "\\\\").strip()


def _quote_exec_arg(arg: str) -> str:
    # Quoting für Exec-Zeilen: in doppelte Anführungszeichen, " ` $ \\ mit Backslash
    if arg and re.fullmatch(r"[A-Za-z0-9_@+=:,./-]+", arg):
        return arg
    escaped = re.sub(r'(["`$\\])', r"\\\1", arg)
    return f'"{escaped}"'


def render_export(box: str, app_id: str, entry: dict[str, str], core: str, icon: str) -> str:
    """Baut den Inhalt der exportierten .desktop-Datei."""
    argv = exec_argv(entry["Exec"])
    if not argv:
        raise SecboxError(f"App {app_id} hat keinen Startbefehl")
    run = [core, "run", box]
    if entry.get("Terminal", "").lower() == "true":
        run.append("--terminal")
    run.append("--")
    exec_line = " ".join(_quote_exec_arg(a) for a in run + argv).replace("%", "%%")
    # String-Ebene der Spezifikation: Backslashes verdoppeln, Zeilenumbrüche als \n
    exec_line = (exec_line.replace("\\", "\\\\").replace("\n", "\\n")
                 .replace("\t", "\\t").replace("\r", "\\r"))
    exec_line = _CONTROL_RE.sub(" ", exec_line)
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={clean_value(entry.get('Name', app_id))} ({box})",
    ]
    if entry.get("Comment"):
        lines.append(f"Comment={clean_value(entry['Comment'])}")
    lines += [
        f"Exec={exec_line}",
        f"Icon={clean_value(icon) or 'application-x-executable'}",
        "Terminal=false",
    ]
    if entry.get("Categories"):
        lines.append(f"Categories={clean_value(entry['Categories'])}")
    lines += [f"X-Secbox-Box={clean_value(box)}", f"X-Secbox-App={clean_value(app_id)}", ""]
    text = "\n".join(lines)
    # Letzte Absicherung: genau die erwarteten Zeilen, jede mit genau einem Schlüssel
    if len(text.split("\n")) != len(lines) or any("=" not in ln for ln in lines[1:-1]):
        raise SecboxError(f"App {app_id}: Desktop-Eintrag enthält ungültige Zeichen")
    return text


def list_exported(box: str | None = None) -> list[dict]:
    """Alle exportierten Apps (optional nur einer Box)."""
    result = []
    app_dir = paths.applications_dir()
    if not app_dir.is_dir():
        return result
    for path in sorted(app_dir.glob(f"{PREFIX}*.desktop")):
        try:
            entry = parse(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        owner = entry.get("X-Secbox-Box")
        if not owner or (box and owner != box):
            continue
        try:
            argv = exec_argv(entry.get("Exec", ""))
        except SecboxError:
            continue
        result.append({
            "box": owner,
            "app": entry.get("X-Secbox-App", ""),
            "name": entry.get("Name", ""),
            "icon": entry.get("Icon", ""),
            "file": str(path),
            "command": argv,
        })
    return result


def remove_exported(box: str, app_id: str | None = None) -> int:
    """Entfernt exportierte Einträge (einer App oder aller Apps einer Box) samt Icons."""
    removed = 0
    for item in list_exported(box):
        if app_id and item["app"] != app_id:
            continue
        Path(item["file"]).unlink(missing_ok=True)
        icon = item["icon"]
        if icon and os.path.isabs(icon) and Path(icon).parent == paths.icons_dir():
            Path(icon).unlink(missing_ok=True)
        removed += 1
    return removed


def pick_icon(candidates: list[str]) -> str:
    """Wählt aus gefundenen Icon-Dateien die beste: SVG, sonst die größte PNG."""
    def score(path: str) -> tuple[int, int]:
        if path.endswith(".svg"):
            return (2, 0)
        sizes = [int(n) for n in re.findall(r"/(\d+)x\d+/", path)]
        return (1 if path.endswith(".png") else 0, max(sizes, default=0))

    usable = [c for c in candidates if c.endswith((".svg", ".png", ".xpm"))]
    return max(usable, key=score) if usable else ""


def update_database() -> None:
    import shutil
    import subprocess
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, str(paths.applications_dir())], capture_output=True)
