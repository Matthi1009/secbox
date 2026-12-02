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
        { name: I18n.tr("Blau"), color: "#3d5bd9" }, { name: "Indigo", color: "#5b4fc7" },
        { name: I18n.tr("Lila"), color: "#8e44ad" }, { name: "Pink", color: "#c2417a" },
        { name: I18n.tr("Rot"), color: "#c0392b" }, { name: "Orange", color: "#d35400" },
        { name: I18n.tr("Grün"), color: "#2e8b57" }, { name: I18n.tr("Türkis"), color: "#11868f" }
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
        if (!/^#[0-9a-fA-F]{6}$/.test(c)) { Backend.notify(I18n.tr("Farbe im Format #rrggbb angeben"), true); return; }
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
            Backend.notify(I18n.tr("Farben aus dem Bild übernommen"), false);
        });
    }
    function setupMatugen() {
        working = true;
        Backend.call(["theme-setup-matugen"], function (r) {
            page.working = false;
            if (!r.ok) { Backend.notify(r.error, true); return; }
            Theme.setTheme({ source: "matugen" });
            Backend.notify(r.data.generated ? I18n.tr("matugen verbunden, Farben übernommen")
                                            : I18n.tr("matugen verbunden, Farben kommen beim nächsten Wallpaper-Wechsel"), false);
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
                Text { text: I18n.tr("Einstellungen"); color: Theme.text; font.family: Theme.sans; font.pixelSize: 24; font.weight: Font.Bold; width: parent.width - back.width }
                Btn { id: back; kind: "text"; text: I18n.tr("Fertig"); onClicked: page.close() }
            }

            // ---------------- Farben
            Column {
                width: parent.width; spacing: 12
                Text { text: I18n.tr("Farben"); color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Segmented {
                    value: Theme.source
                    options: [
                        { value: "matugen", label: I18n.tr("Vom Wallpaper (matugen)"), enabled: !page.statusLoaded || !!page.status.matugen || page.hasSources },
                        { value: "color", label: I18n.tr("Feste Farbe") }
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
                            text: I18n.tr("matugen ist nicht installiert. Ohne matugen kannst du eine feste Farbe wählen.")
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
                                    text: Theme.activeSource ? I18n.tr("Verbunden: Farben folgen automatisch deinem Wallpaper")
                                                             : I18n.tr("Noch keine matugen-Farben gefunden")
                                    color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                                }
                            }
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                visible: !!Theme.activeSource
                                text: I18n.tr("Quelle: %1 · wird live beobachtet, die jeweils neueste matugen-Ausgabe gewinnt").arg(Theme.activeSource ? Theme.activeSource.label : "")
                                      + ((Theme.sources || []).length > 1 ? I18n.tr(" (gefunden: %1)").arg(Theme.sources.map(s => s.label).join(", ")) : "")
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                            }
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                visible: !Theme.activeSource && !page.status.template_registered
                                text: I18n.tr("secbox liest die Farben, die matugen bei einem Wallpaper-Wechsel schreibt (z. B. für GTK, WidgetDeck oder serpantinum). Gibt es noch keine, kann secbox eine eigene Vorlage in %1 eintragen (mit Backup), oder du erzeugst die Farben unten aus einem Bild.")
                                      .arg(page.status.matugen_config || I18n.tr("die matugen-Config"))
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                            }
                            Btn {
                                visible: !Theme.activeSource && !page.status.template_registered && !!page.status.matugen
                                kind: "filled"; text: I18n.tr("In matugen eintragen"); busy: page.working
                                onClicked: page.setupMatugen()
                            }
                            Text {
                                text: I18n.tr("Jetzt aus einem Bild erzeugen")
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
                                    placeholder: I18n.tr("Pfad zum Wallpaper, z. B. ~/Bilder/wall.jpg")
                                    onAccepted: { page.imagePath = text; page.generateFromImage(); }
                                }
                                Btn {
                                    id: genBtn; anchors.verticalCenter: parent.verticalCenter
                                    text: I18n.tr("Erzeugen"); busy: page.working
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
                            Btn { anchors.verticalCenter: parent.verticalCenter; text: I18n.tr("Übernehmen"); busy: page.working; onClicked: page.useColor(hexField.text) }
                        }
                    }
                }
            }

            // ---------------- Modus
            Column {
                width: parent.width; spacing: 12
                Text { text: I18n.tr("Hell oder dunkel"); color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Segmented {
                    value: Theme.modeSetting
                    options: [ { value: "auto", label: I18n.tr("Automatisch"), enabled: !Theme.modeLocked },
                               { value: "dark", label: I18n.tr("Dunkel"), enabled: !Theme.modeLocked },
                               { value: "light", label: I18n.tr("Hell"), enabled: !Theme.modeLocked } ]
                    onPicked: v => Theme.setTheme({ mode: v })
                }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: Theme.modeLocked ? I18n.tr("Die Quelle (GTK-Farben von matugen) gibt nur einen Modus vor: %1").arg(Theme.dark ? I18n.tr("dunkel.") : I18n.tr("hell."))
                        : Theme.source === "matugen" ? I18n.tr("Automatisch: so wie matugen dein Wallpaper-Schema erzeugt.")
                        : I18n.tr("Automatisch: folgt der hell/dunkel-Einstellung deines Systems.")
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            // ---------------- Vorschau
            Column {
                width: parent.width; spacing: 10
                Text { text: I18n.tr("Vorschau"); color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; font.weight: Font.DemiBold }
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

            // ---------------- Sprache
            Column {
                width: parent.width; spacing: 12
                Text { text: I18n.tr("Sprache"); color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Segmented {
                    value: I18n.setting
                    options: [ { value: "auto", label: I18n.tr("Automatisch") },
                               { value: "de", label: "Deutsch" },
                               { value: "en", label: "English" } ]
                    onPicked: v => I18n.setLanguage(v)
                }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: I18n.tr("Automatisch: folgt der Sprache deines Systems.")
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            // ---------------- Über secbox und Updates
            Column {
                width: parent.width; spacing: 12
                Text { text: I18n.tr("Über secbox"); color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 3; font.weight: Font.Bold }
                Rectangle {
                    width: parent.width; height: about.implicitHeight + 32
                    radius: Theme.radius; color: Theme.surface
                    Column {
                        id: about
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        spacing: 10
                        Text {
                            text: I18n.tr("Version %1").arg(Backend.version || "?")
                                  + (Backend.updateInfo && Backend.updateInfo.rev ? "  (" + Backend.updateInfo.rev.substring(0, 7) + ")" : "")
                            color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                        }
                        Text {
                            width: parent.width; wrapMode: Text.WordWrap
                            text: {
                                var i = Backend.updateInfo;
                                if (Backend.updateChecking) return I18n.tr("Suche nach Updates …");
                                if (!i) return I18n.tr("Noch nicht nach Updates gesucht.");
                                if (i.state === "available") return I18n.tr("Neue Version verfügbar") + (i.latest_version ? ": " + i.latest_version : "") + ".";
                                if (i.state === "current") return i.reason ? i.reason + "." : I18n.tr("Du hast die neueste Version.");
                                if (i.state === "unknown") return I18n.tr("Konnte nicht nachsehen") + (i.reason ? " (" + i.reason + ")" : "") + ".";
                                if (i.state === "missing") return I18n.tr("Update nicht möglich: %1. Bitte secbox neu klonen und ./install.sh ausführen.").arg(i.reason || I18n.tr("Repo nicht gefunden"));
                                return I18n.tr("Updates per Knopf gehen nur, wenn secbox aus einem Git-Klon installiert wurde (git clone … und ./install.sh).");
                            }
                            textFormat: Text.PlainText
                            color: Backend.updateInfo && Backend.updateInfo.state === "available" ? Theme.primary : Theme.textDim
                            font.family: Theme.sans; font.pixelSize: Theme.fontSize
                        }
                        Repeater {   // Was ist neu: Einträge aus CHANGELOG.md, sonst Commit-Titel
                            model: Backend.updateInfo && Backend.updateInfo.state === "available"
                                   ? ((Backend.updateInfo.notes || []).length ? Backend.updateInfo.notes : (Backend.updateInfo.commits || [])).slice(0, 8) : []
                            Text {
                                required property string modelData
                                width: about.width; elide: Text.ElideRight
                                textFormat: Text.PlainText
                                text: "•  " + modelData
                                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                            }
                        }
                        // Update-Kanal: nur fertige Releases oder jeder neue Stand
                        Segmented {
                            value: Backend.updateInfo && Backend.updateInfo.channel ? Backend.updateInfo.channel : "stable"
                            options: [ { value: "stable", label: I18n.tr("Nur Releases") }, { value: "main", label: I18n.tr("Jeder neue Stand") } ]
                            onPicked: v => Backend.setUpdateChannel(v)
                        }
                        Text {
                            width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText
                            text: Backend.updateInfo && Backend.updateInfo.channel === "main"
                                  ? I18n.tr("Du bekommst jeden neuen Stand von GitHub, auch unfertige. Für Tester und Entwickler.")
                                  : I18n.tr("Empfohlen: Du bekommst nur fertige, getestete Versionen.")
                            color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                        }
                        Row {
                            spacing: 10
                            Btn {
                                text: I18n.tr("Nach Updates suchen"); busy: Backend.updateChecking
                                onClicked: Backend.checkUpdate(true, function (r) {
                                    if (!r.ok) Backend.notify(r.error, true);
                                    else if (r.data.state === "current") Backend.notify(I18n.tr("secbox ist aktuell"), false);
                                })
                            }
                            Btn {
                                visible: Backend.updateAvailable
                                kind: "filled"; text: I18n.tr("Aktualisieren")
                                onClicked: Backend.startUpdate()
                            }
                        }
                    }
                }
            }
        }
    }
}
