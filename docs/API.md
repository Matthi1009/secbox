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

`step` und `log` kommen nur bei langen Vorgängen (`create`, `install`, `update`, `self-update`). Der Exit-Code ist 0 bei Erfolg, sonst 1.

## Befehle

| Befehl | `data` bei Erfolg |
|---|---|
| `info` | `{version, runtime, core}` |
| `list` | Liste von Boxen (siehe unten) |
| `create <name> <image> [--pentest-net]` | Box |
| `start <name>` / `stop <name>` | Box |
| `rm <name> [--purge]` | `{name, unexported, purged}` |
| `apps <name>` | Liste `{id, name, comment, icon, terminal, categories, exported, command[]}` |
| `export <name> <app-id>` / `unexport <name> <app-id>` | `{name, app, file, icon}` / `{name, app, removed}` |
| `exported` | Liste `{box, app, name, icon, file, command[]}` aller exportierten Apps |
| `export-bin <name> <cmd> [--force]` / `unexport-bin <name> <cmd>` | `{name, cmd, file, host_also_has, bin_dir_in_path}` / `{name, cmd, removed}` |
| `bins` | Liste `{box, cmd, file}` |
| `install <name> <pkg…>` | `{name, installed}` |
| `update <name>` | `{name}` |
| `terminal <name>` | `{name, terminal}`: öffnet ein Terminalfenster mit einer Shell in der Box |
| `theme-status [--quick]` | `{matugen, template_registered, matugen_config, matugen_file, accent_file, wallpaper, sources[], system_mode}`. `sources`: gefundene matugen-Ausgaben `{path, label, format: dump/flat/gtk, mtime}`, die neueste zuerst. `--quick` lässt die Wallpaper-Suche weg. |
| `theme-generate --color #rrggbb` | `{file, source, matugen}`: schreibt `accent.json` |
| `theme-generate --image <pfad>` | `{file, source, image}`: schreibt `matugen.json` |
| `theme-setup-matugen` | `{config, backup, generated, wallpaper}`: trägt die Vorlage in die matugen-Config ein |
| `update-check [--force]` | `{state, channel, version, rev, latest_version, latest_rev, notes[], commits[], repo, checked, reason?}`. `state`: `available`, `current`, `unknown` (nicht erreichbar), `missing` (Repo weg oder ungültig) oder `unsupported` (nicht aus einem Git-Klon installiert). Kanal `stable`: neuester Tag `vX.Y.Z`, `notes` aus dessen CHANGELOG.md. Kanal `main`: neuester Commit des Zweigs, `commits` = Commit-Titel. Ohne `--force` höchstens alle 15 min eine echte Abfrage. |
| `update-channel stable\|main` | `{channel}`: speichert den Kanal in config.json |
| `self-update` | `{from, to, changed, installed, version}`: Kanal `stable` spult auf den neuesten Tag vor (`merge --ff-only`), `main` macht `git pull --ff-only`, danach `install.sh`. Mit `step`/`log`-Zeilen. `--text` gibt lesbaren Text statt JSON aus, `--terminal` startet `secbox update --hold` in einem Terminalfenster und liefert `{terminal}`. |

Paletten-Format (`matugen.json`, `accent.json`): `{"source": "#hex", "mode": "dark"|"light", "dark": {...}, "light": {...}}` mit den Material-Schlüsseln aus `theme.KEYS`.

**Box:** `{name, image, pkgmgr, pentest, running, status, memory (Bytes oder null), created, exported, commands, user?}`

## Ohne JSON

| Befehl | Zweck |
|---|---|
| `run <name> [--terminal] -- <cmd…>` | Programm in der Box ausführen. Ein-/Ausgabe und Exit-Code werden durchgereicht, danach Auto-Stop. `--terminal` öffnet ein Terminalfenster, wenn kein TTY da ist. |
| `shell <name>` | interaktive Login-Shell (bash, sonst sh) |

## Container-Konventionen

- Name `secbox-<name>`, Labels `secbox.managed=true`, `secbox.name`, `secbox.image`, `secbox.pkgmgr`, `secbox.pentest`, `secbox.user`
- Hauptprozess: ein Leerlauf-`sh` mit der Kennung `secbox-idle`. Auto-Stop stoppt die Box, wenn sonst nichts mehr läuft.
- Sockets: `$XDG_RUNTIME_DIR/secbox/{wayland,xauthority}` sind Verweise, die vor jedem Start neu gesetzt und nach `/run/secbox/` in der Box gemountet werden.
