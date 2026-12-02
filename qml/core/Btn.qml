// Schaltfläche in drei Varianten: "filled" (Hauptaktion), "tonal" und "text"
import QtQuick

Rectangle {
    id: btn
    property string text: ""
    property string kind: "tonal"
    property bool danger: false
    property bool busy: false
    property bool enabled_: true
    signal clicked()

    readonly property color fg: !enabled_ ? Theme.alpha(Theme.text, 0.38)
        : kind === "filled" ? (danger ? Theme.bg : Theme.onPrimary)
        : danger ? Theme.error : (kind === "text" ? Theme.primary : Theme.text)
    readonly property color base: kind === "filled" ? (danger ? Theme.error : Theme.primary)
        : kind === "tonal" ? Theme.surfaceHighest : "transparent"

    implicitWidth: label.implicitWidth + 32
    implicitHeight: 36
    radius: height / 2
    color: !enabled_ && kind !== "text" ? Theme.alpha(Theme.text, 0.08) : base
    opacity: busy ? 0.7 : 1

    Rectangle {   // Hover/Press-Schicht
        anchors.fill: parent; radius: parent.radius
        color: btn.fg
        opacity: !btn.enabled_ ? 0 : area.pressed ? 0.16 : area.containsMouse ? 0.08 : 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
    }
    Text {
        id: label
        anchors.centerIn: parent
        text: btn.busy ? "…" : btn.text
        color: btn.fg
        font.family: Theme.sans; font.pixelSize: Theme.fontSize; font.weight: Font.DemiBold
    }
    MouseArea {
        id: area
        anchors.fill: parent; hoverEnabled: true
        cursorShape: btn.enabled_ ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (btn.enabled_ && !btn.busy) btn.clicked()
    }
    Behavior on color { ColorAnimation { duration: 150 } }
}
