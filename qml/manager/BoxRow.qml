// Eine Zeile in der Box-Liste: Status-Punkt, Name, Image, RAM
import QtQuick
import "../core"

Rectangle {
    id: row
    property var box
    property bool selected: false
    signal clicked()

    readonly property string busyWith: Backend.busy[box.name] || ""
    implicitHeight: 58
    radius: Theme.radius
    color: selected ? Theme.primaryContainer : area.containsMouse ? Theme.surfaceHigh : "transparent"
    Behavior on color { ColorAnimation { duration: 140 } }

    Rectangle {
        id: dot
        anchors { left: parent.left; leftMargin: 14; verticalCenter: parent.verticalCenter }
        width: 10; height: 10; radius: 5
        color: row.box.running ? Theme.success : Theme.alpha(Theme.textDim, 0.5)
        Behavior on color { ColorAnimation { duration: 200 } }
        SequentialAnimation on opacity {   // pulsiert, solange gestartet/gestoppt wird
            running: row.busyWith !== ""
            loops: Animation.Infinite
            NumberAnimation { to: 0.25; duration: 450 }
            NumberAnimation { to: 1; duration: 450 }
            onRunningChanged: if (!running) dot.opacity = 1
        }
    }
    Column {
        anchors { left: dot.right; leftMargin: 12; right: mem.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        spacing: 2
        Text {
            width: parent.width; elide: Text.ElideRight
            text: row.box.name
            color: row.selected ? Theme.onPrimaryContainer : Theme.text
            font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold
        }
        Text {
            width: parent.width; elide: Text.ElideMiddle
            text: row.box.image
            color: row.selected ? Theme.alpha(Theme.onPrimaryContainer, 0.75) : Theme.textDim
            font.family: Theme.sans; font.pixelSize: Theme.fontSize - 2
        }
    }
    Text {
        id: mem
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        text: row.box.running ? Backend.formatBytes(row.box.memory) : ""
        color: row.selected ? Theme.onPrimaryContainer : Theme.textDim
        font.family: Theme.sans; font.pixelSize: Theme.fontSize - 2
    }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: row.clicked() }
}
