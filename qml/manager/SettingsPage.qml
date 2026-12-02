// Einstellungen: Design (Farbquelle, matugen, feste Farbe, Hell/Dunkel)
import QtQuick
import "../core"

Item {
    id: page
    signal close()

    property var status: ({})
    property bool statusLoaded: false
    property bool working: false
    property string imagePath: ""

    readonly property var presets: [
        { name: "Blau", color: "#3d5bd9" }, { name: "Indigo", color: "#5b4fc7" },
        { name: "Lila", color: "#8e44ad" }, { name: "Pink", color: "#c2417a" },
        { name: "Rot", color: "#c0392b" }, { name: "Orange", color: "#d35400" },
        { name: "Grün", color: "#2e8b57" }, { name: "Türkis", color: "#11868f" }
    ]

    function loadStatus() {
        Backend.call(["theme-status"], function (r) {
            page.statusLoaded = true;
            if (!r.ok) { Backend.notify(r.error, true); return; }
            page.status = r.data;
            Theme.systemMode = r.data.system_mode;
            Theme.updateSources(r.data.sources);
            if (page.imagePath === "") page.imagePath = r.data.wallpaper || "";
        });
    }
    onVisibleChanged: if (visible) loadStatus()

    function useColor(c) {
        if (!/^#[0-9a-fA-F]{6}$/.test(c)) { Backend.notify("Farbe im Format #rrggbb angeben", true); return; }
        working = true;
        Backend.call(["theme-generate", "--color", c], function (r) {
            page.working = false;
            if (!r.ok) { Backend.notify(r.error, true); return; }
            Theme.setTheme({ source: "color", color: c.toLowerCase() });
            Theme.reloadPalettes();
        });
    }
    function useMatugen() { Theme.setTheme({ source: "matugen" }); }
    readonly property bool hasSources: (Theme.sources || []).length > 0
    function generateFromImage() {
        if (imagePath.trim() === "") return;
        working = true;
        Backend.call(["theme-generate", "--image", imagePath.trim()], function (r) {
            page.working = false;
            if (!r.ok) { Backend.notify(r.error, true); return; }
            Theme.setTheme({ source: "matugen" });
            page.loadStatus();   // eigene matugen.json ist jetzt die neueste Quelle
            Backend.notify("Farben aus dem Bild übernommen", false);
        });
    }
    function setupMatugen() {
        working = true;
        Backend.call(["theme-setup-matugen"], function (r) {
            page.working = false;
            if (!r.ok) { Backend.notify(r.error, true); return; }
            Theme.setTheme({ source: "matugen" });
            Backend.notify(r.data.generated ? "matugen verbunden, Farben übernommen"
                                            : "matugen verbunden, Farben kommen beim nächsten Wallpaper-Wechsel", false);
            page.loadStatus();
        });
    }

    // Segmentierte Auswahl (zwei bis drei Knöpfe nebeneinander)
    component Segmented: Row {
        id: seg
        property var options: []        // [{ value, label, enabled }]
        property string value: ""
        signal picked(string value)
        spacing: 0
        Repeater {
            model: seg.options
            Rectangle {
                required property var modelData
                required property int index
                readonly property bool on: seg.value === modelData.value
                readonly property bool usable: modelData.enabled !== false
                width: sl.implicitWidth + 32; height: 36
                radius: 0
                color: on ? Theme.primaryContainer : sa.containsMouse && usable ? Theme.surfaceHigh : Theme.surface
                border.width: 1; border.color: Theme.outline
                opacity: usable ? 1 : 0.45
                topLeftRadius: index === 0 ? 18 : 0; bottomLeftRadius: index === 0 ? 18 : 0
                topRightRadius: index === seg.options.length - 1 ? 18 : 0; bottomRightRadius: index === seg.options.length - 1 ? 18 : 0
                Behavior on color { ColorAnimation { duration: 140 } }
                Text {
                    id: sl; anchors.centerIn: parent
                    text: (parent.on ? "✓  " : "") + modelData.label
                    color: parent.on ? Theme.onPrimaryContainer : Theme.text
                    font.family: Theme.sans; font.pixelSize: Theme.fontSize; font.weight: Font.Medium
                }
                MouseArea {
                    id: sa; anchors.fill: parent; hoverEnabled: true
                    cursorShape: parent.usable ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: if (parent.usable && !parent.on) seg.picked(modelData.value)
                }
            }
        }
    }

    Flickable {
        anchors.fill: parent
        contentHeight: col.height + 64
        clip: true
        Column {
            id: col
            x: 40; y: 36
            width: Math.min(parent.width - 80, 640)
            spacing: 26

            Row {
                width: parent.width
                Text { text: "Einstellungen"; color: Theme.text; font.family: Theme.sans; font.pixelSize: 24; font.weight: Font.Bold; width: parent.width - back.width }
                Btn { id: back; kind: "text"; text: "Fertig"; onClicked: page.close() }
            }

            // ---------------- Farben
            Column {
                width: parent.width; spacing: 12
                Text { text: "Farben"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Segmented {
                    value: Theme.source
                    options: [
                        { value: "matugen", label: "Vom Wallpaper (matugen)", enabled: !page.statusLoaded || !!page.status.matugen || page.hasSources },
                        { value: "color", label: "Feste Farbe" }
                    ]
                    onPicked: v => v === "matugen" ? page.useMatugen() : page.useColor(Theme.accent)
                }

                // --- matugen
                Rectangle {
                    visible: Theme.source === "matugen" || (page.statusLoaded && !page.status.matugen)
                    width: parent.width; height: mcol.height + 32
                    radius: Theme.radius; color: Theme.surface
                    Column {
                        id: mcol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        spacing: 12
                        Text {
                            width: parent.width; wrapMode: Text.WordWrap
                            visible: page.statusLoaded && !page.status.matugen && !page.hasSources
                            text: "matugen ist nicht installiert. Ohne matugen kannst du eine feste Farbe wählen."
                            color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                        }
                        Column {
                            width: parent.width; spacing: 10
                            visible: page.statusLoaded && (!!page.status.matugen || page.hasSources)
                            Row {
                                spacing: 10
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 10; height: 10; radius: 5
                                    color: Theme.activeSource ? Theme.success : Theme.textDim
                                }
                                Text {
                                    text: Theme.activeSource ? "Verbunden: Farben folgen automatisch deinem Wallpaper"
                                                             : "Noch keine matugen-Farben gefunden"
                                    color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                                }
                            }
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                visible: !!Theme.activeSource
                                text: "Quelle: " + (Theme.activeSource ? Theme.activeSource.label : "") + " · wird live beobachtet, die jeweils neueste matugen-Ausgabe gewinnt"
                                      + ((Theme.sources || []).length > 1 ? " (gefunden: " + Theme.sources.map(s => s.label).join(", ") + ")" : "")
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                            }
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                visible: !Theme.activeSource && !page.status.template_registered
                                text: "secbox liest die Farben, die matugen bei einem Wallpaper-Wechsel schreibt (z. B. für GTK, WidgetDeck oder serpantinum). "
                                      + "Gibt es noch keine, kann secbox eine eigene Vorlage in " + (page.status.matugen_config || "die matugen-Config")
                                      + " eintragen (mit Backup), oder du erzeugst die Farben unten aus einem Bild."
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                            }
                            Btn {
                                visible: !Theme.activeSource && !page.status.template_registered && !!page.status.matugen
                                kind: "filled"; text: "In matugen eintragen"; busy: page.working
                                onClicked: page.setupMatugen()
                            }
                            Text {
                                text: "Jetzt aus einem Bild erzeugen"
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; font.weight: Font.DemiBold
                                topPadding: 4
                            }
                            Row {
                                width: parent.width; spacing: 10
                                Field {
                                    id: imgField
                                    width: parent.width - genBtn.width - 10
                                    mono: true
                                    text: page.imagePath
                                    placeholder: "Pfad zum Wallpaper, z. B. ~/Bilder/wall.jpg"
                                    onAccepted: { page.imagePath = text; page.generateFromImage(); }
                                }
                                Btn {
                                    id: genBtn; anchors.verticalCenter: parent.verticalCenter
                                    text: "Erzeugen"; busy: page.working
                                    onClicked: { page.imagePath = imgField.text; page.generateFromImage(); }
                                }
                            }
                        }
                    }
                }

                // --- feste Farbe
                Rectangle {
                    visible: Theme.source === "color"
                    width: parent.width; height: ccol.height + 32
                    radius: Theme.radius; color: Theme.surface
                    Column {
                        id: ccol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        spacing: 14
                        Flow {
                            width: parent.width; spacing: 12
                            Repeater {
                                model: page.presets
                                Column {
                                    required property var modelData
                                    spacing: 4
                                    Rectangle {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        width: 38; height: 38; radius: 19
                                        color: modelData.color
                                        border.width: Theme.accent === modelData.color ? 3 : 0
                                        border.color: Theme.text
                                        scale: pa.containsMouse ? 1.08 : 1
                                        Behavior on scale { NumberAnimation { duration: 120 } }
                                        MouseArea { id: pa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.useColor(modelData.color) }
                                    }
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        text: modelData.name; color: Theme.textDim
                                        font.family: Theme.sans; font.pixelSize: Theme.fontSize - 2
                                    }
                                }
                            }
                        }
                        Row {
                            spacing: 10
                            Field { id: hexField; width: 160; mono: true; placeholder: "#rrggbb"; text: Theme.accent; onAccepted: page.useColor(text) }
                            Btn { anchors.verticalCenter: parent.verticalCenter; text: "Übernehmen"; busy: page.working; onClicked: page.useColor(hexField.text) }
                        }
                    }
                }
            }

            // ---------------- Modus
            Column {
                width: parent.width; spacing: 12
                Text { text: "Hell oder dunkel"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Segmented {
                    value: Theme.modeSetting
                    options: [ { value: "auto", label: "Automatisch", enabled: !Theme.modeLocked },
                               { value: "dark", label: "Dunkel", enabled: !Theme.modeLocked },
                               { value: "light", label: "Hell", enabled: !Theme.modeLocked } ]
                    onPicked: v => Theme.setTheme({ mode: v })
                }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: Theme.modeLocked ? "Die Quelle (GTK-Farben von matugen) gibt nur einen Modus vor: " + (Theme.dark ? "dunkel." : "hell.")
                        : Theme.source === "matugen" ? "Automatisch: so wie matugen dein Wallpaper-Schema erzeugt."
                        : "Automatisch: folgt der hell/dunkel-Einstellung deines Systems."
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            // ---------------- Vorschau
            Column {
                width: parent.width; spacing: 10
                Text { text: "Vorschau"; color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; font.weight: Font.DemiBold }
                Row {
                    spacing: 8
                    Repeater {
                        model: [Theme.bg, Theme.surface, Theme.surfaceHighest, Theme.primaryContainer, Theme.primary, Theme.success, Theme.error, Theme.text]
                        Rectangle {
                            required property color modelData
                            width: 44; height: 30; radius: 8
                            color: modelData
                            border.width: 1; border.color: Theme.outline
                            Behavior on color { ColorAnimation { duration: 250 } }
                        }
                    }
                }
            }

            // ---------------- Über secbox und Updates
            Column {
                width: parent.width; spacing: 12
                Text { text: "Über secbox"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Rectangle {
                    width: parent.width; height: about.implicitHeight + 32
                    radius: Theme.radius; color: Theme.surface
                    Column {
                        id: about
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        spacing: 10
                        Text {
                            text: "Version " + (Backend.version || "?")
                                  + (Backend.updateInfo && Backend.updateInfo.rev ? "  (" + Backend.updateInfo.rev.substring(0, 7) + ")" : "")
                            color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                        }
                        Text {
                            width: parent.width; wrapMode: Text.WordWrap
                            text: {
                                var i = Backend.updateInfo;
                                if (Backend.updateChecking) return "Suche nach Updates …";
                                if (!i) return "Noch nicht nach Updates gesucht.";
                                if (i.state === "available") return "Neue Version verfügbar" + (i.latest_version ? ": " + i.latest_version : "") + ".";
                                if (i.state === "current") return "Du hast die neueste Version.";
                                if (i.state === "unknown") return "Konnte nicht nachsehen" + (i.reason ? " (" + i.reason + ")" : "") + ".";
                                if (i.state === "missing") return "Update nicht möglich: " + (i.reason || "Repo nicht gefunden") + ". Bitte secbox neu klonen und ./install.sh ausführen.";
                                return "Updates per Knopf gehen nur, wenn secbox aus einem Git-Klon installiert wurde (git clone … und ./install.sh).";
                            }
                            textFormat: Text.PlainText
                            color: Backend.updateInfo && Backend.updateInfo.state === "available" ? Theme.primary : Theme.textDim
                            font.family: Theme.sans; font.pixelSize: Theme.fontSize
                        }
                        Repeater {   // Was ist neu (Commit-Titel)
                            model: Backend.updateInfo && Backend.updateInfo.state === "available" ? (Backend.updateInfo.commits || []).slice(0, 6) : []
                            Text {
                                required property string modelData
                                width: about.width; elide: Text.ElideRight
                                textFormat: Text.PlainText
                                text: "•  " + modelData
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                            }
                        }
                        Row {
                            spacing: 10
                            Btn {
                                text: "Nach Updates suchen"; busy: Backend.updateChecking
                                onClicked: Backend.checkUpdate(true, function (r) {
                                    if (!r.ok) Backend.notify(r.error, true);
                                    else if (r.data.state === "current") Backend.notify("secbox ist aktuell", false);
                                })
                            }
                            Btn {
                                visible: Backend.updateAvailable
                                kind: "filled"; text: "Aktualisieren"
                                onClicked: Backend.startUpdate()
                            }
                        }
                    }
                }
            }
        }
    }
}
