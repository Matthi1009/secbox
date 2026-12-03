# Changelog

All notable changes to secbox. secbox shows the entries of newer releases in its update bar.
New entries go on top: `## [X.Y.Z] - YYYY-MM-DD`, then one `-` line per change.

## [0.3.1] - 2026-12-03

- The "Open terminal" button is now called "Terminal in the box", so it's clear the shell runs inside the box
- Typing `secbox` inside a box shows a hint to use your normal terminal instead of "command not found"
- Rebuilding a box (`secbox recreate`) also applies these fixes and the Wireshark permissions

## [0.3.0] - 2026-12-03

- Shared folder per box (`~/secbox/<box>`): exchange files with the box; commands run there work in that folder
- The box still can't see the rest of your home; deleting a box never touches its shared folder
- `secbox recreate <box>`: rebuild a box keeping all installed programs, e.g. to add the shared folder or switch the pentest network (`--pentest` / `--no-pentest`)
- Interface: shared folder shown per box (click opens it), "Rebuild" button for older boxes, "Open terminal" starts in the shared folder
- install.sh speaks English and German, shows exactly how to fix PATH and what to do next

## [0.2.0] - 2026-12-03

- New terminal commands: `secbox create kali`, `secbox add kali nmap wireshark`, `secbox cmd`, `secbox list`, `secbox shell`, `secbox presets`
- `secbox add` installs packages and sets up commands and launcher apps in one step; Kali collections like `@top10`
- Commands that already exist on your system get a box prefix automatically (e.g. `kali-wireshark`) instead of an error
- Wireshark can capture without root in boxes with the pentest network (set after every install and update)
- Packages tab: "Set up right away" switch, Kali collections set up their commands too
- README: terminal quick start, troubleshooting and English screenshots

## [0.1.0] - 2026-12-02

- First release: Linux distros (Kali, Fedora, Ubuntu, Arch …) as lightweight Docker/Podman boxes
- Export apps to your app launcher and commands to your terminal
- Auto-stop when the last app closes, native Wayland and GPU
- Quick-launch menu (SUPER+K), theming with matugen or a fixed color
- Self-update from GitHub releases
- English and German interface
