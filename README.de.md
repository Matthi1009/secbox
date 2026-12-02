<div align="center">

<img src="data/secbox.svg" width="88" alt="">

# secbox

**Linux-Distros als leichte Container, deren Programme sich wie native Apps verhalten.**

Kali, Fedora, Rocky, Ubuntu, Arch … laufen jeweils in einer eigenen „Box“ (Docker oder Podman).<br>
Wireshark öffnet sich als normales Fenster, `nmap` tippst du direkt in dein Terminal.<br>
Eine Box läuft nur, solange du etwas aus ihr benutzt.

[English](README.md) · **Deutsch**

<img src="docs/screenshots/manager.png" width="820" alt="Verwaltungsfenster von secbox mit einer Kali-Box">

</div>

## Warum?

Für Cybersecurity, CCNA oder einfach zum Ausprobieren braucht man oft Werkzeuge aus anderen Distributionen. Eine VM ist schwer: eigener Desktop, feste RAM-Reservierung, langsamer Start. Toolbox und Distrobox sind leicht, aber reine Kommandozeile.

secbox liegt dazwischen:

- **leicht:** Container statt VM, kein zweiter Desktop. Eine gestoppte Box kostet keinen RAM.
- **nahtlos:** Programme aus der Box erscheinen im App-Launcher und als Befehle im Terminal, mit nativem Wayland und GPU.
- **mit Oberfläche:** Boxen anlegen, Pakete installieren und Apps freigeben per Klick, dazu ein Schnellstart-Menü per Tastenkürzel.

## Funktionen

- **Box aus jedem Image**: Der Paketmanager (apt, dnf, microdnf, yum, pacman, zypper, apk) wird erkannt, und dein Benutzer wird in der Box angelegt (gleiche UID, `sudo` ohne Passwort).
- **Apps in den Launcher** (Rofi, Wofi, Fuzzel, Walker …), mit dem Icon aus der Box.
- **Befehle ins Terminal**: `nmap`, `sqlmap` oder `wireshark` werden zu normalen Kommandos in `~/.local/bin`. Ein- und Ausgabe, Pipes und Exit-Codes funktionieren wie gewohnt.
- **Auto-Stop**: 30 s nach dem Schließen der letzten App stoppt die Box. Der nächste Aufruf startet sie in etwa einer Sekunde.
- **Schnellstart-Menü** (`SUPER+K`): ein kleines Suchfenster wie Rofi in der Bildschirmmitte. Apps und Box-Terminals finden und mit Enter starten.
- **Pakete und Updates** mit Live-Log. Für Kali gibt es Vorschläge wie *Top 10 Tools*, *Web* oder *WLAN*.
- **Wayland nativ** mit XWayland als Fallback, **GPU** über `/dev/dri` (Intel/AMD).
- **Pentest-Netzwerk** (optional pro Box): Host-Netz plus `NET_RAW`/`NET_ADMIN` für SYN-Scans, Mitschnitte und WLAN-Adapter.
- **Design**: Farben vom Wallpaper über [matugen](https://github.com/InioX/matugen) oder eine feste Farbe, dazu hell oder dunkel.
- **Selbst-Update**: secbox meldet neue Versionen und aktualisiert sich mit einem Klick.
- **Deutsch und Englisch**: folgt der Systemsprache, umstellbar unter ⚙ → *Sprache*.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/quick.png" alt="Schnellstart-Menü"><br><sub>Schnellstart-Menü mit <code>SUPER+K</code></sub></td>
<td width="50%"><img src="docs/screenshots/new-box.png" alt="Neue Box anlegen"><br><sub>Neue Box mit Vorschlägen</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/commands.png" alt="Befehle exportieren"><br><sub>Befehle fürs eigene Terminal</sub></td>
<td width="50%"><img src="docs/screenshots/settings.png" alt="Design-Einstellungen"><br><sub>Design: matugen oder feste Farbe</sub></td>
</tr>
</table>

## Installation

**Voraussetzungen:**

- Linux mit einem Wayland-Compositor, der wlr-layer-shell kann (Hyprland, Sway, niri, river …)
- [Quickshell](https://quickshell.org) (Arch: `pacman -S quickshell`)
- Python ≥ 3.10 (nur die Standardbibliothek)
- Docker (Nutzer in der Gruppe `docker`) oder Podman

```sh
git clone https://github.com/Matthi1009/secbox.git
cd secbox
./install.sh             # nach ~/.local, ohne sudo
./install.sh --hypr      # optional: Tastenkürzel SUPER+K (Schnellstart) und SUPER+SHIFT+K (Verwaltung) in Hyprland
```

Danach `secbox` starten oder „secbox“ im App-Launcher wählen. Entfernen mit `./uninstall.sh`: Deine Boxen und ihre Home-Ordner bleiben dabei erhalten.

`--hypr` hängt einen markierten Block an deine `hyprland.lua` bzw. `hyprland.conf` an und legt vorher ein Backup an. Er enthält nur die beiden Tastenkürzel; das Verwaltungsfenster verhält sich wie jedes andere Programm. Bei anderen Compositors bindest du `secbox quick` selbst an eine Taste.

### Aktualisieren

Gibt es eine neue Version, erscheint beim Öffnen von secbox oben eine Leiste **„Neue Version verfügbar“** mit *Aktualisieren* und *Später*. Unter ⚙ → *Über secbox* siehst du, was neu ist, und kannst von Hand nachsehen. Im Terminal geht dasselbe mit:

```sh
secbox update
```

Standardmäßig bekommst du nur **Releases**, also fertige Versionen wie `v0.2.0` (siehe [CHANGELOG.md](CHANGELOG.md)). Unter ⚙ → *Über secbox* kannst du auf „Jeder neue Stand“ umstellen, dann bekommst du jeden neuen Commit auf `main` (für Tester).

Das Update spult den Ordner, aus dem du installiert hast, auf das neue Release vor (bzw. macht `git pull`) und führt `install.sh` erneut aus. Danach startet die Oberfläche neu. Boxen, deren Home-Ordner und deine Einstellungen bleiben unberührt. Hast du im Repo selbst etwas geändert, bricht das Update ab, statt deine Änderungen zu überschreiben.

secbox fragt höchstens alle 15 Minuten bei GitHub nach (`git ls-remote`, ohne Konto und ohne API). Ohne Internet passiert einfach nichts. Wichtig: Updates per Knopf gehen nur, wenn du secbox mit `git clone` geholt hast und den Ordner behältst.

## Erste Schritte: Kali

1. **+ Neue Box** → Vorschlag **Kali** → „Pentest-Netzwerk“ ist schon an → **Box anlegen** (etwa 1 Minute).
2. Reiter **Pakete**: `nmap wireshark` oder einen Kali-Vorschlag installieren.
3. Reiter **Apps**: Bei Wireshark „Im Launcher“ einschalten. Danach startet es aus Rofi & Co. wie ein normales Programm.
4. Reiter **Befehle**: `nmap` hinzufügen. Danach geht im eigenen Terminal:

```sh
nmap -sV scanme.nmap.org
```

Die Box startet dabei von selbst und stoppt 30 s nach dem Ende wieder.

> **Red Hat:** Echtes RHEL braucht ein Abo. Das freie Image `registry.access.redhat.com/ubi9/ubi` hat nur einen Teil der Pakete. Rocky Linux und AlmaLinux sind kostenlos und 1:1 kompatibel, ideal für RHCSA-Übungen.

## Bedienung ohne Oberfläche

| Befehl | Wirkung |
|---|---|
| `secbox` | Verwaltung öffnen |
| `secbox new` / `secbox settings` | direkt „Neue Box“ bzw. die Einstellungen |
| `secbox quick` | Schnellstart-Menü ein/aus |
| `secbox daemon` | dauerhaft im Hintergrund, damit das Menü ohne Verzögerung aufgeht |
| `secbox quit` | Oberfläche beenden (Boxen laufen davon unabhängig) |
| `secbox update` | secbox selbst aktualisieren |
| `secbox-core list` | alle Boxen mit Status und RAM |
| `secbox-core create kali kalilinux/kali-rolling --pentest-net` | Box anlegen |
| `secbox-core install kali nmap` | Pakete installieren |
| `secbox-core export-bin kali nmap` | `nmap` als Befehl im Host |
| `secbox-core shell kali` | Shell in der Box |
| `secbox-core run kali -- sqlmap --version` | einzelnen Befehl ausführen |

Alle Befehle stehen in `secbox-core --help`. Die JSON-Schnittstelle für eigene Oberflächen ist in [docs/API.md](docs/API.md) beschrieben.

## Terminal

Für Terminal-Apps und „Terminal öffnen“ nimmt secbox in dieser Reihenfolge:

1. `terminal` aus `~/.config/secbox/config.json`
2. die Umgebungsvariable `$TERMINAL`
3. das erste installierte aus: kitty, foot, alacritty, wezterm, ghostty, konsole, gnome-terminal, ptyxis, kgx, xfce4-terminal, tilix, xterm

| Terminal | Aufruf | Getestet |
|---|---|---|
| kitty, foot | `kitty <befehl>` | ✓ |
| alacritty, ghostty, konsole, xterm | `… -e <befehl>` | ✓ (xterm über XWayland) |
| wezterm | `wezterm start -- <befehl>` | ✓ |
| gnome-terminal | `gnome-terminal -- <befehl>` | ✓ |
| GNOME Konsole (kgx) | `kgx -- <befehl>` | ✓ (Fenster bleibt nach dem Ende offen) |
| xfce4-terminal | `xfce4-terminal -x <befehl>` | ✓ |
| ptyxis | `ptyxis -- <befehl>` | Aufruf geprüft, braucht eine systemd-Nutzersitzung (auf normalen Desktops vorhanden) |
| tilix | `tilix -e <befehl>` | ungetestet |

Getestet wurde jeweils, ob ein Befehl mit allen Argumenten ankommt, auch mit Leerzeichen, `--` und Optionen wie `-x`.

## Design und matugen

Unter ⚙ in der Seitenleiste:

- **Vom Wallpaper (matugen):** secbox liest die Farben, die matugen bei jedem Wallpaper-Wechsel sowieso schreibt, und folgt ihnen live. Erkannt werden `~/.cache/matugen/colors-gtk.css`, die Paletten von WidgetDeck und serpantinum sowie die eigene secbox-Vorlage. Die neueste gewinnt. An keiner Config wird dafür etwas geändert.
  - Gibt es noch keine dieser Dateien, trägt „In matugen eintragen“ eine eigene Vorlage in `~/.config/matugen/config.toml` ein (markierter Block, vorher Backup). Oder du erzeugst die Farben einmalig mit „Jetzt aus einem Bild erzeugen“.
- **Feste Farbe:** acht Vorschläge oder ein eigener Hex-Wert. Mit matugen entsteht daraus eine echte Material-Palette, ohne matugen eine einfache Näherung.
- **Hell oder dunkel:** automatisch, dunkel oder hell. „Automatisch“ heißt bei matugen: dessen Modus, sonst die System-Einstellung (`color-scheme`). Die GTK-CSS von matugen kennt nur einen Modus; ist sie die Quelle, gilt deren Modus.

secbox ruft matugen nur mit `--dry-run` auf und setzt deshalb nie dein Wallpaper und rendert keine anderen Templates.

## So funktioniert es

```
 Quickshell-Oberfläche  ──JSON-Lines──▶  secbox-core (Python)  ──▶  docker / podman
 App-Launcher, Terminal ──────────────▶  secbox-core run <box> -- <befehl>
```

- Jede Box ist ein Container `secbox-<name>`, dessen Hauptprozess nur wartet. Programme laufen per `exec` mit deiner UID, dein Wayland-Socket wird in die Box gereicht.
- Das Home der Box liegt in `~/.local/share/secbox/boxes/<box>/home`. Dein echtes Home wird bewusst **nicht** eingebunden.
- Nach jedem Aufruf prüft ein kleiner Hintergrundprozess, ob in der Box noch etwas läuft, und stoppt sie sonst.
- Oberfläche und Backend sind getrennt. Eine Oberfläche für andere Desktops braucht nur die Befehle aus [docs/API.md](docs/API.md).

## Wo liegt was?

| Pfad | Inhalt |
|---|---|
| `~/.local/share/secbox/boxes/<box>/home` | Home-Ordner der Box (bleibt beim Löschen, außer mit „Home löschen“) |
| `~/.local/share/applications/secbox-<box>_*.desktop` | exportierte Apps |
| `~/.local/bin/<befehl>` | exportierte Befehle (markiert mit `# secbox-export`) |
| `~/.config/secbox/config.json` | optional: `runtime` (`docker`/`podman`), `terminal`, `autostop_delay` (Sekunden), `update_channel` (`stable`/`main`) |
| `~/.config/secbox/settings.json` | Einstellungen der Oberfläche (Design, `language`: `auto`/`de`/`en`) |
| `~/.config/secbox/accent.json`, `matugen.json` | erzeugte Farbpaletten |
| `~/.local/share/secbox/SOURCE` | aus welchem Git-Ordner installiert wurde (für Updates) |

## Sicherheit

- Eine Box ist ein Container, **keine VM**: Sie teilt sich den Kernel mit deinem System. Für unbekannte Malware ist eine echte VM die bessere Wahl.
- Mitglieder der Gruppe `docker` haben faktisch Root-Rechte. Rootless Podman ist sicherer und wird automatisch bevorzugt, wenn es installiert ist.
- Das **Pentest-Netzwerk** gibt der Box das Host-Netz und Raw-Sockets. Schalte es nur für Boxen mit Sicherheits-Tools ein.
- Die Box bekommt nur den Wayland-Socket und nicht das ganze `$XDG_RUNTIME_DIR`. So kommt sie nicht an den Session-D-Bus.
- NVIDIA-GPUs brauchen zusätzlich das `nvidia-container-toolkit`.
- Scanne und greife nur Systeme an, die dir gehören oder für die du eine Erlaubnis hast: `scanme.nmap.org`, eigene Übungs-VMs, CTFs.

## Entwicklung

```sh
bin/secbox                                       # Oberfläche direkt aus dem Repo
bin/secbox-core list                             # Backend direkt aus dem Repo
python3 -m unittest discover -s backend/tests    # Tests (nur Standardbibliothek)
secbox log                                       # Log von Quickshell
```

Neues Release: in [CHANGELOG.md](CHANGELOG.md) einen Abschnitt `## [X.Y.Z]` ergänzen, committen, dann `./release.sh X.Y.Z`. Das Skript setzt die Version, erstellt den Tag `vX.Y.Z`, pusht und legt (mit `gh`) das GitHub-Release an.

Getestet unter Arch Linux mit Hyprland und Docker. Podman und andere Compositors sollten funktionieren, sind aber noch kaum erprobt. Rückmeldungen und Pull Requests sind willkommen.

## Lizenz

[MIT](LICENSE) © 2026 Matthi1009
