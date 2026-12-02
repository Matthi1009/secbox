// Sprache der Oberfläche. Texte stehen im Code auf Deutsch; I18n.tr("…") liefert bei Englisch die
// Übersetzung aus Strings.js (fehlt eine, bleibt der deutsche Text). Platzhalter: %1, %2 … mit .arg().
// Einstellung in settings.json "language": "auto" (Systemsprache), "de" oder "en".
pragma Singleton
import QtQuick
import Quickshell
import "Strings.js" as Strings

Singleton {
    id: root

    readonly property string setting: {
        var v = Theme.settings.language;
        return v === "de" || v === "en" ? v : "auto";
    }
    readonly property string systemLang: {
        var v = Quickshell.env("LC_ALL") || Quickshell.env("LC_MESSAGES") || Quickshell.env("LANG") || "";
        return v.toLowerCase().indexOf("de") === 0 ? "de" : "en";
    }
    readonly property string lang: setting === "auto" ? systemLang : setting

    // lang wird hier gelesen, damit jede Bindung mit tr() bei einem Sprachwechsel neu ausgewertet wird
    function tr(text) {
        if (root.lang !== "en") return text;
        var t = Strings.en[text];
        return t === undefined ? text : t;
    }
    function setLanguage(value) { Theme.setSetting("language", value); }
}
