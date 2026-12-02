#!/bin/sh
# secbox installieren (nur für den eigenen Nutzer, ohne sudo, ohne pip).
#   ./install.sh            Programm nach ~/.local installieren
#   ./install.sh --hypr     zusätzlich Tastenkürzel (SUPER+K, SUPER+SHIFT+K) in Hyprland einbinden
#   ./install.sh --matugen  zusätzlich Farben vom Wallpaper (matugen-Vorlage eintragen)
set -eu

src="$(cd "$(dirname "$0")" && pwd -P)"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
share="$data_home/secbox"
bindir="$HOME/.local/bin"
hypr_dir="$config_home/hypr"

want_hypr=0; want_matugen=0
for arg in "$@"; do
    case "$arg" in
        --hypr) want_hypr=1 ;;
        --matugen) want_matugen=1 ;;
        -h|--help) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unbekannte Option: $arg" >&2; exit 2 ;;
    esac
done

say() { printf '\033[1;34m::\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }

# ---- Voraussetzungen (nur prüfen, nichts installieren)
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null \
    || { echo "Python 3.10 oder neuer wird gebraucht" >&2; exit 1; }
command -v quickshell >/dev/null 2>&1 || warn "quickshell fehlt (Arch: pacman -S quickshell)"
if ! command -v docker >/dev/null 2>&1 && ! command -v podman >/dev/null 2>&1; then
    warn "Weder docker noch podman gefunden: secbox braucht eins davon"
elif command -v docker >/dev/null 2>&1 && ! command -v podman >/dev/null 2>&1 && ! id -nG | grep -qw docker; then
    warn "Dein Nutzer ist nicht in der Gruppe 'docker' (sudo usermod -aG docker \$USER, dann neu anmelden)"
fi

# ---- Dateien kopieren (alte Programmdateien von secbox werden ersetzt, Boxen bleiben)
say "Installiere nach $share"
mkdir -p "$share" "$bindir" "$data_home/applications"
rm -rf "$share/backend" "$share/qml"
mkdir -p "$share/backend"
cp -r "$src/backend/secbox" "$share/backend/secbox"
find "$share/backend" -name '__pycache__' -type d -prune -exec rm -rf {} +
cp -r "$src/qml" "$share/qml"
cp "$src/data/secbox.svg" "$share/secbox.svg"
install -m 755 "$src/bin/secbox" "$bindir/secbox"
install -m 755 "$src/bin/secbox-core" "$bindir/secbox-core"

sed -e "s|@BIN@|$bindir/secbox|g" -e "s|@ICON@|$share/secbox.svg|g" \
    "$src/data/secbox.desktop.in" > "$data_home/applications/secbox.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data_home/applications" 2>/dev/null || true

mkdir -p "$share/hypr"
sed "s|@BIN@|$bindir/secbox|g" "$src/hypr/secbox.lua.in" > "$share/hypr/secbox.lua"
sed "s|@BIN@|$bindir/secbox|g" "$src/hypr/secbox.conf.in" > "$share/hypr/secbox.conf"
cp "$src/matugen/secbox-colors.json.template" "$share/secbox-colors.json.template"

# Herkunft merken: daraus prüft secbox, ob es eine neuere Version gibt (Update-Knopf, `secbox update`)
if command -v git >/dev/null 2>&1 && git -C "$src" rev-parse --verify -q HEAD >/dev/null 2>&1; then
    {
        echo "repo=$src"
        echo "url=$(git -C "$src" remote get-url origin 2>/dev/null || true)"
        echo "branch=$(git -C "$src" rev-parse --abbrev-ref HEAD)"
        echo "rev=$(git -C "$src" rev-parse HEAD)"
    } > "$share/SOURCE"
else
    rm -f "$share/SOURCE"   # kein Git-Klon: Updates nur durch neues Herunterladen
fi
rm -f "${XDG_CACHE_HOME:-$HOME/.cache}/secbox/update-check.json"

case ":$PATH:" in *":$bindir:"*) ;; *) warn "$bindir ist nicht im PATH: Befehle wie 'secbox' gehen erst, wenn du es hinzufügst" ;; esac

# ---- Optional: Hyprland (schon eingebunden? Dann bei jedem Lauf mit aktualisieren, z. B. beim Update)
if [ "$want_hypr" = 0 ]; then
    for ext in lua conf; do
        [ -f "$hypr_dir/secbox.$ext" ] && cp "$share/hypr/secbox.$ext" "$hypr_dir/secbox.$ext"
    done
fi
if [ "$want_hypr" = 1 ]; then
    if [ -f "$hypr_dir/hyprland.lua" ]; then
        cp "$share/hypr/secbox.lua" "$hypr_dir/secbox.lua"
        if ! grep -q ">>> secbox" "$hypr_dir/hyprland.lua"; then
            cp "$hypr_dir/hyprland.lua" "$hypr_dir/hyprland.lua.secbox-backup-$(date +%Y%m%d-%H%M%S)"
            printf '\n-- >>> secbox (install.sh)\ndofile("%s")\n-- <<< secbox\n' "$hypr_dir/secbox.lua" >> "$hypr_dir/hyprland.lua"
        fi
        say "Hyprland (Lua): $hypr_dir/secbox.lua eingebunden"
    elif [ -f "$hypr_dir/hyprland.conf" ]; then
        cp "$share/hypr/secbox.conf" "$hypr_dir/secbox.conf"
        if ! grep -q ">>> secbox" "$hypr_dir/hyprland.conf"; then
            cp "$hypr_dir/hyprland.conf" "$hypr_dir/hyprland.conf.secbox-backup-$(date +%Y%m%d-%H%M%S)"
            printf '\n# >>> secbox (install.sh)\nsource = %s\n# <<< secbox\n' "$hypr_dir/secbox.conf" >> "$hypr_dir/hyprland.conf"
        fi
        say "Hyprland: $hypr_dir/secbox.conf eingebunden"
    else
        warn "Keine Hyprland-Config gefunden, übersprungen"
    fi
fi

# ---- Optional: matugen
if [ "$want_matugen" = 1 ]; then
    # gleiche Logik wie der Knopf in den Einstellungen der App (mit Backup, nur einmal)
    if "$bindir/secbox-core" theme-setup-matugen | tail -n 1 | grep -q '"ok": true'; then
        say "matugen: Vorlage eingetragen, Farben folgen jetzt dem Wallpaper"
    else
        warn "matugen-Vorlage konnte nicht eingetragen werden (ist matugen installiert?)"
    fi
fi

say "Fertig. Starten mit: secbox   (oder über den App-Launcher)"
[ "$want_hypr" = 1 ] || [ -f "$hypr_dir/secbox.lua" ] || [ -f "$hypr_dir/secbox.conf" ] \
    || echo "   Tastenkürzel SUPER+K für den Schnellstart: ./install.sh --hypr"
