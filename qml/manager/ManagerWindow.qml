// Verwaltungsfenster: links die Boxen, rechts Details oder "Neue Box"
import QtQuick
import Quickshell
import "../core"

FloatingWindow {
    id: win
    title: "secbox"
    color: Theme.bg
    implicitWidth: 1000
    implicitHeight: 660
    minimumSize: Qt.size(820, 520)

    property string selected: ""        // Name der gewählten Box
    property string page: "box"         // "box", "new" oder "settings"
    property bool updateDismissed: false // I18n.tr("Später") gilt bis zum nächsten Öffnen des Fensters

    // Beim Öffnen nach einer neuen secbox-Version sehen (das Backend fragt höchstens alle 15 min)
    Component.onCompleted: Backend.checkUpdate(false)

    // Gewählte Box verschwunden (gelöscht)? Dann Auswahl zurücksetzen
    Connections {
        target: Backend
        function onBoxesChanged() {
            if (win.selected !== "" && !Backend.boxByName(win.selected)) win.selected = "";
            if (win.selected === "" && win.page === "box" && Backend.boxes.length > 0) win.selected = Backend.boxes[0].name;
        }
    }

    Row {
        anchors.fill: parent

        // ---------------- Seitenleiste
        Rectangle {
            id: sidebar
            width: 270; height: parent.height
            color: Theme.surface

            Column {
                id: head
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
                spacing: 2
                Text { text: "secbox"; color: Theme.text; font.family: Theme.sans; font.pixelSize: 22; font.weight: Font.Bold }
                Text {
                    text: Backend.runtime ? I18n.tr("Boxen über %1").arg(Backend.runtime) : "…"
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            Rectangle {
                id: gear
                anchors { right: parent.right; top: parent.top; margins: 16; topMargin: 20 }
                width: 36; height: 36; radius: 18
                color: win.page === "settings" ? Theme.primaryContainer : ga.containsMouse ? Theme.surfaceHigh : "transparent"
                Behavior on color { ColorAnimation { duration: 140 } }
                Text {
                    anchors.centerIn: parent; text: "⚙"
                    color: win.page === "settings" ? Theme.onPrimaryContainer : Theme.textDim
                    font.pixelSize: 19
                }
                MouseArea { id: ga; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.page = win.page === "settings" ? "box" : "settings" }
            }

            ListView {
                id: list
                anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: addBtn.top; margins: 12; topMargin: 18 }
                clip: true
                spacing: 4
                model: Backend.boxes
                delegate: BoxRow {
                    required property var modelData
                    width: list.width
                    box: modelData
                    selected: win.page === "box" && win.selected === modelData.name
                    onClicked: { win.page = "box"; win.selected = modelData.name; }
                }
                Text {
                    anchors.centerIn: parent
                    visible: Backend.loaded && Backend.boxes.length === 0
                    text: I18n.tr("Noch keine Box")
                    color: Theme.textDim
                }
            }

            Btn {
                id: addBtn
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
                kind: win.page === "new" ? "tonal" : "filled"
                text: I18n.tr("+  Neue Box")
                onClicked: win.page = "new"
            }
        }

        // ---------------- Inhalt
        Item {
            id: content
            width: parent.width - sidebar.width; height: parent.height

            // Hinweis auf eine neue Version, oben über der Seite
            Rectangle {
                id: updateBar
                readonly property bool show: Backend.updateAvailable && !win.updateDismissed
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                height: show ? 60 : 0
                visible: show
                radius: Theme.radius
                color: Theme.primaryContainer
                Text {
                    anchors { left: parent.left; leftMargin: 18; right: updateBtns.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    text: I18n.tr("Neue Version verfügbar") + (Backend.updateInfo && Backend.updateInfo.latest_version
                          && Backend.updateInfo.latest_version !== Backend.updateInfo.version
                          ? ": " + Backend.updateInfo.version + " → " + Backend.updateInfo.latest_version : "")
                    color: Theme.onPrimaryContainer
                    font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                }
                Row {
                    id: updateBtns
                    anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    spacing: 8
                    Btn { kind: "text"; text: I18n.tr("Später"); onClicked: win.updateDismissed = true }
                    Btn {
                        kind: "filled"; text: I18n.tr("Aktualisieren")
                        onClicked: Backend.startUpdate(function (r) { if (r.ok) win.updateDismissed = true; })
                    }
                }
            }
            Item {
                id: pages
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; top: updateBar.show ? updateBar.bottom : parent.top }
                anchors.topMargin: updateBar.show ? 4 : 0

                NewBoxPage {
                    anchors.fill: parent
                    visible: win.page === "new"
                    onCancel: win.page = "box"
                    onCreated: name => { win.page = "box"; win.selected = name; }
                }
                BoxPage {
                    anchors.fill: parent
                    visible: win.page === "box" && win.selected !== ""
                    boxName: win.selected
                }
                SettingsPage {
                    anchors.fill: parent
                    visible: win.page === "settings"
                    onClose: win.page = "box"
                }
                Column {   // Leerzustand
                    anchors.centerIn: parent
                    spacing: 14
                    visible: win.page === "box" && win.selected === "" && Backend.loaded
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: I18n.tr("Willkommen bei secbox")
                        color: Theme.text; font.family: Theme.sans; font.pixelSize: 22; font.weight: Font.Bold
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 380; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                        text: I18n.tr("Eine Box ist ein leichtes Linux-System (z. B. Kali oder Fedora) in einem Container. Programme daraus öffnen sich wie normale Apps und die Box läuft nur, solange du sie brauchst.")
                        color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                        lineHeight: 1.3
                    }
                    Btn {
                        anchors.horizontalCenter: parent.horizontalCenter
                        kind: "filled"; text: I18n.tr("Erste Box hinzufügen")
                        onClicked: win.page = "new"
                    }
                }
            }
        }
    }

    JobSheet { anchors.fill: parent }

    // ---------------- Meldung unten
    Rectangle {
        id: toast
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Backend.toast !== "" ? 22 : -60 }
        width: Math.min(toastText.implicitWidth + 36, parent.width - 80)
        height: toastText.implicitHeight + 20
        radius: 12
        color: Backend.toastError ? Theme.errorContainer : Theme.surfaceHighest
        opacity: Backend.toast !== "" ? 1 : 0
        Behavior on anchors.bottomMargin { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: 180 } }
        Text {
            id: toastText
            anchors.centerIn: parent
            width: Math.min(implicitWidth, toast.parent.width - 116)
            text: Backend.toast
            wrapMode: Text.WordWrap
            color: Backend.toastError ? Theme.onErrorContainer : Theme.text
            font.family: Theme.sans; font.pixelSize: Theme.fontSize
        }
        MouseArea { anchors.fill: parent; onClicked: Backend.toast = "" }
    }
}
