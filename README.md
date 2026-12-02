<div align="center">

<img src="data/secbox.svg" width="88" alt="">

# secbox

**Run Kali, Fedora, Ubuntu & more as lightweight containers – their apps open like native windows.**

A simple, GUI-driven alternative to a full VM manager: every distro lives in its own "box" (Docker or Podman).<br>
Wireshark opens as a normal window, `nmap` runs straight from your own terminal.<br>
A box only runs while you are using something from it.

**English** · [Deutsch](README.de.md)

<img src="docs/screenshots/manager.png" width="820" alt="secbox manager window with a Kali box">

</div>

## Why?

For cybersecurity, CCNA labs or just trying things out, you often need tools from other distributions. A VM is heavy: a second desktop, fixed RAM reservation, slow boot. Toolbox and Distrobox are light, but command-line only.

secbox sits in between:

- **lightweight:** containers instead of VMs, no second desktop. A stopped box uses no RAM at all.
- **seamless:** apps from a box show up in your app launcher and as commands in your terminal, with native Wayland and GPU acceleration.
- **with a GUI:** create boxes, install packages and export apps with a click, plus a quick-launch menu on a hotkey.

> The interface speaks English and German. It follows your system language; you can switch it under ⚙ → *Language*.

## Features

- **Box from any image**: the package manager (apt, dnf, microdnf, yum, pacman, zypper, apk) is detected automatically, and your user is created inside the box (same UID, passwordless `sudo`).
- **Apps in your launcher** (Rofi, Wofi, Fuzzel, Walker …), with the icon from the box.
- **Commands in your terminal**: `nmap`, `sqlmap` or `wireshark` become normal commands in `~/.local/bin`. Stdin/stdout, pipes and exit codes work as usual.
- **Auto-stop**: 30 s after the last app closes, the box stops. The next call starts it again in about a second.
- **Quick-launch menu** (`SUPER+K`): a small Rofi-like search window in the middle of the screen. Find apps and box terminals, start them with Enter.
- **Packages and upgrades** with a live log. For Kali there are presets like *Top 10 tools*, *Web* or *Wireless*.
- **Native Wayland** with XWayland as fallback, **GPU** via `/dev/dri` (Intel/AMD).
- **Pentest network** (optional per box): host network plus `NET_RAW`/`NET_ADMIN` for SYN scans, packet capture and Wi-Fi adapters.
- **Theming**: colors from your wallpaper via [matugen](https://github.com/InioX/matugen) or a fixed accent color, light or dark.
- **Self-update**: secbox tells you when a new version is available and updates itself with one click.
- **English and German**: follows your system language, switchable under ⚙ → *Language*.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/quick.png" alt="Quick-launch menu"><br><sub>Quick-launch menu on <code>SUPER+K</code></sub></td>
<td width="50%"><img src="docs/screenshots/new-box.png" alt="Create a new box"><br><sub>New box with distro presets</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/commands.png" alt="Export commands"><br><sub>Commands for your own terminal</sub></td>
<td width="50%"><img src="docs/screenshots/settings.png" alt="Theme settings"><br><sub>Theming: matugen or a fixed color</sub></td>
</tr>
</table>

## Installation

**Requirements:**

- Linux with a Wayland compositor that supports wlr-layer-shell (Hyprland, Sway, niri, river …)
- [Quickshell](https://quickshell.org) (Arch: `pacman -S quickshell`)
- Python ≥ 3.10 (standard library only)
- Docker (user in the `docker` group) or Podman

```sh
git clone https://github.com/Matthi1009/secbox.git
cd secbox
./install.sh             # into ~/.local, no sudo
./install.sh --hypr      # optional: hotkeys SUPER+K (quick launch) and SUPER+SHIFT+K (manager) for Hyprland
```

Then run `secbox` or pick "secbox" in your app launcher. Remove it with `./uninstall.sh`; your boxes and their home folders are kept.

`--hypr` appends a marked block to your `hyprland.lua` or `hyprland.conf` (with a backup first). It only contains the two hotkeys; the manager window behaves like any other app. On other compositors, bind `secbox quick` to a key yourself.

### Updating

When a new version is available, a bar **"New version available"** appears at the top when you open secbox, with *Update* and *Later*. Under ⚙ → *About secbox* you can see what's new and check manually. From the terminal:

```sh
secbox update
```

By default you only get **releases** (tagged versions like `v0.2.0`, see [CHANGELOG.md](CHANGELOG.md)). Under ⚙ → *About secbox* you can switch to "Every new commit" to follow every new commit on `main` instead (for testers).

The update fast-forwards the folder you installed from to the new release (or runs `git pull`), runs `install.sh` again and restarts the interface. Boxes, their home folders and your settings are not touched. If you changed something in the repo yourself, the update stops instead of overwriting your changes.

secbox checks at most every 15 minutes (`git ls-remote`, no account, no API). Without internet nothing happens. Note: one-click updates only work if you installed secbox with `git clone` and keep that folder.

## Getting started: Kali

1. **+ New box** → preset **Kali** → "Pentest network" is already on → **Create box** (about one minute).
2. Tab **Packages**: install `nmap wireshark` or one of the Kali presets.
3. Tab **Apps**: turn on "In launcher" for Wireshark. It now starts from Rofi & co. like a normal program.
4. Tab **Commands**: add `nmap`. Now this works in your own terminal:

```sh
nmap -sV scanme.nmap.org
```

The box starts by itself and stops again 30 s after the command finishes.

> **Red Hat:** real RHEL needs a subscription. The free image `registry.access.redhat.com/ubi9/ubi` only has part of the packages. Rocky Linux and AlmaLinux are free and 1:1 compatible, great for RHCSA practice.

## Command line

| Command | What it does |
|---|---|
| `secbox` | open the manager |
| `secbox new` / `secbox settings` | open "new box" or the settings directly |
| `secbox quick` | toggle the quick-launch menu |
| `secbox daemon` | keep running in the background so the menu opens instantly |
| `secbox quit` | quit the interface (boxes are independent of it) |
| `secbox update` | update secbox itself |
| `secbox-core list` | all boxes with status and RAM |
| `secbox-core create kali kalilinux/kali-rolling --pentest-net` | create a box |
| `secbox-core install kali nmap` | install packages |
| `secbox-core export-bin kali nmap` | make `nmap` a host command |
| `secbox-core shell kali` | shell inside the box |
| `secbox-core run kali -- sqlmap --version` | run a single command |

See `secbox-core --help` for everything. The JSON interface for building your own frontend is documented in [docs/API.md](docs/API.md) (German).

## Terminal

For terminal apps and "Open terminal", secbox picks in this order:

1. `terminal` from `~/.config/secbox/config.json`
2. the `$TERMINAL` environment variable
3. the first installed one of: kitty, foot, alacritty, wezterm, ghostty, konsole, gnome-terminal, ptyxis, kgx, xfce4-terminal, tilix, xterm

| Terminal | Invocation | Tested |
|---|---|---|
| kitty, foot | `kitty <command>` | ✓ |
| alacritty, ghostty, konsole, xterm | `… -e <command>` | ✓ (xterm via XWayland) |
| wezterm | `wezterm start -- <command>` | ✓ |
| gnome-terminal | `gnome-terminal -- <command>` | ✓ |
| GNOME Console (kgx) | `kgx -- <command>` | ✓ (window stays open after exit) |
| xfce4-terminal | `xfce4-terminal -x <command>` | ✓ |
| ptyxis | `ptyxis -- <command>` | invocation verified, needs a systemd user session (present on normal desktops) |
| tilix | `tilix -e <command>` | untested |

Each test checks that a command arrives with all its arguments, including spaces, `--` and option-like values such as `-x`.

## Theming and matugen

Under ⚙ in the sidebar:

- **From wallpaper (matugen):** secbox reads the colors matugen writes on every wallpaper change anyway and follows them live. Detected: `~/.cache/matugen/colors-gtk.css`, the palettes of WidgetDeck and serpantinum, and secbox's own template. The newest one wins. No config is changed for this.
  - If none of these files exist, "Add to matugen" adds a secbox template to `~/.config/matugen/config.toml` (marked block, backup first). Or generate the colors once with "Generate from an image now".
- **Fixed color:** eight presets or your own hex value. With matugen this becomes a real Material palette, without it a simple approximation.
- **Light or dark:** automatic, dark or light. "Automatic" means matugen's mode, otherwise the system setting (`color-scheme`). matugen's GTK CSS only has one mode; if it is the source, its mode applies.

secbox only calls matugen with `--dry-run`, so it never changes your wallpaper or renders other templates.

## How it works

```
 Quickshell UI          ──JSON lines──▶  secbox-core (Python)  ──▶  docker / podman
 app launcher, terminal ──────────────▶  secbox-core run <box> -- <command>
```

- Every box is a container `secbox-<name>` whose main process just waits. Apps run via `exec` with your UID; your Wayland socket is passed into the box.
- The box's home lives in `~/.local/share/secbox/boxes/<box>/home`. Your real home is deliberately **not** mounted.
- After every call a small background process checks whether anything is still running in the box and stops it otherwise.
- UI and backend are separate. A frontend for other desktops only needs the commands from [docs/API.md](docs/API.md).

## Where things live

| Path | Contents |
|---|---|
| `~/.local/share/secbox/boxes/<box>/home` | the box's home folder (kept when deleting a box, unless you choose to delete it) |
| `~/.local/share/applications/secbox-<box>_*.desktop` | exported apps |
| `~/.local/bin/<command>` | exported commands (marked with `# secbox-export`) |
| `~/.config/secbox/config.json` | optional: `runtime` (`docker`/`podman`), `terminal`, `autostop_delay` (seconds), `update_channel` (`stable`/`main`) |
| `~/.config/secbox/settings.json` | UI settings (theme, `language`: `auto`/`de`/`en`) |
| `~/.config/secbox/accent.json`, `matugen.json` | generated color palettes |
| `~/.local/share/secbox/SOURCE` | which git folder secbox was installed from (for updates) |

## Security

- A box is a container, **not a VM**: it shares the kernel with your system. For unknown malware, a real VM is the better choice.
- Members of the `docker` group effectively have root. Rootless Podman is safer and is preferred automatically when installed.
- The **pentest network** gives the box the host network and raw sockets. Only enable it for boxes with security tools.
- A box only gets the Wayland socket, not your whole `$XDG_RUNTIME_DIR`, so it cannot reach the session D-Bus.
- NVIDIA GPUs additionally need the `nvidia-container-toolkit`.
- Only scan and attack systems you own or have permission for: `scanme.nmap.org`, your own practice VMs, CTFs.

## Development

```sh
bin/secbox                                       # UI straight from the repo
bin/secbox-core list                             # backend straight from the repo
python3 -m unittest discover -s backend/tests    # tests (standard library only)
secbox log                                       # Quickshell log
```

New release: add a `## [X.Y.Z]` section to [CHANGELOG.md](CHANGELOG.md), commit, then run `./release.sh X.Y.Z`. It bumps the version, tags `vX.Y.Z`, pushes and (with `gh`) creates the GitHub release.

Tested on Arch Linux with Hyprland and Docker. Podman and other compositors should work but are barely tested yet. Feedback and pull requests are welcome.

## License

[MIT](LICENSE) © 2026 Matthi1009
