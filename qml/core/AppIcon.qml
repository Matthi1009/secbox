// App-Icon aus Datei, sonst ein farbiger Kreis mit Anfangsbuchstaben
import QtQuick

Item {
    id: ic
    property string source: ""
    property string label: "?"
    implicitWidth: 36; implicitHeight: 36

    readonly property bool hasFile: source !== "" && source.charAt(0) === "/"
    Image {
        id: img
        anchors.fill: parent
        source: ic.hasFile ? "file://" + ic.source : ""
        sourceSize: Qt.size(width * 2, height * 2)
        fillMode: Image.PreserveAspectFit
        smooth: true; asynchronous: true
        visible: status === Image.Ready
    }
    Rectangle {
        anchors.fill: parent
        radius: width / 3
        visible: img.status !== Image.Ready
        color: Theme.primaryContainer
        Text {
            anchors.centerIn: parent
            text: (ic.label || "?").charAt(0).toUpperCase()
            color: Theme.onPrimaryContainer
            font.family: Theme.sans; font.pixelSize: parent.height * 0.45; font.weight: Font.Bold
        }
    }
}
