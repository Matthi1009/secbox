// Farben der Oberfläche. Quelle laut settings.json: "matugen" oder "color" (feste Farbe, accent.json).
// matugen: liest Paletten, die matugen auf dem Desktop sowieso schreibt (serpantinum, WidgetDeck, GTK-CSS,
// eigene Vorlage), beobachtet sie live und nimmt die neueste. Fehlt alles, gilt eine eingebaute Palette.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property string dir: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/secbox"

    property var settings: ({})
    property var accentData: null
    property string systemMode: "dark"      // vom Backend (gsettings color-scheme)

    // Gefundene matugen-Ausgaben vom Backend: [{ path, label, format, mtime }]
    property var sources: []
    property var palettes: ({})             // Pfad -> { palette, stamp, label, format }
    readonly property var activeSource: {
        var best = null;
        for (var p in palettes) {
            var e = palettes[p];
            if (!e.palette) continue;
            var c = { stamp: e.stamp, gtk: e.format === "gtk", path: p, label: e.label, palette: e.palette };
            if (!best || newer(c, best)) best = c;
        }
        return best;
    }
    // Neueste gewinnt. Fast gleichzeitig geschrieben (< 2 s): vollständige Palette vor GTK-CSS
    function newer(a, b) {
        if (Math.abs(a.stamp - b.stamp) < 2 && a.gtk !== b.gtk) return !a.gtk;
        return a.stamp > b.stamp;
    }
    readonly property var matugenData: activeSource ? activeSource.palette : null

    readonly property var keys: ["background", "surface_container", "surface_container_high", "surface_container_highest",
        "on_surface", "on_surface_variant", "primary", "on_primary", "primary_container", "on_primary_container",
        "outline_variant", "error", "error_container", "on_error_container", "tertiary"]
    // GTK-CSS hat keine eigenen Container-Farben: die werden unten aus Primär-/Fehlerfarbe und Hintergrund gemischt
    readonly property var gtkMap: ({
        background: "window_bg_color", surface_container: "sidebar_bg_color", surface_container_high: "card_bg_color",
        surface_container_highest: "popover_bg_color", on_surface: "window_fg_color", on_surface_variant: "sidebar_fg_color",
        primary: "accent_color", on_primary: "accent_fg_color", error: "destructive_color"
    })
    function mix(a, b, t) {
        var x = Qt.color(a), y = Qt.color(b);
        function h(v) { var s = Math.round(v * 255).toString(16); return s.length < 2 ? "0" + s : s; }
        return "#" + h(x.r + (y.r - x.r) * t) + h(x.g + (y.g - x.g) * t) + h(x.b + (y.b - x.b) * t);
    }
    // Eine Modus-Palette ist brauchbar, wenn die Grundfarben gültig sind; sonst gelten die eingebauten
    function validMode(pal) { return !!pal && isHex(pal.background) && isHex(pal.primary) && isHex(pal.on_surface); }

    function isHex(v) { return typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v); }
    // Wandelt eine Datei in { mode, dark, light } um (oder null, wenn unbrauchbar)
    function normalize(text, format) {
        if (format === "gtk") {
            var c = {}, re = /@define-color\s+([a-z_]+)\s+(#[0-9a-fA-F]{6})\s*;/g, m;
            while ((m = re.exec(text)) !== null) c[m[1]] = m[2];
            var flat = {};
            for (var k in gtkMap) if (isHex(c[gtkMap[k]])) flat[k] = c[gtkMap[k]];
            if (!validMode(flat)) return null;
            flat.primary_container = mix(flat.background, flat.primary, 0.3);
            flat.on_primary_container = flat.on_surface;
            if (isHex(flat.error)) {
                flat.error_container = mix(flat.background, flat.error, 0.3);
                flat.on_error_container = flat.on_surface;
            }
            var bg = Qt.color(flat.background);
            var mode = (0.299 * bg.r + 0.587 * bg.g + 0.114 * bg.b) > 0.5 ? "light" : "dark";
            return { mode: mode, dark: flat, light: flat, forcedMode: true };
        }
        var o = parse(text);
        if (!o) return null;
        var out = { mode: (o.mode === "light" ? "light" : "dark"), dark: {}, light: {} };
        for (var i = 0; i < keys.length; i++) {
            var key = keys[i];
            if (o.colors) {   // matugen --json hex
                var e = o.colors[key] || {};
                out.dark[key] = (e.dark || {}).color;
                out.light[key] = (e.light || {}).color;
            } else if (o.dark) {
                out.dark[key] = o.dark[key];
                out.light[key] = (o.light || {})[key];
            }
        }
        // Kaputte Hälfte verwerfen statt Palette und Ersatzfarben zu mischen
        if (!validMode(out.dark)) out.dark = null;
        if (!validMode(out.light)) out.light = null;
        if (!out.dark && !out.light) return null;
        if (!out[out.mode]) out.mode = out.dark ? "dark" : "light";
        return out;
    }
    function ingest(src, text, changed) {
        var pal = normalize(text, src.format);
        // Halb geschriebene Datei (z. B. mitten im Wallpaper-Wechsel): letzte gute Palette behalten,
        // die fertige Datei meldet sich gleich noch einmal
        if (!pal && palettes[src.path] && palettes[src.path].palette) return;
        var p = Object.assign({}, palettes);
        p[src.path] = { palette: pal, label: src.label, format: src.format,
                        stamp: changed ? Date.now() / 1000 : src.mtime };
        palettes = p;
    }
    function forget(path) {
        if (!(path in palettes)) return;
        var p = Object.assign({}, palettes);
        delete p[path];
        palettes = p;
    }
    // Neue Quellenliste vom Backend; nur übernehmen, wenn sich Pfade geändert haben (sonst würden alle
    // FileViews neu angelegt). Verschwundene Quellen fliegen raus.
    function updateSources(list) {
        list = list || [];
        var key = list.map(s => s.format + ":" + s.path).join("|");
        if (key === sources.map(s => s.format + ":" + s.path).join("|")) return;
        var keep = {};
        for (var i = 0; i < list.length; i++) keep[list[i].path] = true;
        for (var path in palettes) if (!keep[path]) forget(path);
        sources = list;
    }

    readonly property var themeSettings: settings.theme || ({})
    readonly property string source: themeSettings.source || (matugenData ? "matugen" : "color")
    readonly property string accent: themeSettings.color || "#3d5bd9"
    readonly property string modeSetting: themeSettings.mode || "auto"
    readonly property var data: source === "matugen" ? matugenData : accentData
    // GTK-CSS kennt nur einen Modus: dann gilt der, egal was eingestellt ist
    readonly property bool modeLocked: !!(data && data.forcedMode)
    readonly property string mode: modeLocked ? data.mode
        : modeSetting !== "auto" ? modeSetting
        : (source === "matugen" && data && data.mode) ? data.mode : systemMode
    readonly property bool dark: mode !== "light"
    readonly property var custom: data ? (data[dark ? "dark" : "light"] || ({})) : ({})

    function pick(key, darkFallback, lightFallback) {
        var v = custom[key];
        if (typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v)) return v;
        return dark ? darkFallback : lightFallback;
    }

    // Grundfarben (Namen wie bei Material You / matugen); Standard: Blau
    readonly property color bg: pick("background", "#121318", "#faf8ff")
    readonly property color surface: pick("surface_container", "#1c1d24", "#eeedf4")
    readonly property color surfaceHigh: pick("surface_container_high", "#262832", "#e8e7ef")
    readonly property color surfaceHighest: pick("surface_container_highest", "#31333e", "#e2e2e9")
    readonly property color text: pick("on_surface", "#e4e3ec", "#1a1b21")
    readonly property color textDim: pick("on_surface_variant", "#a3a4b4", "#45464f")
    readonly property color primary: pick("primary", "#9ecaff", "#3d5bd9")
    readonly property color onPrimary: pick("on_primary", "#003258", "#ffffff")
    readonly property color primaryContainer: pick("primary_container", "#284777", "#dde1ff")
    readonly property color onPrimaryContainer: pick("on_primary_container", "#d6e3ff", "#001356")
    readonly property color outline: pick("outline_variant", "#3d3f4b", "#c5c6d0")
    readonly property color error: pick("error", "#ffb4ab", "#ba1a1a")
    readonly property color errorContainer: pick("error_container", "#93000a", "#ffdad6")
    readonly property color onErrorContainer: pick("on_error_container", "#ffdad6", "#410002")
    readonly property color success: pick("tertiary", "#8fd6a0", "#2f6a3f")

    readonly property int radius: 14
    readonly property int radiusSmall: 9
    readonly property int fontSize: 13
    // Erste installierte Schrift aus einer kurzen Liste, sonst Systemstandard
    readonly property var fonts: Qt.fontFamilies()
    function firstFont(names, fallback) {
        for (var i = 0; i < names.length; i++) if (fonts.indexOf(names[i]) >= 0) return names[i];
        return fallback;
    }
    readonly property string sans: firstFont(["Inter", "Adwaita Sans", "Google Sans", "Cantarell", "Noto Sans", "DejaVu Sans"], "sans-serif")
    readonly property string mono: firstFont(["JetBrains Mono", "Adwaita Mono", "Noto Sans Mono", "DejaVu Sans Mono"], "monospace")

    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a); }

    // Einstellungen ändern und speichern (z. B. setTheme({ mode: "light" }))
    // Selbst geschriebene Texte: kommen sie über den Watcher zurück, wird nichts überschrieben
    property var ownWrites: []
    function setTheme(changes) {
        setSetting("theme", Object.assign({}, themeSettings, changes));
    }
    // Oberster Eintrag in settings.json, z. B. setSetting("language", "en")
    function setSetting(key, value) {
        var s = JSON.parse(JSON.stringify(settings || {}));
        s[key] = value;
        settings = s;
        var t = JSON.stringify(s, null, 2) + "\n";
        ownWrites = ownWrites.concat([t]).slice(-10);
        settingsFile.setText(t);
    }
    function settingsLoaded(t) {
        var i = ownWrites.indexOf(t);
        if (i >= 0) { ownWrites = ownWrites.slice(i + 1); return; }   // eigenes Schreiben (auch ältere)
        var o = parse(t);
        if (o) root.settings = o;                                      // kaputte Datei: Einstellungen behalten
    }
    function reloadPalettes() { accentFile.reload(); }

    function parse(text) {
        try { var o = JSON.parse(text); return (o && typeof o === "object") ? o : null; } catch (e) { return null; }
    }

    FileView {
        id: settingsFile
        path: root.dir + "/settings.json"
        watchChanges: true; atomicWrites: true; printErrors: false
        onLoaded: root.settingsLoaded(text())
        onLoadFailed: root.settings = ({})
        onFileChanged: reload()
    }
    // Eine FileView pro gefundener matugen-Ausgabe; eine Änderung macht diese Quelle zur neuesten
    Variants {
        model: root.sources
        FileView {
            required property var modelData
            property bool seen: false
            path: modelData.path
            watchChanges: true; printErrors: false
            onLoaded: { root.ingest(modelData, text(), seen); seen = true; }
            onLoadFailed: root.forget(modelData.path)      // Datei gelöscht
            onFileChanged: reload()
        }
    }
    FileView {
        id: accentFile
        path: root.dir + "/accent.json"
        watchChanges: true; printErrors: false
        onLoaded: root.accentData = root.parse(text())
        onLoadFailed: root.accentData = null
        onFileChanged: reload()
    }
    // Eine Datei, die beim Start noch fehlte, wird später nicht beobachtet: ab und zu neu versuchen
    Timer {
        interval: 15000; repeat: true
        running: root.source === "color" && root.accentData === null
        onTriggered: root.reloadPalettes()
    }
}
