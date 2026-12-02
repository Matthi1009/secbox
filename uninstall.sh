#!/bin/sh
# secbox deinstallieren. Boxen, deren Home-Ordner und exportierte Apps bleiben erhalten;
# die löschst du vorher in der App (Box -> Löschen) oder mit: secbox-core rm <name> --purge
set -eu

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
share="$data_home/secbox"
hypr_dir="$config_home/hypr"

if command -v secbox >/dev/null 2>&1; then secbox quit 2>/dev/null || true; fi

rm -f "$HOME/.local/bin/secbox" "$HOME/.local/bin/secbox-core" "$data_home/applications/secbox.desktop"
rm -rf "$share/backend" "$share/qml" "$share/hypr"
rm -f "$share/secbox.svg" "$share/secbox-colors.json.template" "$share/SOURCE"
rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/secbox"

# Markierte Blöcke aus Hyprland- und matugen-Config entfernen
for f in "$hypr_dir/hyprland.lua" "$hypr_dir/hyprland.conf" "$config_home/matugen/config.toml"; do
    [ -f "$f" ] || continue
    # Nur löschen, wenn Anfangs- UND Endmarke da sind (sonst würde sed bis zum Dateiende löschen)
    if grep -q "^[#-]* *>>> secbox" "$f" && grep -q "^[#-]* *<<< secbox" "$f"; then
        cp "$f" "$f.secbox-uninstall-backup-$(date +%Y%m%d-%H%M%S)"
        sed -i '/^[#-]* *>>> secbox/,/^[#-]* *<<< secbox/d' "$f"
    elif grep -q ">>> secbox" "$f"; then
        echo "Hinweis: secbox-Block in $f unvollständig, bitte von Hand entfernen" >&2
    fi
done
rm -f "$hypr_dir/secbox.lua" "$hypr_dir/secbox.conf"

echo "secbox entfernt. Boxen und Daten liegen weiter in $share/boxes."
