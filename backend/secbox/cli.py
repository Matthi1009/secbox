"""Kommandozeile von secbox-core.

Alle Verwaltungsbefehle schreiben JSON-Lines auf stdout (siehe docs/API.md):
  {"event": "step"|"log", "text": "..."}       Fortschritt (nur bei langen Vorgängen)
  {"event": "result", "ok": true, "data": ...}  letzte Zeile bei Erfolg
  {"event": "result", "ok": false, "error": "..."}
Ausnahmen: `run` und `shell` reichen die Ein-/Ausgabe der App direkt durch.
"""

import argparse
import json
import re
import sys

from . import VERSION, SecboxError, bins, box, config, desktop, i18n, runtime, textout, theme, tools, updater

# --text: lesbare Ausgabe statt JSON (für die Terminal-Befehle von `secbox`)
_TEXT = False
_CMD = ""        # aktueller Befehl, für die Zusammenfassung im Textmodus
_LANG = "de"     # Sprache der Meldungen, wird in main() bestimmt


def _(text: str) -> str:
    return i18n.translate(text, _LANG)


def emit(event: str, **fields) -> None:
    # Meldungen sind im Code deutsch und werden erst hier übersetzt
    if _LANG != "de":
        for key in ("text", "error"):
            # Logzeilen kommen meist von fremden Programmen: nur kurze Zeilen prüfen (eigene Meldungen sind kurz)
            if key in fields and not (event == "log" and len(fields[key]) > 200):
                fields[key] = _(fields[key])
        data = fields.get("data")
        if isinstance(data, dict) and isinstance(data.get("reason"), str):
            fields["data"] = {**data, "reason": _(data["reason"])}
    if _TEXT:
        if event == "step":
            line = f"\033[1;34m::\033[0m {fields.get('text', '')}"
        elif event == "log":
            line = f"   {fields.get('text', '')}"
        elif fields.get("ok"):
            head, more = textout.summary(_CMD, fields.get("data") or {}, _)
            line = "\n".join(([f"\033[1;32m✓\033[0m {head}"] if head else []) + more)
        else:
            line = f"\033[1;31m✗\033[0m {fields.get('error', '')}"
        if not sys.stdout.isatty():   # in Datei/Pipe ohne Farbcodes
            line = re.sub(r"\033\[[0-9;]*m", "", line)
        sys.stdout.write(line + "\n")
    else:
        sys.stdout.write(json.dumps({"event": event, **fields}, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="secbox-core", description="Backend von secbox (JSON-Ausgabe)")
    p.add_argument("--version", action="version", version=f"secbox-core {VERSION}")
    p.add_argument("--text", action="store_true", dest="text_out", help="lesbare Ausgabe statt JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("info", help="Runtime und Version")
    sub.add_parser("list", help="alle Boxen mit Status und RAM")
    sub.add_parser("exported", help="alle exportierten Apps aller Boxen")

    c = sub.add_parser("create", help="neue Box anlegen (ohne Image: Vorlage zum Namen, z. B. kali)")
    c.add_argument("name")
    c.add_argument("image", nargs="?")
    pn = c.add_mutually_exclusive_group()
    pn.add_argument("--pentest-net", action="store_true", default=None, help="Host-Netz + NET_RAW/NET_ADMIN")
    pn.add_argument("--no-pentest-net", action="store_false", dest="pentest_net", default=None,
                    help="ohne Pentest-Netzwerk")

    rc = sub.add_parser("recreate", help="Box neu aufbauen (gemeinsamer Ordner, Pentest-Netzwerk ändern); "
                                         "installierte Pakete bleiben")
    rc.add_argument("name")
    rpn = rc.add_mutually_exclusive_group()
    rpn.add_argument("--pentest-net", action="store_true", default=None, help="mit Pentest-Netzwerk")
    rpn.add_argument("--no-pentest-net", action="store_false", dest="pentest_net", default=None,
                     help="ohne Pentest-Netzwerk")

    st = sub.add_parser("setup", help="Pakete installieren und Befehle/Apps gleich einrichten")
    st.add_argument("name")
    st.add_argument("items", nargs="+", metavar="paket|@sammlung")
    st.add_argument("--no-link", action="store_true", help="nur installieren, nichts einrichten")
    sub.add_parser("presets", help="Vorlagen für create und Sammlungen für setup")

    for name in ("start", "stop", "apps", "update", "terminal"):
        sub.add_parser(name).add_argument("name")

    r = sub.add_parser("rm", help="Box löschen")
    r.add_argument("name")
    r.add_argument("--purge", action="store_true", help="auch das Home der Box löschen")

    i = sub.add_parser("install", help="Pakete installieren")
    i.add_argument("name")
    i.add_argument("packages", nargs="+")

    for name in ("export", "unexport"):
        e = sub.add_parser(name)
        e.add_argument("name")
        e.add_argument("app")

    for name in ("export-bin", "unexport-bin"):
        e = sub.add_parser(name, help="Befehl als Host-Kommando in ~/.local/bin")
        e.add_argument("name")
        e.add_argument("command")
        if name == "export-bin":
            e.add_argument("--force", action="store_true", help="auch wenn der Host den Befehl schon hat")
            e.add_argument("--as", dest="alias", default="", metavar="NAME", help="unter diesem Namen auf dem Host")
            e.add_argument("--auto-name", action="store_true", help="bei belegtem Namen <box>-<befehl> nehmen")
    sub.add_parser("bins", help="alle exportierten Kommandos")

    ts = sub.add_parser("theme-status", help="Stand von matugen, Vorlage und Wallpaper")
    ts.add_argument("--quick", action="store_true", help="ohne Wallpaper-Suche")
    g = sub.add_parser("theme-generate", help="Farbpalette erzeugen")
    src = g.add_mutually_exclusive_group(required=True)
    src.add_argument("--color", help="feste Farbe #rrggbb -> accent.json")
    src.add_argument("--image", help="Bild -> matugen.json")
    sub.add_parser("theme-setup-matugen", help="secbox-Vorlage in die matugen-Config eintragen")

    run = sub.add_parser("run", help="Befehl/App in der Box starten (keine JSON-Ausgabe)")
    run.add_argument("name")
    run.add_argument("--terminal", action="store_true", help="in einem Terminalfenster öffnen")
    run.add_argument("argv", nargs=argparse.REMAINDER)

    sub.add_parser("shell", help="interaktive Shell (keine JSON-Ausgabe)").add_argument("name")

    uc = sub.add_parser("update-check", help="gibt es eine neue secbox-Version? (höchstens alle 15 min)")
    uc.add_argument("--force", action="store_true", help="sofort nachsehen, Cache ignorieren")
    ch = sub.add_parser("update-channel", help="Update-Kanal: stable = nur Releases, main = jeder neue Stand")
    ch.add_argument("channel", choices=("stable", "main"))
    su = sub.add_parser("self-update", help="secbox selbst aktualisieren (neues Release bzw. git pull + install.sh)")
    mode = su.add_mutually_exclusive_group()
    mode.add_argument("--text", action="store_true", help="lesbare Ausgabe statt JSON")
    mode.add_argument("--terminal", action="store_true", help="Update in einem Terminalfenster starten")

    a = sub.add_parser("_autostop", help=argparse.SUPPRESS)
    a.add_argument("name")
    a.add_argument("delay", type=int)
    return p


def _dispatch(args: argparse.Namespace, cfg: dict) -> object:
    if args.cmd == "unexport":
        return box.unexport_app(args.name, args.app)
    if args.cmd == "exported":
        return desktop.list_exported()
    if args.cmd == "bins":
        return bins.list_wrappers()
    if args.cmd == "theme-status":
        return theme.status(args.quick)
    if args.cmd == "theme-generate":
        return theme.generate_from_color(args.color) if args.color else theme.generate_from_image(args.image)
    if args.cmd == "theme-setup-matugen":
        return theme.register_template()
    if args.cmd == "update-check":
        return updater.check(args.force)
    if args.cmd == "update-channel":
        return updater.set_channel(args.channel)
    if args.cmd == "presets":
        return tools.presets()
    if args.cmd == "self-update":
        return updater.open_in_terminal(cfg["terminal"]) if args.terminal else updater.run_update(emit)
    if args.cmd == "unexport-bin":
        return box.unexport_bin(args.name, args.command)

    rt = runtime.detect(cfg["runtime"])
    delay = int(cfg["autostop_delay"])
    match args.cmd:
        case "info":
            return {"version": VERSION, "runtime": rt.name, "core": box.core_path()}
        case "list":
            return box.list_boxes(rt)
        case "create":
            image, pentest = tools.resolve_distro(args.name, args.image, args.pentest_net)
            return box.create(rt, args.name, image, pentest, emit)
        case "recreate":
            return box.recreate(rt, args.name, args.pentest_net, emit, delay)
        case "setup":
            return tools.setup(rt, args.name, args.items, emit, delay, link=not args.no_link)
        case "start":
            return box.start(rt, args.name)
        case "stop":
            return box.stop(rt, args.name)
        case "rm":
            return box.remove(rt, args.name, args.purge)
        case "apps":
            return box.list_apps(rt, args.name)
        case "export":
            return box.export_app(rt, args.name, args.app, delay)
        case "export-bin":
            return box.export_bin(rt, args.name, args.command, delay, args.force, args.alias, args.auto_name)
        case "install":
            return box.install(rt, args.name, args.packages, emit, delay)
        case "update":
            return box.upgrade(rt, args.name, emit, delay)
        case "terminal":
            return box.open_terminal(rt, args.name, cfg["terminal"])
    raise SecboxError(f"Unbekannter Befehl {args.cmd}")


def _passthrough(args: argparse.Namespace, cfg: dict) -> int:
    """Befehle ohne JSON: Ausgabe der App gehört dem Nutzer."""
    rt = runtime.detect(cfg["runtime"])
    delay = int(cfg["autostop_delay"])
    if args.cmd == "_autostop":
        box.autostop(rt, args.name, args.delay)
        return 0
    if args.cmd == "shell":
        return box.run(rt, args.name, box.SHELL_ARGV, False, cfg["terminal"], delay)
    return box.run(rt, args.name, args.argv, args.terminal, cfg["terminal"], delay)


def split_run_args(tokens: list[str]) -> argparse.Namespace:
    """Zerlegt `run [--terminal] <box> [--terminal] [--] <cmd…>` von Hand.

    argparse.REMAINDER würde --terminal nach dem Box-Namen in den Befehl schieben.
    """
    terminal, name, rest = False, "", list(tokens)
    while rest:
        tok = rest.pop(0)
        if tok == "--terminal":
            terminal = True
        elif tok == "--":
            break
        elif not name:
            name = tok
        else:
            rest.insert(0, tok)
            break
    if not name:
        raise SystemExit("secbox-core run: Box-Name fehlt")
    return argparse.Namespace(cmd="run", name=name, terminal=terminal, argv=rest)


def main(argv: list[str] | None = None) -> int:
    tokens = sys.argv[1:] if argv is None else argv
    if tokens[:1] == ["run"] and not {"-h", "--help"} & set(tokens[1:3]):
        args = split_run_args(tokens[1:])
    else:
        args = _parser().parse_args(tokens)
    global _TEXT, _LANG, _CMD
    _TEXT = getattr(args, "text_out", False) or (args.cmd == "self-update" and args.text)
    _CMD = args.cmd
    _LANG = i18n.language()
    cfg = config.load()
    if args.cmd in ("run", "shell", "_autostop"):
        try:
            return _passthrough(args, cfg)
        except SecboxError as exc:
            print(f"secbox: {_(str(exc))}", file=sys.stderr)
            return 1
    try:
        data = _dispatch(args, cfg)
    except SecboxError as exc:
        emit("result", ok=False, error=str(exc))
        return 1
    except KeyboardInterrupt:
        emit("result", ok=False, error="abgebrochen")
        return 130
    except Exception as exc:  # noqa: BLE001 - die Oberfläche braucht immer eine Ergebniszeile
        emit("result", ok=False, error=f"Unerwarteter Fehler: {type(exc).__name__}: {exc}")
        return 1
    emit("result", ok=True, data=data)
    return 0
