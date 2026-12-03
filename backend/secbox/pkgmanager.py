"""Paketmanager im Image erkennen und passende Shell-Befehle bauen."""

import re
import shlex

from . import SecboxError

# Reihenfolge ist wichtig: dnf vor yum, weil neuere Fedora/RHEL beide haben
DETECT_SCRIPT = (
    'for p in apt-get dnf microdnf yum pacman zypper apk; do '
    'if command -v "$p" >/dev/null 2>&1; then echo "$p"; exit 0; fi; done; exit 3'
)

_BINARY_TO_MANAGER = {
    "apt-get": "apt", "dnf": "dnf", "microdnf": "microdnf", "yum": "yum",
    "pacman": "pacman", "zypper": "zypper", "apk": "apk",
}

_APT_ENV = "export DEBIAN_FRONTEND=noninteractive; "

_INSTALL = {
    "apt": _APT_ENV + "apt-get update && apt-get install -y {pkgs}",
    "dnf": "dnf install -y {pkgs}",
    "microdnf": "microdnf install -y {pkgs}",
    "yum": "yum install -y {pkgs}",
    "pacman": "pacman -Syu --noconfirm --needed {pkgs}",
    "zypper": "zypper -n install {pkgs}",
    "apk": "apk add {pkgs}",
}

_UPGRADE = {
    "apt": _APT_ENV + "apt-get update && apt-get full-upgrade -y",
    "dnf": "dnf upgrade -y",
    "microdnf": "microdnf upgrade -y",
    "yum": "yum update -y",
    "pacman": "pacman -Syu --noconfirm",
    "zypper": "zypper -n update",
    "apk": "apk update && apk upgrade",
}

MANAGERS = tuple(_INSTALL)

# Nach Installation/Update in Pentest-Boxen: Wireshark/tcpdump dürfen ohne root mitschneiden.
# Die Box hat NET_RAW/NET_ADMIN; dumpcap braucht sie zusätzlich als Datei-Capability.
# Pakete setzen sie bei Updates zurück, darum nach jedem Lauf erneut.
PENTEST_FIXUP = (
    "if [ -f /usr/bin/dumpcap ] && command -v setcap >/dev/null 2>&1; then "
    "setcap cap_net_raw,cap_net_admin+eip /usr/bin/dumpcap || true; fi"
)


# Wer in der Box (Terminal öffnen, SUPER+K → Terminal) `secbox` tippt, bekommt einen Hinweis statt
# "command not found": secbox-Befehle gehören ins normale Terminal außerhalb der Box.
BOX_HINT = r"""mkdir -p /usr/local/bin
if [ ! -e /usr/local/bin/secbox ] || grep -q secbox-hint /usr/local/bin/secbox 2>/dev/null; then
cat > /usr/local/bin/secbox <<'SECBOX_HINT_END'
#!/bin/sh
# secbox-hint (von secbox angelegt)
echo "Du bist gerade IN einer secbox-Box. secbox-Befehle gehen in deinem normalen Terminal (außerhalb der Box)." >&2
echo "You are INSIDE a secbox box. secbox commands work in your normal terminal (outside the box)." >&2
echo "Hier rufst du die Programme der Box direkt auf, z. B. nmap / Run the box's programs directly here, e.g. nmap" >&2
exit 1
SECBOX_HINT_END
chmod 755 /usr/local/bin/secbox
fi"""


def with_fixups(script: str, pentest: bool) -> str:
    """Hängt die Nacharbeiten an, ohne den Exit-Code des eigentlichen Skripts zu verlieren."""
    extra = BOX_HINT + ("\n" + PENTEST_FIXUP if pentest else "")
    return f"{script}\nrc=$?\n{extra}\nexit $rc"

# Erlaubte Zeichen in Paketnamen (deckt apt, rpm, pacman, apk ab), keine Shell-Sonderzeichen
_PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._:@/=<>~-]*$")


def from_binary(binary: str) -> str:
    try:
        return _BINARY_TO_MANAGER[binary.strip()]
    except KeyError:
        raise SecboxError(f"Unbekannter Paketmanager '{binary.strip()}'") from None


def validate_packages(pkgs: list[str]) -> list[str]:
    if not pkgs:
        raise SecboxError("Keine Pakete angegeben")
    for pkg in pkgs:
        if not _PKG_RE.match(pkg):
            raise SecboxError(f"Ungültiger Paketname: {pkg!r}")
    return pkgs


def install_command(manager: str, pkgs: list[str]) -> str:
    if manager not in _INSTALL:
        raise SecboxError(f"Paketmanager '{manager}' wird nicht unterstützt")
    quoted = " ".join(shlex.quote(p) for p in validate_packages(pkgs))
    return _INSTALL[manager].format(pkgs=quoted)


def upgrade_command(manager: str) -> str:
    if manager not in _UPGRADE:
        raise SecboxError(f"Paketmanager '{manager}' wird nicht unterstützt")
    return _UPGRADE[manager]


def setup_script(manager: str) -> str:
    """Shell-Skript, das in einer frischen Box als root läuft.

    Argumente: $1 = Nutzername, $2 = UID, $3 = GID.
    Nutzt nur grep/sed/cat, damit es auch in Minimal-Images ohne useradd/awk läuft.
    """
    install_sudo = install_command(manager, ["sudo"])
    return f"""set -e
user="$1"; uid="$2"; gid="$3"; home="/home/$user"

echo ">> sudo installieren"
if ! command -v sudo >/dev/null 2>&1; then
    {install_sudo}
fi

echo ">> Nutzer $user ($uid:$gid) anlegen"
old=$(grep -E "^[^:]*:[^:]*:$uid:" /etc/passwd | cut -d: -f1 | head -n1 || true)
# Einträge mit gleichem Namen oder gleicher UID entfernen (z. B. 'ubuntu' mit UID 1000)
# case-Muster mit Anführungszeichen vergleichen wörtlich (Punkte im Namen sind kein Regex)
for f in /etc/passwd /etc/shadow; do
    [ -f "$f" ] || continue
    kept=$(while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            "$user":*) ;;
            *) if [ -n "$old" ] && [ "${{line%%:*}}" = "$old" ]; then :; else printf '%s\\n' "$line"; fi ;;
        esac
    done < "$f")
    printf '%s\\n' "$kept" | sed '/^$/d' > "$f"
done
shell=/bin/sh
[ -x /bin/bash ] && shell=/bin/bash
echo "$user:x:$uid:$gid:$user:$home:$shell" >> /etc/passwd
[ -f /etc/shadow ] && echo "$user:*:19000:0:99999:7:::" >> /etc/shadow
grep -qE "^[^:]*:[^:]*:$gid:" /etc/group || echo "$user:x:$gid:" >> /etc/group

mkdir -p /etc/sudoers.d
echo "$user ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/secbox
chmod 0440 /etc/sudoers.d/secbox

mkdir -p "$home"
if [ -z "$(ls -A "$home" 2>/dev/null)" ] && [ -d /etc/skel ]; then
    cp -a /etc/skel/. "$home"/ 2>/dev/null || true
    chown -R "$uid:$gid" "$home" 2>/dev/null || true
fi
echo ">> fertig"
""".replace('echo ">> fertig"', BOX_HINT + '\necho ">> fertig"')
