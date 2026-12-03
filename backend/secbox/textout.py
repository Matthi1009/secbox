"""Lesbare Zusammenfassung eines Ergebnisses für das Terminal (secbox-core --text …).

Die Zeilen sind deutsch; tr() übersetzt sie wie alle Meldungen (siehe i18n.py).
"""

import os

BOLD, DIM, GREEN, YELLOW, RESET = "\033[1m", "\033[2m", "\033[32m", "\033[33m", "\033[0m"


def _bytes(b) -> str:
    if not b:
        return ""
    if b < 1048576:
        return f"{round(b / 1024)} KB"
    if b < 1073741824:
        return f"{round(b / 1048576)} MB"
    return f"{b / 1073741824:.1f} GB"


def _list(data: list, tr) -> list[str]:
    if not data:
        return [tr("Noch keine Box. Anlegen zum Beispiel mit: secbox create kali")]
    width = max(len(b["name"]) for b in data) + 2
    lines = []
    for b in data:
        state = tr("läuft") if b.get("running") else tr("gestoppt")
        extra = [tr("Pentest-Netzwerk")] if b.get("pentest") else []
        if b.get("running") and b.get("memory"):
            extra.append(_bytes(b["memory"]))
        extra.append(tr(f"{b.get('commands', 0)} Befehle, {b.get('exported', 0)} Apps"))
        lines.append(f"{BOLD}{b['name']:<{width}}{RESET}{state:<10} {b.get('image', '')}  {DIM}{' · '.join(extra)}{RESET}")
    return lines


def _setup(data: dict, tr) -> list[str]:
    box = data.get("name", "")
    if data.get("linked") is False:       # --no-link: nur installiert, nichts eingerichtet
        return []
    lines = []
    commands = data.get("commands") or []
    if commands:
        lines.append(BOLD + tr("Im Terminal:") + RESET)
        for c in commands:
            if c.get("renamed"):
                note = tr(f"(startet {c['run']} in {box}; „{c['run']}“ gibt es schon auf deinem System)")
                lines.append(f"  {GREEN}{c['cmd']}{RESET}  {DIM}{note}{RESET}")
            else:
                lines.append(f"  {GREEN}{c['cmd']}{RESET}")
    if data.get("apps"):
        lines.append(BOLD + tr("Im App-Launcher:") + RESET)
        lines += [f"  {GREEN}{a}{RESET}" for a in data["apps"]]
    for item in data.get("missing") or []:
        lines.append(YELLOW + tr(f"Kein Befehl „{item}“ gefunden: Befehl selbst freigeben mit secbox cmd {box} <befehl>")
                     + RESET)
    for item in data.get("skipped") or []:
        lines.append(YELLOW + tr(f"Nicht eingerichtet: {item['cmd']} ({tr(item['reason'])})") + RESET)
    if not commands and not data.get("apps") and not data.get("missing"):
        lines.append(tr("Installiert. Diese Pakete bringen keine bekannten Befehle oder Apps mit."))
    if commands and not data.get("bin_dir_in_path", True):
        lines.append(YELLOW + tr("Hinweis: ~/.local/bin ist nicht in deinem PATH, Befehle dort findet die Shell nicht.")
                     + RESET)
    return lines


def _shared_lines(data: dict, tr) -> list[str]:
    shared = data.get("shared", "")
    if not shared:
        return []
    home = os.path.expanduser("~")
    short = "~" + shared[len(home):] if shared.startswith(home + "/") else shared
    return [tr(f"Gemeinsamer Ordner: {short}"),
            DIM + tr("Befehle, die du dort aufrufst, arbeiten in diesem Ordner. Den Rest deines Homes sieht die Box nicht.")
            + RESET]


def _presets(data: dict, tr) -> list[str]:
    lines = [BOLD + tr("Vorlagen für secbox create <name>:") + RESET]
    for name, d in data["distros"].items():
        pentest = f"  {DIM}{tr('mit Pentest-Netzwerk')}{RESET}" if d["pentest"] else ""
        lines.append(f"  {name:<10}{d['image']}{pentest}")
    lines.append(BOLD + tr("Sammlungen für secbox add <box> @name:") + RESET)
    for name, d in data["packs"].items():
        lines.append(f"  @{name:<10}{tr(d['title'])}  {DIM}{' '.join(d['packages'])}{RESET}")
    return lines


def summary(cmd: str, data, tr) -> tuple[str, list[str]]:
    """(Kopfzeile nach ✓ – leer bei reinen Listen –, weitere Zeilen)"""
    if cmd == "self-update":
        if "version" not in data:
            return tr("Fertig"), []
        if data.get("changed"):
            return tr(f"secbox ist jetzt auf Version {data['version']}"), []
        if data.get("installed"):
            return tr(f"Keine neuen Änderungen, secbox {data['version']} wurde neu installiert"), []
        return tr(f"secbox {data['version']} ist schon das neueste Release"), []
    if cmd == "list":
        return "", _list(data, tr)
    if cmd == "presets":
        return "", _presets(data, tr)
    if cmd == "create":
        name = data.get("name", "")
        return tr(f"Box „{name}“ ist fertig"), _shared_lines(data, tr) + [
            tr(f"Programme hinzufügen: secbox add {name} nmap   oder eine Sammlung: secbox add {name} @top10")]
    if cmd == "recreate":
        name = data.get("name", "")
        net = tr("mit Pentest-Netzwerk") if data.get("pentest") else tr("ohne Pentest-Netzwerk")
        return tr(f"Box „{name}“ wurde neu aufgebaut ({net})"), _shared_lines(data, tr)
    if cmd == "setup":
        if data.get("linked") is False:
            return tr("Installiert."), []
        n_cmd, n_app = len(data.get("commands") or []), len(data.get("apps") or [])
        return tr(f"Fertig: {n_cmd} Befehle und {n_app} Apps eingerichtet"), _setup(data, tr)
    if cmd == "export-bin":
        if data.get("renamed"):
            return tr(f"„{data['run']}“ heißt im Terminal „{data['cmd']}“ (gibt es schon auf deinem System)"), []
        return tr(f"„{data['cmd']}“ kannst du jetzt im Terminal benutzen"), []
    if cmd == "unexport-bin":
        if not data.get("removed"):
            return tr(f"Nichts zu entfernen: kein Befehl „{data.get('cmd', '')}“ aus dieser Box"), []
        return tr(f"„{data.get('cmd', '')}“ entfernt"), []
    if cmd == "bins":
        if not data:
            return tr("Noch keine Befehle exportiert."), []
        return "", [
            f"  {GREEN}{b['cmd']}{RESET}  {DIM}→ {b['box']}: {b.get('run', b['cmd'])}{RESET}" for b in data]
    return tr("Fertig"), []
