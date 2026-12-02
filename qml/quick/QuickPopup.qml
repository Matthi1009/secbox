// Schnellstart per Tastenkürzel: kleines Menü in der Bildschirmmitte (wie Rofi) mit Suche über alle
// exportierten Apps und Box-Terminals. Ohne Anker zentriert der Compositor die Fläche selbst.
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "../core"

PanelWindow {
    id: pop
    signal closeRequested()
    signal openManager()

    // Feste Größe (Suchfeld + 7 Zeilen), damit das Menü beim Tippen nicht springt
    implicitWidth: 560
    implicitHeight: 14 + 48 + 8 + 7 * 54 + 8
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "secbox-quick"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    property string query: ""
    property int current: 0

    // Treffer: exportierte Apps, Terminals aller Boxen, Verwaltung
    readonly property var items: {
        var q = query.trim().toLowerCase();
        var out = [];
        var apps = Backend.exportedApps;
        for (var i = 0; i < apps.length; i++)
            out.push({ kind: "app", title: apps[i].name, sub: apps[i].box, icon: apps[i].icon, command: apps[i].command });
        var boxes = Backend.boxes;
        for (var j = 0; j < boxes.length; j++)
            out.push({ kind: "terminal", title: "Terminal: " + boxes[j].name, sub: boxes[j].image, icon: "", box: boxes[j].name });
        out.push({ kind: "manager", title: I18n.tr("secbox verwalten"), sub: I18n.tr("Boxen anlegen, Apps und Pakete"), icon: "" });
        if (q === "") return out;
        return out.filter(it => (it.title + " " + it.sub).toLowerCase().indexOf(q) >= 0);
    }
    onItemsChanged: current = Math.min(current, Math.max(0, items.length - 1))

    function activate(it) {
        if (!it) return;
        if (it.kind === "app") Quickshell.execDetached(it.command);
        else if (it.kind === "terminal") Backend.openTerminal(it.box);
        else pop.openManager();
        pop.closeRequested();
    }

    // Klick neben das Menü schließt es. Das geht nur unter Hyprland, sonst bleibt Escape.
    LazyLoader {
        active: !!Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE")
        HyprlandFocusGrab {
            windows: [pop]
            active: true
            onCleared: pop.closeRequested()
        }
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: 22
        color: Theme.surface
        border.width: 1; border.color: Theme.outline

        Field {
            id: search
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            height: 48
            placeholder: I18n.tr("App oder Box suchen …")
            onAccepted: pop.activate(pop.items[pop.current])
            Component.onCompleted: input.forceActiveFocus()
            Binding { target: pop; property: "query"; value: search.text }
            Keys.forwardTo: [keys]
        }
        Item {
            id: keys
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Escape) { pop.closeRequested(); event.accepted = true; }
                else if (event.key === Qt.Key_Down || (event.key === Qt.Key_Tab)) { pop.current = Math.min(pop.current + 1, pop.items.length - 1); event.accepted = true; }
                else if (event.key === Qt.Key_Up || event.key === Qt.Key_Backtab) { pop.current = Math.max(pop.current - 1, 0); event.accepted = true; }
            }
        }

        ListView {
            id: list
            anchors { left: parent.left; right: parent.right; top: search.bottom; bottom: parent.bottom; margins: 8; leftMargin: 14; rightMargin: 14 }
            clip: true
            model: pop.items
            currentIndex: pop.current
            highlightMoveDuration: 90
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: list.width; height: 54; radius: 14
                color: index === pop.current ? Theme.primaryContainer : "transparent"
                Behavior on color { ColorAnimation { duration: 90 } }
                AppIcon {
                    id: ic
                    anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                    width: 32; height: 32
                    source: row.modelData.icon
                    label: row.modelData.kind === "terminal" ? ">" : row.modelData.kind === "manager" ? "S" : row.modelData.title
                }
                Column {
                    anchors { left: ic.right; leftMargin: 12; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.title
                        color: row.index === pop.current ? Theme.onPrimaryContainer : Theme.text
                        font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.sub
                        color: row.index === pop.current ? Theme.alpha(Theme.onPrimaryContainer, 0.7) : Theme.textDim
                        font.family: Theme.sans; font.pixelSize: Theme.fontSize - 2
                    }
                }
                MouseArea {
                    anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onEntered: pop.current = row.index
                    onClicked: pop.activate(row.modelData)
                }
            }
        }
    }
}
