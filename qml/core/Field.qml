// Einzeiliges Eingabefeld mit Platzhalter
import QtQuick

Rectangle {
    id: field
    property alias text: ti.text
    property string placeholder: ""
    property bool mono: false
    property alias input: ti
    signal accepted()

    implicitHeight: 40
    radius: Theme.radiusSmall
    color: Theme.surfaceHigh
    border.width: ti.activeFocus ? 2 : 1
    border.color: ti.activeFocus ? Theme.primary : Theme.outline
    Behavior on border.color { ColorAnimation { duration: 120 } }

    TextInput {
        id: ti
        anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
        verticalAlignment: TextInput.AlignVCenter
        color: Theme.text
        selectionColor: Theme.primaryContainer
        selectedTextColor: Theme.onPrimaryContainer
        font.pixelSize: Theme.fontSize + 1
        font.family: field.mono ? Theme.mono : Theme.sans
        clip: true
        selectByMouse: true
        onAccepted: field.accepted()
    }
    Text {
        anchors { fill: ti }
        verticalAlignment: Text.AlignVCenter
        text: field.placeholder
        color: Theme.textDim
        font: ti.font
        visible: ti.text === "" && !ti.preedit
        elide: Text.ElideRight
    }
    MouseArea { anchors.fill: parent; cursorShape: Qt.IBeamCursor; acceptedButtons: Qt.NoButton }
}
