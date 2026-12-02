// Schalter (an/aus) im Material-Stil
import QtQuick

Item {
    id: tg
    property bool checked: false
    property bool busy: false
    signal toggled(bool value)
    implicitWidth: 46; implicitHeight: 26
    opacity: busy ? 0.5 : 1

    Rectangle {
        anchors.fill: parent; radius: height / 2
        color: tg.checked ? Theme.primary : Theme.surfaceHighest
        border.width: tg.checked ? 0 : 2
        border.color: Theme.outline
        Behavior on color { ColorAnimation { duration: 150 } }
    }
    Rectangle {
        width: tg.checked ? 18 : 14; height: width; radius: width / 2
        anchors.verticalCenter: parent.verticalCenter
        x: tg.checked ? parent.width - width - 4 : 6
        color: tg.checked ? Theme.onPrimary : Theme.textDim
        Behavior on x { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: 160 } }
    }
    MouseArea {
        anchors.fill: parent; cursorShape: Qt.PointingHandCursor
        onClicked: if (!tg.busy) tg.toggled(!tg.checked)
    }
}
