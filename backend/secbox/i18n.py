"""Sprache der Meldungen: Deutsch (Quelltext) oder Englisch.

Die Meldungen im Code bleiben deutsch. Erst bei der Ausgabe (cli.emit) übersetzt translate() sie anhand
der Vorlagen unten ins Englische. {name} in einer Vorlage steht für einen beliebigen Teil, der selbst
wieder übersetzt wird (z. B. der Grund in „Update nicht möglich: {reason}. …“). Unbekannte Texte
bleiben unverändert, so kann nie eine Meldung verloren gehen.

Sprache: $SECBOX_LANG (setzt die Oberfläche), sonst "language" in ~/.config/secbox/settings.json,
sonst die Systemsprache ($LC_ALL, $LC_MESSAGES, $LANG): Deutsch bei de_*, sonst Englisch.
"""

import functools
import json
import os
import re

from . import paths

LANGUAGES = ("de", "en")

EN = {
    # Allgemein, CLI
    "Fertig": "Done",
    "abgebrochen": "cancelled",
    "Unerwarteter Fehler: {error}": "Unexpected error: {error}",
    "Unbekannter Befehl {cmd}": "Unknown command {cmd}",
    "secbox ist jetzt auf Version {version}": "secbox is now at version {version}",
    "Keine neuen Änderungen, secbox {version} wurde neu installiert": "No new changes, secbox {version} was reinstalled",
    "secbox {version} ist schon das neueste Release": "secbox {version} is already the newest release",
    "{path} ist kaputt, bitte von Hand prüfen ({error})": "{path} is broken, please check it by hand ({error})",
    # Runtime
    "{runtime} konnte nicht gestartet werden: {error}": "{runtime} could not be started: {error}",
    "{runtime} {cmd} ist fehlgeschlagen": "{runtime} {cmd} failed",
    "Befehl konnte nicht gestartet werden: {error}": "Command could not be started: {error}",
    "Unbekannte Runtime {name} (erlaubt: docker, podman)": "Unknown runtime {name} (allowed: docker, podman)",
    "{name} ist nicht installiert": "{name} is not installed",
    "Weder Docker noch Podman ist installiert": "Neither Docker nor Podman is installed",
    "Kein Terminal gefunden (setze 'terminal' in ~/.config/secbox/config.json)":
        "No terminal found (set 'terminal' in ~/.config/secbox/config.json)",
    "{path} gehört nicht dir oder ist für andere offen": "{path} is not owned by you or is open to others",
    # Boxen
    "Name: nur Kleinbuchstaben, Ziffern und '-', max. 31 Zeichen":
        "Name: only lowercase letters, digits and '-', at most 31 characters",
    "Box {name} gibt es nicht": "Box {name} does not exist",
    "Box {name} gibt es schon": "Box {name} already exists",
    "Container {name} gehört nicht zu secbox": "Container {name} does not belong to secbox",
    "Kein unterstützter Paketmanager im Image gefunden (unterstützt: {list})":
        "No supported package manager found in the image (supported: {list})",
    "Ungültiger Image-Name": "Invalid image name",
    "Image {image} wird geladen …": "Pulling image {image} …",
    "Image {image} konnte nicht geladen werden": "Image {image} could not be pulled",
    "Download fehlgeschlagen, nutze vorhandenes lokales Image": "Download failed, using the existing local image",
    "Paketmanager wird erkannt …": "Detecting package manager …",
    "Paketmanager: {name}": "Package manager: {name}",
    "Box wird angelegt …": "Creating box …",
    "Box wird eingerichtet (sudo, Nutzer) …": "Setting up box (sudo, user) …",
    "Einrichtung fehlgeschlagen (siehe Log)": "Setup failed (see log)",
    "Box gelöscht, aber ihr Ordner {path} nicht ganz: {error}": "Box deleted, but not all of its folder {path}: {error}",
    "secbox-core nicht gefunden (SECBOX_CORE setzen oder install.sh ausführen)":
        "secbox-core not found (set SECBOX_CORE or run install.sh)",
    "Kein Befehl angegeben": "No command given",
    "Befehl fehlgeschlagen (Exit-Code {code})": "Command failed (exit code {code})",
    "Installiere {packages} …": "Installing {packages} …",
    "Box wird aktualisiert …": "Updating box …",
    "Ungültige App-ID": "Invalid app ID",
    "App {app} nicht gefunden": "App {app} not found",
    "App {app} nicht lesbar": "App {app} is not readable",
    "App {app} hat keinen Startbefehl": "App {app} has no start command",
    "App {app}: Desktop-Eintrag enthält ungültige Zeichen": "App {app}: desktop entry contains invalid characters",
    "Exec-Zeile nicht lesbar: {line}": "Exec line not readable: {line}",
    # Pakete, Befehle
    "Unbekannter Paketmanager {name}": "Unknown package manager {name}",
    "Keine Pakete angegeben": "No packages given",
    "Ungültiger Paketname: {name}": "Invalid package name: {name}",
    "Paketmanager {name} wird nicht unterstützt": "Package manager {name} is not supported",
    "Ungültiger Befehlsname: {name}": "Invalid command name: {name}",
    "{path} gibt es schon und gehört nicht zu secbox": "{path} already exists and does not belong to secbox",
    "{cmd} ist schon aus der Box {box} exportiert": "{cmd} is already exported from box {box}",
    "{cmd} gibt es schon auf deinem System ({path})": "{cmd} already exists on your system ({path})",
    "{cmd} gibt es in der Box {box} nicht (erst installieren)": "{cmd} does not exist in box {box} (install it first)",
    # Theme
    "matugen-Vorlage nicht gefunden (install.sh ausführen)": "matugen template not found (run install.sh)",
    "Ungültige Farbe {color} (Format #rrggbb)": "Invalid color {color} (format #rrggbb)",
    "matugen lieferte keine Farben": "matugen returned no colors",
    "matugen lieferte keine Farbe für {key}": "matugen returned no color for {key}",
    "matugen ist nicht installiert": "matugen is not installed",
    "matugen hat nicht rechtzeitig geantwortet": "matugen did not answer in time",
    "matugen konnte nicht gestartet werden: {error}": "matugen could not be started: {error}",
    "matugen lieferte kein gültiges JSON": "matugen returned invalid JSON",
    "Kein Bild gefunden: {path}": "No image found: {path}",
    "matugen-Config nicht lesbar: {error}": "matugen config not readable: {error}",
    "matugen-Config ist kein gültiges TOML ({error}), secbox ändert sie nicht":
        "matugen config is not valid TOML ({error}), secbox leaves it alone",
    "Die matugen-Config hat schon einen eigenen [templates.secbox]-Eintrag":
        "The matugen config already has its own [templates.secbox] entry",
    "Unbekanntes Format für 'templates' in der matugen-Config": "Unknown format for 'templates' in the matugen config",
    "Interner Fehler beim Eintragen der Vorlage": "Internal error while adding the template",
    "matugen-Config konnte nicht geschrieben werden: {error}": "matugen config could not be written: {error}",
    "Exit-Code {code}": "exit code {code}",
    "matugen: {error}": "matugen: {error}",
    # Updater
    "nicht aus einem Git-Klon installiert": "not installed from a git clone",
    "ungültiger Repo-Pfad in SOURCE": "invalid repo path in SOURCE",
    "Repo nicht mehr gefunden unter {path}": "Repo no longer found at {path}",
    "{path} gehört einem anderen Nutzer": "{path} belongs to another user",
    "ungültiger Zweig {branch} (losgelöster HEAD?)": "invalid branch {branch} (detached HEAD?)",
    "Gegenstelle nicht erreichbar": "remote not reachable",
    "Noch kein Release veröffentlicht": "No release published yet",
    "Unbekannter Kanal {name} (stable oder main)": "Unknown channel {name} (stable or main)",
    "Es läuft schon ein Update": "An update is already running",
    "Update nicht möglich: {reason}. Bitte secbox neu klonen und ./install.sh ausführen.":
        "Update not possible: {reason}. Please clone secbox again and run ./install.sh.",
    "Update nicht möglich: ungültiger Zweig {branch} in {path}": "Update not possible: invalid branch {branch} in {path}",
    "Im Repo {repo} ist {head} ausgecheckt statt des Zweigs {branch}":
        "The repo {repo} has {head} checked out instead of the branch {branch}",
    "Im Repo {repo} gibt es ungespeicherte Änderungen. Bitte erst committen oder verwerfen.":
        "The repo {repo} has uncommitted changes. Please commit or discard them first.",
    "Neuestes Release wird gesucht …": "Looking for the newest release …",
    "GitHub bzw. die Gegenstelle ist nicht erreichbar": "GitHub (the remote) is not reachable",
    "Es gibt noch kein Release (Tag vX.Y.Z)": "There is no release yet (tag vX.Y.Z)",
    "Release {version} wird geladen …": "Downloading release {version} …",
    "Das Release konnte nicht geladen werden (siehe oben)": "The release could not be downloaded (see above)",
    "Release {version} zeigt auf keinen Commit": "Release {version} does not point to a commit",
    "Dein Repo ist schon weiter als Release {version} (Entwicklungsstand oder eigene Commits). Wähle unter "
    "⚙ → Über secbox „Jeder neue Stand“ oder führe im Repo ./install.sh aus. Deine Dateien sind unverändert.":
        "Your repo is already ahead of release {version} (development state or your own commits). Choose "
        "“Every new commit” under ⚙ → About secbox or run ./install.sh in the repo. Your files are unchanged.",
    "Dein Repo und Release {version} sind auseinandergelaufen (eigene Commits?). Deine Dateien sind unverändert.":
        "Your repo and release {version} have diverged (your own commits?). Your files are unchanged.",
    "Vorspulen auf {version} ist fehlgeschlagen (siehe oben). Deine Dateien sind unverändert.":
        "Fast-forward to {version} failed (see above). Your files are unchanged.",
    "Neuer Stand wird geladen …": "Downloading the new state …",
    "git pull ist fehlgeschlagen (siehe oben). Deine Dateien sind unverändert.":
        "git pull failed (see above). Your files are unchanged.",
    "Wird installiert …": "Installing …",
    "install.sh ist fehlgeschlagen (siehe oben)": "install.sh failed (see above)",
    "{path} fehlt: bitte ./install.sh im Repo ausführen": "{path} is missing: please run ./install.sh in the repo",
}

_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_GERMAN_QUOTES = re.compile("„([^“„]*)“")


def _compile(template: str) -> re.Pattern:
    out, pos = [], 0
    for m in _PLACEHOLDER.finditer(template):
        out.append(re.escape(template[pos:m.start()]))
        out.append(f"(?P<{m.group(1)}>.+?)")
        pos = m.end()
    out.append(re.escape(template[pos:]))
    return re.compile("".join(out), re.S)


@functools.cache
def _patterns() -> list[tuple[re.Pattern, str]]:
    return [(_compile(de), en) for de, en in EN.items() if "{" in de]


def _system_language() -> str:
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        if value:
            return "de" if value.lower().startswith("de") else "en"
    return "en"


def language() -> str:
    env = os.environ.get("SECBOX_LANG", "")
    if env in LANGUAGES:
        return env
    try:
        setting = json.loads((paths.config_dir() / "settings.json").read_text(encoding="utf-8")).get("language")
    except (OSError, ValueError, AttributeError):
        setting = None
    return setting if setting in LANGUAGES else _system_language()


def translate(text: str, lang: str | None = None, _depth: int = 0) -> str:
    """Deutsche Meldung in die gewählte Sprache; Unbekanntes bleibt wie es ist."""
    if not isinstance(text, str) or not text or (lang or language()) != "en":
        return text
    if text in EN:
        return EN[text]
    if _depth > 3:
        return text
    for pattern, en in _patterns():
        m = pattern.fullmatch(text)
        if m:
            parts = {k: translate(v, "en", _depth + 1) for k, v in m.groupdict().items()}
            out = _PLACEHOLDER.sub(lambda p: parts.get(p.group(1), p.group(0)), en)
            # Deutsche Anführungszeichen aus eingesetzten Namen („main“) auf englische umstellen
            return _GERMAN_QUOTES.sub("“\\1”", out)
    return text
