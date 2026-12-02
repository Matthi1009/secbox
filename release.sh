#!/bin/sh
# Neues Release veröffentlichen (nur für Entwickler von secbox).
#   ./release.sh 0.2.0
# Ablauf:
#   1. Prüft: Zweig main, keine ungespeicherten Änderungen, auf dem Stand von origin
#   2. CHANGELOG.md muss einen Abschnitt "## [0.2.0]" haben (was ist neu)
#   3. Setzt VERSION in backend/secbox/__init__.py, committet und erstellt den Tag v0.2.0
#   4. Fragt, ob gepusht und (mit gh) ein GitHub-Release erstellt werden soll
# Nutzer mit dem Update-Kanal "stable" bekommen erst danach die Update-Leiste.
set -eu

cd "$(dirname "$0")"
version="${1:-}"
say() { printf '\033[1;34m::\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!\033[0m %s\n' "$*" >&2; exit 1; }

# Nur X.Y.Z ohne führende Nullen (v01.2.3 wäre für den Updater dasselbe wie v1.2.3)
num='(0|[1-9][0-9]{0,3})'
printf '%s\n' "$version" | grep -Eqx "$num\.$num\.$num" || die "Aufruf: ./release.sh X.Y.Z (z. B. 0.2.0)"
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || die "Bitte auf dem Zweig main ausführen"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "Es gibt ungespeicherte Änderungen: erst committen"
git rev-parse -q --verify "refs/tags/v$version" >/dev/null && die "Tag v$version gibt es schon"

current="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' backend/secbox/__init__.py)"
[ -n "$current" ] || die "VERSION in backend/secbox/__init__.py nicht gefunden"
# Neue Version muss größer sein als die aktuelle und als jedes vorhandene Release
for older in "$current" $(git tag -l 'v[0-9]*' | sed 's/^v//'); do
    [ "$older" = "$version" ] && [ "$older" = "$current" ] && continue
    newest="$(printf '%s\n%s\n' "$older" "$version" | sort -V | tail -n1)"
    [ "$newest" = "$version" ] && [ "$older" != "$version" ] || die "$version ist nicht größer als $older"
done

# Was ist neu? Aus der eingecheckten CHANGELOG.md, denn genau die liest der Updater aus dem Release
git cat-file -e HEAD:CHANGELOG.md 2>/dev/null || die "CHANGELOG.md ist nicht eingecheckt: erst committen"
notes="$(git show HEAD:CHANGELOG.md | awk -v v="$version" '
    /^## / { show = (index($0, "[" v "]") > 0); next }
    show' | sed '/./,$!d')"
[ -n "$notes" ] || die "In CHANGELOG.md (committet) fehlt ein Abschnitt \"## [$version] - $(date +%F)\" mit den Neuerungen"

say "Hole den Stand von GitHub …"
git fetch --quiet origin main
[ "$(git rev-list --count HEAD..origin/main)" = 0 ] || die "origin/main hat neue Commits: erst git pull"

if [ "$current" != "$version" ]; then
    sed -i "s/^VERSION = \".*\"/VERSION = \"$version\"/" backend/secbox/__init__.py
    git add backend/secbox/__init__.py
    git commit -q -m "Version $version"
    say "VERSION auf $version gesetzt und committet"
fi
git tag -a "v$version" -m "secbox $version"
say "Tag v$version erstellt. Neuerungen:"
printf '%s\n' "$notes" | sed 's/^/   /'

undo="git tag -d v$version"
[ "$current" != "$version" ] && undo="$undo && git reset --hard HEAD~1"
printf '\nJetzt pushen (main + Tag)? [j/N] '
read -r answer || answer=""
case "$answer" in
    j|J|y|Y) ;;
    *) echo "Nicht gepusht. Später: git push --atomic origin main v$version"
       echo "Rückgängig machen: $undo"; exit 0 ;;
esac
# --atomic: main und Tag kommen zusammen an oder gar nicht
git push --atomic origin main "v$version" || die "Push fehlgeschlagen. Nochmal: git push --atomic origin main v$version  (rückgängig: $undo)"

if command -v gh >/dev/null 2>&1; then
    printf 'GitHub-Release mit diesen Neuerungen erstellen (gh)? [J/n] '
    read -r answer || answer=""
    case "$answer" in
        n|N) ;;
        *) printf '%s\n' "$notes" | gh release create "v$version" --title "secbox $version" --notes-file - \
               || die "gh ist fehlgeschlagen: Release auf GitHub von Hand anlegen (Tag v$version ist schon oben)" ;;
    esac
else
    echo "Tipp: Auf GitHub unter Releases → Draft a new release → Tag v$version die Neuerungen eintragen."
fi
say "Fertig: secbox $version ist veröffentlicht."
echo "Deine eigene Installation aktualisierst du mit ./install.sh"
