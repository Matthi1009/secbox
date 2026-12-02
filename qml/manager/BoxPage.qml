// Detailseite einer Box: Aktionen oben, darunter Reiter für Apps, Befehle und Pakete
import QtQuick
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
                    on ? app.name + " ist jetzt im App-Launcher" : app.name + " aus dem Launcher entfernt",
                    function (r) { page.setAppBusy(app.id, false); if (r.ok) { page.appsFor = ""; page.loadApps(); } });
    }
    function exportCommand() {
        var cmd = cmdField.text.trim();
        if (cmd === "") return;
        Backend.act(["export-bin", boxName, cmd], "„" + cmd + "“ kannst du jetzt im Terminal benutzen",
                    function (r) { if (r.ok) cmdField.text = ""; });
    }
    function installPackages() {
        var pkgs = pkgField.text.trim().split(/\s+/).filter(p => p !== "");
        if (pkgs.length === 0) return;
        Backend.runJob("Installation in „" + boxName + "“", ["install", boxName].concat(pkgs),
                       function (r) { if (r.ok) pkgField.text = ""; });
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
                text: page.busyWith === "start" ? "startet …" : page.busyWith === "stop" ? "stoppt …"
                    : page.box && page.box.running ? "läuft" : "gestoppt"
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
            Chip { text: "Pentest-Netz"; visible: !!page.box && page.box.pentest; tint: Theme.error }
            Chip { text: page.box && page.box.running ? Backend.formatBytes(page.box.memory) + " RAM" : ""; visible: !!page.box && page.box.running && page.box.memory !== null }
        }
        Row {
            spacing: 8; topPadding: 6
            Btn {
                kind: "filled"; text: "Terminal öffnen"
                onClicked: Backend.openTerminal(page.boxName)
            }
            Btn {
                text: page.box && page.box.running ? "Stoppen" : "Starten"
                busy: page.busyWith !== ""
                onClicked: Backend.boxAction(page.boxName, page.box.running ? "stop" : "start", "")
            }
            Btn {
                text: "Aktualisieren"
                onClicked: Backend.runJob("„" + page.boxName + "“ wird aktualisiert", ["update", page.boxName])
            }
            Btn { kind: "text"; danger: true; text: "Löschen"; onClicked: { page.purgeHome = false; page.confirmDelete = true; } }
        }
    }

    // ---------------- Reiter
    Row {
        id: tabs
        anchors { left: parent.left; top: header.bottom; leftMargin: 32; topMargin: 22 }
        spacing: 4
        Repeater {
            model: ["Apps", "Befehle", "Pakete"]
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
                text: "Noch keine grafischen Apps in dieser Box.\nInstalliere welche im Reiter „Pakete“, z. B. wireshark."
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Text {
                anchors.centerIn: parent; visible: page.appsLoading && page.apps.length === 0
                text: "Apps werden gelesen …"; color: Theme.textDim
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
                            kind: "text"; text: "Starten"
                            onClicked: Backend.launch(page.boxName, appRow.modelData.command, appRow.modelData.terminal)
                        }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: "Im Launcher"; color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1 }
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
                text: "Mach Programme der Box zu normalen Terminal-Befehlen. Danach tippst du z. B. einfach „nmap -sV 10.0.0.1“ oder „wireshark“ in dein Terminal und es läuft automatisch in dieser Box."
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Row {
                width: parent.width; spacing: 10
                Field { id: cmdField; width: parent.width - addCmd.width - 10; mono: true; placeholder: "Befehl, z. B. nmap"; onAccepted: page.exportCommand() }
                Btn { id: addCmd; kind: "filled"; text: "Hinzufügen"; anchors.verticalCenter: parent.verticalCenter; onClicked: page.exportCommand() }
            }
            Text {
                visible: page.boxCommands.length === 0
                text: "Noch keine Befehle exportiert."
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
                        text: modelData.cmd; color: Theme.text
                        font.family: Theme.mono; font.pixelSize: Theme.fontSize + 1
                    }
                    Btn {
                        anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        kind: "text"; danger: true; text: "Entfernen"
                        onClicked: Backend.act(["unexport-bin", page.boxName, modelData.cmd], "„" + modelData.cmd + "“ entfernt")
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
                text: "Pakete mit " + (page.box ? page.box.pkgmgr : "") + " installieren. Mehrere Namen mit Leerzeichen trennen. Grafische Programme erscheinen danach im Reiter „Apps“."
                color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Row {
                width: parent.width; spacing: 10
                Field { id: pkgField; width: parent.width - inst.width - 10; mono: true; placeholder: "z. B. nmap wireshark"; onAccepted: page.installPackages() }
                Btn { id: inst; kind: "filled"; text: "Installieren"; anchors.verticalCenter: parent.verticalCenter; onClicked: page.installPackages() }
            }
            Flow {
                width: parent.width; spacing: 8
                visible: !!page.box && page.box.pkgmgr === "apt" && page.box.image.indexOf("kali") >= 0
                Text { text: "Kali-Pakete:"; color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; height: 26; verticalAlignment: Text.AlignVCenter }
                Repeater {
                    model: [
                        { label: "Top 10 Tools", pkg: "kali-tools-top10" },
                        { label: "Standard (groß)", pkg: "kali-linux-default" },
                        { label: "Web", pkg: "kali-tools-web" },
                        { label: "WLAN", pkg: "kali-tools-wireless" },
                        { label: "Passwörter", pkg: "kali-tools-passwords" }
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
                Text { text: "„" + page.boxName + "“ löschen?"; color: Theme.text; font.family: Theme.sans; font.pixelSize: 18; font.weight: Font.Bold }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: "Die Box, alle darin installierten Pakete und ihre Launcher-Einträge und Befehle werden entfernt."
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                }
                Row {
                    spacing: 12
                    Toggle { checked: page.purgeHome; onToggled: v => page.purgeHome = v }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Auch den Home-Ordner der Box löschen"
                        color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                    }
                }
                Row {
                    anchors.right: parent.right; spacing: 8
                    Btn { kind: "text"; text: "Abbrechen"; onClicked: page.confirmDelete = false }
                    Btn {
                        kind: "filled"; danger: true; text: "Löschen"
                        onClicked: {
                            var name = page.boxName;
                            page.confirmDelete = false;
                            Backend.setBusy(name, "rm");
                            Backend.act(["rm", name].concat(page.purgeHome ? ["--purge"] : []), "„" + name + "“ gelöscht",
                                        function () { Backend.setBusy(name, ""); });
                        }
                    }
                }
            }
        }
    }
}
