// Überlagerung mit Fortschritt und Log eines laufenden Vorgangs (Anlegen, Installieren, Aktualisieren)
import QtQuick
import "../core"

Item {
    id: sheet
    visible: opacity > 0
    opacity: Backend.job ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 180 } }

    readonly property var job: Backend.job
    readonly property var lines: job ? job.lines : []
    readonly property string lastStep: job ? job.step : ""

    Rectangle { anchors.fill: parent; color: Theme.alpha("#000000", 0.45) }
    MouseArea { anchors.fill: parent }   // Klicks nicht durchlassen

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: Math.min(parent.width - 80, 720); height: Math.min(parent.height - 80, 480)
        radius: 20
        color: Theme.surface
        scale: Backend.job ? 1 : 0.96
        Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

        Column {
            id: top
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 22 }
            spacing: 6
            Text {
                text: sheet.job ? sheet.job.title : ""
                color: Theme.text; font.family: Theme.sans; font.pixelSize: 18; font.weight: Font.Bold
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                text: !sheet.job ? "" : sheet.job.running ? sheet.lastStep
                    : sheet.job.ok ? I18n.tr("Fertig") : I18n.tr("Fehler: %1").arg(sheet.job.error)
                color: sheet.job && !sheet.job.running && !sheet.job.ok ? Theme.error
                    : sheet.job && !sheet.job.running ? Theme.success : Theme.textDim
                font.family: Theme.sans; font.pixelSize: Theme.fontSize
            }
            Item {   // Fortschrittsbalken (unbestimmt)
                width: parent.width; height: 4
                visible: sheet.job && sheet.job.running
                clip: true
                Rectangle { anchors.fill: parent; radius: 2; color: Theme.surfaceHighest }
                Rectangle {
                    id: runner
                    width: parent.width * 0.3; height: parent.height; radius: 2
                    color: Theme.primary
                    NumberAnimation on x {
                        from: -runner.width; to: card.width; duration: 1200
                        loops: Animation.Infinite; running: runner.visible
                    }
                }
            }
        }

        Rectangle {
            anchors { left: parent.left; right: parent.right; top: top.bottom; bottom: closeBtn.top; margins: 22; topMargin: 14 }
            radius: Theme.radiusSmall
            color: Theme.bg
            ListView {
                id: log
                anchors { fill: parent; margins: 10 }
                clip: true
                model: sheet.lines
                onCountChanged: Qt.callLater(positionViewAtEnd)
                delegate: Text {
                    required property var modelData
                    width: log.width
                    wrapMode: Text.WrapAnywhere
                    text: modelData.text
                    color: modelData.step ? Theme.primary : Theme.textDim
                    font.family: Theme.mono
                    font.pixelSize: Theme.fontSize - 2
                    font.weight: modelData.step ? Font.DemiBold : Font.Normal
                    topPadding: modelData.step ? 6 : 0
                }
            }
        }

        Btn {
            id: closeBtn
            anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
            kind: "filled"
            text: sheet.job && sheet.job.running ? I18n.tr("Läuft …") : I18n.tr("Schließen")
            enabled_: !!sheet.job && !sheet.job.running
            onClicked: Backend.closeJob()
        }
    }
}
