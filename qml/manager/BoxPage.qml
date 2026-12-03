// Detailseite einer Box: Aktionen oben, darunter Reiter für Apps, Befehle und Pakete
import QtQuick
import Quickshell
import "../core"

Item {
    id: page
    property string boxName: ""
    readonly property var box: Backend.boxByName(boxName)
    readonly property string busyWith: box ? (Backend.busy[box.name] || "") : ""
    property int tab: 0
    property var apps: []
    property bool appsLoading: false
    property string appsFor: ""
    property bool confirmDelete: false
    property bool purgeHome: false
    property bool autoLink: true          // nach dem Installieren Befehle und Apps gleich einrichten
    property var appBusy: ({})

    onBoxNameChanged: { tab = 0; apps = []; appsFor = ""; confirmDelete = false; loadApps(); }
    onVisibleChanged: if (visible) loadApps()
    Connections {   // Nach Installationen kann es neue Apps geben
        target: Backend
        function onJobFinished(ok) { if (ok && page.visible) { page.appsFor = ""; page.loadApps(); } }
    }

    function loadApps() {
        if (!visible || boxName === "" || appsFor === boxName) return;
        var name = boxName;
        appsLoading = true;
        Backend.call(["apps", name], function (r) {
            if (name !== page.boxName) return;
            page.appsLoading = false;
            page.appsFor = name;
            if (r.ok) page.apps = r.data; else Backend.notify(r.error, true);
        });
    }

    function setAppBusy(id, on) { var b = Object.assign({}, appBusy); if (on) b[id] = true; else delete b[id]; appBusy = b; }
    function toggleExport(app, on) {
        setAppBusy(app.id, true);
        Backend.act([on ? "export" : "unexport", boxName, app.id],
                    on ? I18n.tr("%1 ist jetzt im App-Launcher").arg(app.name) : I18n.tr("%1 aus dem Launcher entfernt").arg(app.name),
                    function (r) { page.setAppBusy(app.id, false); if (r.ok) { page.appsFor = ""; page.loadApps(); } });
    }
    function exportCommand() {
        var cmd = cmdField.text.trim();
        if (cmd === "") return;
        // --auto-name: gibt es den Befehl schon auf dem System, heißt er <box>-<befehl>
        Backend.call(["export-bin", boxName, cmd, "--auto-name"], function (r) {
            if (!r.ok) { Backend.notify(r.error, true); return; }
            cmdField.text = "";
            Backend.notify(r.data.renamed
                ? I18n.tr("„%1“ heißt im Terminal „%2“ (gibt es schon auf deinem System)").arg(r.data.run).arg(r.data.cmd)
                : I18n.tr("„%1“ kannst du jetzt im Terminal benutzen").arg(r.data.cmd), false);
            Backend.refresh();
        });
    }
    function installPackages() {
        var pkgs = pkgField.text.trim().split(/\s+/).filter(p => p !== "");
        if (pkgs.length === 0) return;
        Backend.runJob(I18n.tr("Installation in „%1“").arg(boxName),
                       ["setup", boxName].concat(pkgs).concat(page.autoLink ? [] : ["--no-link"]),
                       function (r) { if (r.ok) { pkgField.text = ""; page.appsFor = ""; page.loadApps(); } });
    }

    readonly property var boxCommands: Backend.commands.filter(c => c.box === boxName)

    // ---------------- Kopf
    Column {
        id: header
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 32; topMargin: 28 }
        spacing: 10
        visible: !!page.box

        Row {
            spacing: 12
            Text { text: page.box ? page.box.name : ""; color: Theme.text; font.family: Theme.sans; font.pixelSize: 26; font.weight: Font.Bold }
            Chip {
                anchors.verticalCenter: parent.verticalCenter
                text: page.busyWith === "start" ? I18n.tr("startet …") : page.busyWith === "stop" ? I18n.tr("stoppt …")
                    : page.box && page.box.running ? I18n.tr("läuft") : I18n.tr("gestoppt")
                tint: page.box && page.box.running ? Theme.success : Theme.textDim
            }
        }
        Row {
            spacing: 8
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: page.box ? page.box.image : ""; color: Theme.textDim
                font.pixelSize: Theme.fontSize; font.family: Theme.mono
            }
            Chip { text: page.box ? page.box.pkgmgr : ""; visible: !!page.box && page.box.pkgmgr !== "" }
            Chip { text: I18n.tr("Pentest-Netz"); visible: !!page.box && page.box.pentest; tint: Theme.error }
            Chip { text: page.box && page.box.running ? Backend.formatBytes(page.box.memory) + " RAM" : ""; visible: !!page.box && page.box.running && page.box.memory !== null }
        }
        // Gemeinsamer Ordner: Klick öffnet ihn im Dateimanager
        Row {
            spacing: 8
            visible: !!page.box && !!page.box.shared
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: I18n.tr("Gemeinsamer Ordner:"); color: Theme.textDim
                font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Chip {
                readonly property string home: Quickshell.env("HOME") || ""
                readonly property string path: page.box && page.box.shared ? page.box.shared : ""
                text: home && path.indexOf(home + "/") === 0 ? "~" + path.substring(home.length) : path
                clickable: true; tint: Theme.primary
                // Pfad kodieren: # ? % im Ordnernamen würden die URL sonst verfälschen
                onClicked: Qt.openUrlExternally("file://" + encodeURI(path).replace(/#/g, "%23").replace(/\?/g, "%3F"))
            }
        }
        // Box aus einer Version vor dem gemeinsamen Ordner: mit einem Klick nachrüsten
        Rectangle {
            width: parent.width; height: upgradeRow.implicitHeight + 20
            radius: Theme.radiusSmall; color: Theme.surface
            visible: !!page.box && !page.box.shared
            Row {
                id: upgradeRow
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 }
                spacing: 12
                Text {
                    width: parent.width - upgradeBtn.width - 12; wrapMode: Text.WordWrap
                    anchors.verticalCenter: parent.verticalCenter
                    text: I18n.tr("Diese Box hat noch keinen gemeinsamen Ordner für Dateien. Neu aufbauen richtet ihn ein, installierte Programme bleiben erhalten.")
                    color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
                Btn {
                    id: upgradeBtn; anchors.verticalCenter: parent.verticalCenter
                    text: I18n.tr("Neu aufbauen")
                    onClicked: Backend.runJob(I18n.tr("„%1“ wird neu aufgebaut").arg(page.boxName), ["recreate", page.boxName])
                }
            }
        }
        Row {
            spacing: 8; topPadding: 6
            Btn {
                kind: "filled"; text: I18n.tr("Terminal in der Box")
                onClicked: Backend.openTerminal(page.boxName)
            }
            Btn {
                text: page.box && page.box.running ? I18n.tr("Stoppen") : I18n.tr("Starten")
                busy: page.busyWith !== ""
                onClicked: Backend.boxAction(page.boxName, page.box.running ? "stop" : "start", "")
            }
            Btn {
                text: I18n.tr("Aktualisieren")
                onClicked: Backend.runJob(I18n.tr("„%1“ wird aktualisiert").arg(page.boxName), ["update", page.boxName])
            }
            Btn { kind: "text"; danger: true; text: I18n.tr("Löschen"); onClicked: { page.purgeHome = false; page.confirmDelete = true; } }
        }
    }

    // ---------------- Reiter
    Row {
        id: tabs
        anchors { left: parent.left; top: header.bottom; leftMargin: 32; topMargin: 22 }
        spacing: 4
        Repeater {
            model: [I18n.tr("Apps"), I18n.tr("Befehle"), I18n.tr("Pakete")]
            Rectangle {
                required property string modelData
                required property int index
                width: tl.implicitWidth + 28; height: 34; radius: 17
                color: page.tab === index ? Theme.primaryContainer : ta.containsMouse ? Theme.surfaceHigh : "transparent"
                Behavior on color { ColorAnimation { duration: 140 } }
                Text {
                    id: tl
                    anchors.centerIn: parent; text: modelData
                    color: page.tab === index ? Theme.onPrimaryContainer : Theme.textDim
                    font.family: Theme.sans; font.pixelSize: Theme.fontSize; font.weight: Font.DemiBold
                }
                MouseArea { id: ta; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.tab = index }
            }
        }
    }

    Item {
        id: body
        anchors { left: parent.left; right: parent.right; top: tabs.bottom; bottom: parent.bottom; margins: 32; topMargin: 14 }

        // ---- Apps
        Item {
            anchors.fill: parent
            visible: page.tab === 0
            Text {
                anchors.centerIn: parent
                visible: !page.appsLoading && page.apps.length === 0
                width: 420; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                text: I18n.tr("Noch keine grafischen Apps in dieser Box.\nInstalliere welche im Reiter „Pakete“, z. B. wireshark.")
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Text {
                anchors.centerIn: parent; visible: page.appsLoading && page.apps.length === 0
                text: I18n.tr("Apps werden gelesen …"); color: Theme.textDim
            }
            ListView {
                id: appList
                anchors.fill: parent
                clip: true; spacing: 6
                model: page.apps
                delegate: Rectangle {
                    id: appRow
                    required property var modelData
                    width: appList.width; height: 60
                    radius: Theme.radius
                    color: ra.containsMouse ? Theme.surfaceHigh : Theme.surface
                    Behavior on color { ColorAnimation { duration: 120 } }
                    MouseArea { id: ra; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }

                    readonly property var exportedInfo: Backend.exportedApps.find(e => e.box === page.boxName && e.app === modelData.id)
                    AppIcon {
                        id: icon
                        anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
                        source: appRow.exportedInfo ? appRow.exportedInfo.icon : ""
                        label: appRow.modelData.name
                    }
                    Column {
                        anchors { left: icon.right; leftMargin: 12; right: actions.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        spacing: 2
                        Text {
                            width: parent.width; elide: Text.ElideRight
                            text: appRow.modelData.name + (appRow.modelData.terminal ? "  ·  Terminal" : "")
                            color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                        }
                        Text {
                            width: parent.width; elide: Text.ElideRight
                            text: appRow.modelData.comment
                            color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                        }
                    }
                    Row {
                        id: actions
                        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                        spacing: 14
                        Btn {
                            anchors.verticalCenter: parent.verticalCenter
                            kind: "text"; text: I18n.tr("Starten")
                            onClicked: Backend.launch(page.boxName, appRow.modelData.command, appRow.modelData.terminal)
                        }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: I18n.tr("Im Launcher"); color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1 }
                        Toggle {
                            anchors.verticalCenter: parent.verticalCenter
                            checked: appRow.modelData.exported
                            busy: !!page.appBusy[appRow.modelData.id]
                            onToggled: v => page.toggleExport(appRow.modelData, v)
                        }
                    }
                }
            }
        }

        // ---- Befehle
        Column {
            anchors.fill: parent
            visible: page.tab === 1
            spacing: 14
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: I18n.tr("Mach Programme der Box zu normalen Terminal-Befehlen. Danach tippst du z. B. einfach „nmap -sV 10.0.0.1“ oder „wireshark“ in dein Terminal und es läuft automatisch in dieser Box.")
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Row {
                width: parent.width; spacing: 10
                Field { id: cmdField; width: parent.width - addCmd.width - 10; mono: true; placeholder: I18n.tr("Befehl, z. B. nmap"); onAccepted: page.exportCommand() }
                Btn { id: addCmd; kind: "filled"; text: I18n.tr("Hinzufügen"); anchors.verticalCenter: parent.verticalCenter; onClicked: page.exportCommand() }
            }
            Text {
                visible: page.boxCommands.length === 0
                text: I18n.tr("Noch keine Befehle exportiert.")
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
            }
            Repeater {
                model: page.boxCommands
                Rectangle {
                    required property var modelData
                    width: parent.width; height: 46; radius: Theme.radiusSmall
                    color: Theme.surface
                    Text {
                        anchors { left: parent.left; leftMargin: 16; verticalCenter: parent.verticalCenter }
                        // Umbenannt (z. B. kali-wireshark): dahinter der Befehl in der Box
                        text: modelData.cmd + (modelData.run && modelData.run !== modelData.cmd ? "  → " + modelData.run : "")
                        color: Theme.text
                        font.family: Theme.mono; font.pixelSize: Theme.fontSize + 1
                    }
                    Btn {
                        anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        kind: "text"; danger: true; text: I18n.tr("Entfernen")
                        onClicked: Backend.act(["unexport-bin", page.boxName, modelData.cmd], I18n.tr("„%1“ entfernt").arg(modelData.cmd))
                    }
                }
            }
        }

        // ---- Pakete
        Column {
            anchors.fill: parent
            visible: page.tab === 2
            spacing: 14
            Text {
                width: parent.width; wrapMode: Text.WordWrap
                text: I18n.tr("Pakete mit %1 installieren. Mehrere Namen mit Leerzeichen trennen.").arg(page.box ? page.box.pkgmgr : "")
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Row {
                width: parent.width; spacing: 10
                Field { id: pkgField; width: parent.width - inst.width - 10; mono: true; placeholder: I18n.tr("z. B. nmap wireshark"); onAccepted: page.installPackages() }
                Btn { id: inst; kind: "filled"; text: I18n.tr("Installieren"); anchors.verticalCenter: parent.verticalCenter; onClicked: page.installPackages() }
            }
            Row {
                width: parent.width; spacing: 12
                Toggle { id: linkToggle; anchors.verticalCenter: parent.verticalCenter; checked: page.autoLink; onToggled: v => page.autoLink = v }
                Text {
                    width: parent.width - linkToggle.width - 12; wrapMode: Text.WordWrap
                    anchors.verticalCenter: parent.verticalCenter
                    text: I18n.tr("Danach gleich einrichten: Befehle im Terminal und grafische Apps im Launcher")
                    color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                }
            }
            Flow {
                width: parent.width; spacing: 8
                visible: !!page.box && page.box.pkgmgr === "apt" && page.box.image.indexOf("kali") >= 0
                Text { text: I18n.tr("Kali-Pakete:"); color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; height: 26; verticalAlignment: Text.AlignVCenter }
                Repeater {
                    model: [
                        // @sammlung: secbox-core setup löst sie in Pakete und passende Befehle auf
                        { label: "Top 10 Tools", pkg: "@top10" },
                        { label: I18n.tr("Standard (groß)"), pkg: "@default" },
                        { label: "Web", pkg: "@web" },
                        { label: I18n.tr("WLAN"), pkg: "@wireless" },
                        { label: I18n.tr("Passwörter"), pkg: "@passwords" }
                    ]
                    Chip {
                        required property var modelData
                        text: modelData.label; clickable: true; tint: Theme.primary
                        onClicked: pkgField.text = (pkgField.text.trim() + " " + modelData.pkg).trim()
                    }
                }
            }
        }
    }

    // ---------------- Löschen bestätigen
    Item {
        anchors.fill: parent
        visible: page.confirmDelete
        Rectangle { anchors.fill: parent; color: Theme.alpha("#000000", 0.45) }
        MouseArea { anchors.fill: parent; onClicked: page.confirmDelete = false }
        Rectangle {
            anchors.centerIn: parent
            width: 440; height: dc.height + 44; radius: 20
            color: Theme.surface
            MouseArea { anchors.fill: parent }
            Column {
                id: dc
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
                spacing: 14
                Text { text: I18n.tr("„%1“ löschen?").arg(page.boxName); color: Theme.text; font.family: Theme.sans; font.pixelSize: 18; font.weight: Font.Bold }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: I18n.tr("Die Box, alle darin installierten Pakete und ihre Launcher-Einträge und Befehle werden entfernt.")
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                }
                Row {
                    spacing: 12
                    Toggle { checked: page.purgeHome; onToggled: v => page.purgeHome = v }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: I18n.tr("Auch den Home-Ordner der Box löschen")
                        color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                    }
                }
                Row {
                    anchors.right: parent.right; spacing: 8
                    Btn { kind: "text"; text: I18n.tr("Abbrechen"); onClicked: page.confirmDelete = false }
                    Btn {
                        kind: "filled"; danger: true; text: I18n.tr("Löschen")
                        onClicked: {
                            var name = page.boxName;
                            page.confirmDelete = false;
                            Backend.setBusy(name, "rm");
                            Backend.act(["rm", name].concat(page.purgeHome ? ["--purge"] : []), I18n.tr("„%1“ gelöscht").arg(name),
                                        function () { Backend.setBusy(name, ""); });
                        }
                    }
                }
            }
        }
    }
}
