"""Alles in einem Schritt: Box aus Vorlage anlegen, Programme installieren und gleich benutzbar machen.

`setup` (im Terminal: `secbox add kali nmap wireshark`) installiert die Pakete und richtet danach ein:
  - Befehle im Terminal (Wrapper in ~/.local/bin); ist ein Name auf dem Host schon belegt,
    heißt der Befehl <box>-<name>, z. B. kali-wireshark
  - grafische Apps im App-Launcher
Statt Paketnamen gehen auch Sammlungen wie @top10 (siehe PACKS).
"""

import posixpath

from . import SecboxError, bins, box, pkgmanager
from .runtime import Runtime

# Vorlagen für `secbox create <name>` ohne Image: (Image, Pentest-Netzwerk)
DISTROS = {
    "kali": ("kalilinux/kali-rolling", True),
    "parrot": ("parrotsec/core", True),
    "fedora": ("registry.fedoraproject.org/fedora:latest", False),
    "rhel": ("registry.access.redhat.com/ubi9/ubi", False),
    "rocky": ("docker.io/rockylinux/rockylinux:9", False),
    "alma": ("docker.io/library/almalinux:9", False),
    "ubuntu": ("docker.io/library/ubuntu:24.04", False),
    "debian": ("docker.io/library/debian:stable", False),
    "arch": ("docker.io/library/archlinux:latest", False),
    "opensuse": ("registry.opensuse.org/opensuse/tumbleweed", False),
}

# Sammlungen (Kali/Parrot-Metapakete): Pakete + die Befehle, die danach im Terminal landen sollen.
# Befehle, die es in der Box nicht gibt, werden einfach übersprungen.
PACKS = {
    "top10": {
        "title": "Kali Top 10",
        "packages": ["kali-tools-top10"],
        "commands": ["nmap", "sqlmap", "hydra", "john", "msfconsole", "msfvenom", "aircrack-ng", "responder",
                     "netexec", "nxc", "crackmapexec", "wireshark", "burpsuite"],
    },
    "web": {
        "title": "Web",
        "packages": ["kali-tools-web"],
        "commands": ["sqlmap", "nikto", "gobuster", "ffuf", "wfuzz", "dirb", "wpscan", "commix", "burpsuite"],
    },
    "wireless": {
        "title": "WLAN",
        "packages": ["kali-tools-wireless"],
        "commands": ["aircrack-ng", "airodump-ng", "aireplay-ng", "airmon-ng", "reaver", "wifite", "kismet", "bully"],
    },
    "passwords": {
        "title": "Passwörter",
        "packages": ["kali-tools-passwords"],
        "commands": ["john", "hashcat", "hydra", "medusa", "crunch", "cewl", "ophcrack"],
    },
    "default": {
        "title": "Kali Standard (groß)",
        "packages": ["kali-linux-default"],
        "commands": ["nmap", "sqlmap", "hydra", "john", "hashcat", "msfconsole", "msfvenom", "gobuster", "nikto",
                     "aircrack-ng", "responder", "netexec", "nxc", "wireshark", "burpsuite", "searchsploit"],
    },
}

# Pakete, deren Befehle anders heißen als das Paket
PACKAGE_COMMANDS = {
    "metasploit-framework": ["msfconsole", "msfvenom"],
    "netexec": ["netexec", "nxc"],
    "aircrack-ng": ["aircrack-ng", "airodump-ng", "aireplay-ng", "airmon-ng"],
    "exploitdb": ["searchsploit"],
    "wireshark": ["wireshark", "tshark"],
    "tshark": ["tshark"],
    "bind9-dnsutils": ["dig", "nslookup"],
    "dnsutils": ["dig", "nslookup"],
    "bind-utils": ["dig", "nslookup"],
    "iputils-ping": ["ping"],
    "netcat-openbsd": ["nc"],
    "netcat-traditional": ["nc"],
    "ncat": ["ncat"],
    "python3": ["python3"],
    "nodejs": ["node"],
}


def resolve_distro(name: str, image: str | None, pentest: bool | None) -> tuple[str, bool]:
    """Image und Pentest-Netzwerk für `create`: ohne Image gilt die Vorlage zum Box-Namen."""
    if image:
        return image, bool(pentest)
    if name not in DISTROS:
        raise SecboxError(f"Kein Image angegeben und keine Vorlage „{name}“ "
                          f"(Vorlagen: {', '.join(DISTROS)})")
    preset_image, preset_pentest = DISTROS[name]
    return preset_image, preset_pentest if pentest is None else pentest


def expand(items: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Pakete, gewünschte Befehle und erwartete Befehle aus der Eingabe (Paketnamen oder @sammlung).

    Erwartet sind nur Befehle aus PACKAGE_COMMANDS: fehlen sie, wird das gemeldet. Sonst ist der Paketname nur
    ein Kandidat (Wortlisten, Bibliotheken … haben keinen Befehl), ebenso die Befehle von Sammlungen.
    """
    packages, commands, expected = [], [], []
    for item in items:
        if item.startswith("@"):
            pack = PACKS.get(item[1:])
            if not pack:
                raise SecboxError(f"Unbekannte Sammlung {item} (verfügbar: "
                                  f"{', '.join('@' + k for k in PACKS)})")
            packages += pack["packages"]
            commands += pack["commands"]
            continue
        packages.append(item)
        # Versions- oder Repo-Angaben abschneiden: nmap=7.94, extra/nmap
        base = item.split("=")[0].split(":")[0].rsplit("/", 1)[-1]
        own = PACKAGE_COMMANDS.get(base, [base])
        commands += own
        if base in PACKAGE_COMMANDS:
            expected += own[:1]
    pkgmanager.validate_packages(packages)
    valid = lambda names: list(dict.fromkeys(c for c in names if bins.CMD_RE.match(c)))  # noqa: E731
    return list(dict.fromkeys(packages)), valid(commands), valid(expected)


def setup(rt: Runtime, name: str, items: list[str], emit, delay: int, link: bool = True) -> dict:
    """Installiert Pakete und richtet Befehle (Terminal) und Apps (Launcher) ein.

    link=False: nur installieren (Sammlungen wie @top10 werden trotzdem aufgelöst).
    """
    packages, wanted, expected = expand(items)
    box.install(rt, name, packages, emit, delay)
    if not link:
        return {"name": name, "packages": packages, "linked": False, "commands": [], "apps": [], "missing": [],
                "skipped": [], "bin_dir_in_path": True}

    emit("step", text="Befehle und Apps werden eingerichtet …")
    commands, skipped = [], []
    for cmd in box.find_commands(rt, name, wanted, delay):
        try:
            res = bins.write_wrapper(box.core_path(), name, cmd, auto_name=True)
        except SecboxError as exc:
            skipped.append({"cmd": cmd, "reason": str(exc)})
            continue
        commands.append({"cmd": res["cmd"], "run": cmd, "renamed": res["renamed"]})
        emit("log", text=f"Befehl: {res['cmd']}" + (f" → {cmd}" if res["renamed"] else ""))
    found = {c["run"] for c in commands} | {s["cmd"] for s in skipped}
    missing = [c for c in expected if c not in found]

    # Grafische Apps dieser Programme in den Launcher (Terminal-Einträge wie Kalis Menü-Links nicht)
    apps = []
    for app in box.list_apps(rt, name):
        program = posixpath.basename(app["command"][0]) if app["command"] else ""
        if app["terminal"] or program not in wanted:
            continue
        if not app["exported"]:
            try:
                box.export_app(rt, name, app["id"], delay)
            except SecboxError as exc:
                skipped.append({"cmd": app["name"], "reason": str(exc)})
                continue
        apps.append(app["name"])
        emit("log", text=f"App im Launcher: {app['name']}")

    return {"name": name, "packages": packages, "linked": True, "commands": commands, "apps": sorted(set(apps)),
            "missing": missing, "skipped": skipped, "bin_dir_in_path": bins.bin_dir_in_path()}


def presets() -> dict:
    return {"distros": {k: {"image": v[0], "pentest": v[1]} for k, v in DISTROS.items()},
            "packs": {k: {"title": v["title"], "packages": v["packages"]} for k, v in PACKS.items()}}
