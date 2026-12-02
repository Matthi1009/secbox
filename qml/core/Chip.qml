// Kleines Etikett oder anklickbarer Vorschlag
import QtQuick

Rectangle {
    id: chip
    property string text: ""
    property color tint: Theme.textDim
    property bool clickable: false
    property bool selected: false
    signal clicked()
    implicitWidth: lbl.implicitWidth + 20
    implicitHeight: 26
    radius: 8
    color: selected ? Theme.primaryContainer : Theme.alpha(tint, area.containsMouse ? 0.2 : 0.12)
    border.width: selected ? 0 : 1
    border.color: Theme.alpha(tint, 0.25)
    Behavior on color { ColorAnimation { duration: 120 } }
    Text {
        id: lbl
        anchors.centerIn: parent
        text: chip.text
        color: chip.selected ? Theme.onPrimaryContainer : chip.tint
        font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; font.weight: Font.Medium
    }
    MouseArea {
        id: area
        anchors.fill: parent; hoverEnabled: chip.clickable; enabled: chip.clickable
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.clicked()
    }
}
