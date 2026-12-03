# Backend-API (`secbox-core`)

Jede Oberfläche (Quickshell, später GTK/Qt …) spricht nur über dieses Programm mit Docker/Podman.

## Ausgabeformat

Verwaltungsbefehle schreiben **JSON-Lines** auf stdout. Die letzte Zeile ist immer das Ergebnis:

```json
{"event": "step", "text": "Image kalilinux/kali-rolling wird geladen …"}
{"event": "log",  "text": "latest: Pulling from kalilinux/kali-rolling"}
{"event": "result", "ok": true,  "data": { ... }}
{"event": "result", "ok": false, "error": "Box 'kali' gibt es nicht"}
```

`step` und `log` kommen nur bei langen Vorgängen (`create`, `recreate`, `install`, `setup`, `update`, `self-update`). Der Exit-Code ist 0 bei Erfolg, sonst 1.

Mit `secbox-core --text <befehl>` kommt statt JSON lesbarer Text (so ruft der Starter `secbox` die Terminal-Befehle auf). Meldungen erscheinen in der Sprache aus `$SECBOX_LANG` (`de`/`en`), sonst aus `settings.json` bzw. der Systemsprache.

## Befehle

| Befehl | `data` bei Erfolg |
|---|---|
| `info` | `{version, runtime, core}` |
| `list` | Liste von Boxen (siehe unten) |
| `create <name> [image] [--pentest-net\|--no-pentest-net]` | Box. Ohne Image gilt die Vorlage zum Namen (`kali`, `fedora` … siehe `presets`), inklusive deren Pentest-Voreinstellung. Mit Image ist das Pentest-Netzwerk nur mit `--pentest-net` an. |
| `recreate <name> [--pentest-net\|--no-pentest-net]` | Box: sichert den Container als Image (`localhost/secbox-<name>:snapshot`) und baut ihn mit aktuellen Einstellungen neu auf (gemeinsamer Ordner, Pentest-Netzwerk). Installierte Pakete, Home, Apps und Befehle bleiben. Schlägt etwas fehl, kommt die alte Box zurück. |
| `setup <name> <pkg\|@sammlung…> [--no-link]` | `{name, packages, linked, commands[{cmd, run, renamed}], apps[], missing[], skipped[{cmd, reason}], bin_dir_in_path}`: installiert und richtet Befehle (Wrapper) und grafische Apps ein. `@top10` usw. siehe `presets`. Belegte Befehlsnamen heißen `<box>-<befehl>`. |
| `presets` | `{distros: {name: {image, pentest}}, packs: {name: {title, packages}}}` |
| `start <name>` / `stop <name>` | Box |
| `rm <name> [--purge]` | `{name, unexported, purged}` |
| `apps <name>` | Liste `{id, name, comment, icon, terminal, categories, exported, command[]}` |
| `export <name> <app-id>` / `unexport <name> <app-id>` | `{name, app, file, icon}` / `{name, app, removed}` |
| `exported` | Liste `{box, app, name, icon, file, command[]}` aller exportierten Apps |
| `export-bin <name> <cmd> [--as NAME] [--auto-name] [--force]` / `unexport-bin <name> <host-name>` | `{name, cmd, run, renamed, file, host_also_has, bin_dir_in_path}` / `{name, cmd, removed}`. `cmd` ist der Name auf dem Host, `run` der Befehl in der Box. `--auto-name`: ist der Name belegt, wird `<box>-<cmd>` genommen; ein mit `--as` gewählter Name wird nie geändert. |
| `bins` | Liste `{box, cmd, run, file}` |
| `install <name> <pkg…>` | `{name, installed}` (nur installieren; in Pentest-Boxen danach die dumpcap-Rechte setzen) |
| `update <name>` | `{name}` |
| `terminal <name>` | `{name, terminal}`: öffnet ein Terminalfenster mit einer Shell in der Box, im gemeinsamen Ordner (falls vorhanden) |
| `theme-status [--quick]` | `{matugen, template_registered, matugen_config, matugen_file, accent_file, wallpaper, sources[], system_mode}`. `sources`: gefundene matugen-Ausgaben `{path, label, format: dump/flat/gtk, mtime}`, die neueste zuerst. `--quick` lässt die Wallpaper-Suche weg. |
| `theme-generate --color #rrggbb` | `{file, source, matugen}`: schreibt `accent.json` |
| `theme-generate --image <pfad>` | `{file, source, image}`: schreibt `matugen.json` |
| `theme-setup-matugen` | `{config, backup, generated, wallpaper}`: trägt die Vorlage in die matugen-Config ein |
| `update-check [--force]` | `{state, channel, version, rev, latest_version, latest_rev, notes[], commits[], repo, checked, reason?}`. `state`: `available`, `current`, `unknown` (nicht erreichbar), `missing` (Repo weg oder ungültig) oder `unsupported` (nicht aus einem Git-Klon installiert). Kanal `stable`: neuester Tag `vX.Y.Z`, `notes` aus dessen CHANGELOG.md. Kanal `main`: neuester Commit des Zweigs, `commits` = Commit-Titel. Ohne `--force` höchstens alle 15 min eine echte Abfrage. |
| `update-channel stable\|main` | `{channel}`: speichert den Kanal in config.json |
| `self-update` | `{from, to, changed, installed, version}`: Kanal `stable` spult auf den neuesten Tag vor (`merge --ff-only`), `main` macht `git pull --ff-only`, danach `install.sh`. Mit `step`/`log`-Zeilen. `--text` gibt lesbaren Text statt JSON aus, `--terminal` startet `secbox update --hold` in einem Terminalfenster und liefert `{terminal}`. |

Paletten-Format (`matugen.json`, `accent.json`): `{"source": "#hex", "mode": "dark"|"light", "dark": {...}, "light": {...}}` mit den Material-Schlüsseln aus `theme.KEYS`.

**Box:** `{name, image, pkgmgr, pentest, shared, running, status, memory (Bytes oder null), created, exported, commands, user?}`. `shared` ist der gemeinsame Ordner (leer bei Boxen vor 0.3.0).

## Ohne JSON

| Befehl | Zweck |
|---|---|
| `run <name> [--terminal] -- <cmd…>` | Programm in der Box ausführen. Ein-/Ausgabe und Exit-Code werden durchgereicht, danach Auto-Stop. `--terminal` öffnet ein Terminalfenster, wenn kein TTY da ist. Arbeitsordner: der aktuelle Ordner, wenn er im gemeinsamen Ordner der Box liegt, sonst das Home der Box. |
| `shell <name>` | interaktive Login-Shell (bash, sonst sh), Arbeitsordner wie bei `run` |

## Container-Konventionen

- Name `secbox-<name>`, Labels `secbox.managed=true`, `secbox.name`, `secbox.image`, `secbox.pkgmgr`, `secbox.pentest`, `secbox.user`, `secbox.shared`
- Gemeinsamer Ordner: `~/secbox/<name>` (oder `shared_dir` aus config.json), in der Box unter demselben absoluten Pfad eingebunden. `rm --purge` lässt ihn immer stehen.
- Hauptprozess: ein Leerlauf-`sh` mit der Kennung `secbox-idle`. Auto-Stop stoppt die Box, wenn sonst nichts mehr läuft.
- Sockets: `$XDG_RUNTIME_DIR/secbox/{wayland,xauthority}` sind Verweise, die vor jedem Start neu gesetzt und nach `/run/secbox/` in der Box gemountet werden.
