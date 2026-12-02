// Neue Box anlegen: Name + beliebiges Container-Image, Vorschläge füllen die Felder nur aus
import QtQuick
import "../core"

Item {
    id: page
    signal cancel()
    signal created(string name)

    property bool pentest: false
    readonly property var suggestions: [
        { label: "Kali", name: "kali", image: "kalilinux/kali-rolling", pentest: true },
        { label: "Parrot", name: "parrot", image: "parrotsec/core", pentest: true },
        { label: "Fedora", name: "fedora", image: "registry.fedoraproject.org/fedora:latest", pentest: false },
        { label: "Red Hat UBI", name: "rhel", image: "registry.access.redhat.com/ubi9/ubi", pentest: false },
        { label: "Rocky", name: "rocky", image: "docker.io/rockylinux/rockylinux:9", pentest: false },
        { label: "Alma", name: "alma", image: "docker.io/library/almalinux:9", pentest: false },
        { label: "Ubuntu", name: "ubuntu", image: "docker.io/library/ubuntu:24.04", pentest: false },
        { label: "Debian", name: "debian", image: "docker.io/library/debian:stable", pentest: false },
        { label: "Arch", name: "arch", image: "docker.io/library/archlinux:latest", pentest: false },
        { label: "openSUSE", name: "opensuse", image: "registry.opensuse.org/opensuse/tumbleweed", pentest: false }
    ]

    readonly property bool nameOk: /^[a-z0-9][a-z0-9-]{0,30}$/.test(nameField.text) && !Backend.boxByName(nameField.text)
    readonly property bool imageOk: /^\S+$/.test(imageField.text)

    onVisibleChanged: if (visible) { nameField.text = ""; imageField.text = ""; pentest = false; nameField.input.forceActiveFocus(); }

    function submit() {
        if (!nameOk || !imageOk) return;
        var name = nameField.text;
        var args = ["create", name, imageField.text];
        if (pentest) args.push("--pentest-net");
        Backend.runJob(I18n.tr("Box „%1“ wird angelegt").arg(name), args, function (r) { if (r.ok) page.created(name); });
    }

    Flickable {
        anchors.fill: parent
        contentHeight: col.height + 64
        clip: true
        Column {
            id: col
            x: 40; y: 36
            width: Math.min(parent.width - 80, 620)
            spacing: 22

            Column {
                spacing: 6
                Text { text: I18n.tr("Neue Box"); color: Theme.text; font.family: Theme.sans; font.pixelSize: 24; font.weight: Font.Bold }
                Text {
                    width: col.width; wrapMode: Text.WordWrap
                    text: I18n.tr("Gib ein beliebiges Container-Image an. Der Paketmanager (apt, dnf, pacman …) wird automatisch erkannt.")
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize
                }
            }

            Column {
                width: parent.width; spacing: 8
                Text { text: I18n.tr("Vorschläge"); color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1; font.weight: Font.DemiBold }
                Flow {
                    width: parent.width; spacing: 8
                    Repeater {
                        model: page.suggestions
                        Chip {
                            required property var modelData
                            text: modelData.label
                            clickable: true
                            tint: Theme.primary
                            selected: imageField.text === modelData.image
                            onClicked: {
                                imageField.text = modelData.image;
                                if (nameField.text === "" || page.suggestions.some(s => s.name === nameField.text)) nameField.text = modelData.name;
                                page.pentest = modelData.pentest;
                            }
                        }
                    }
                }
            }

            Column {
                width: parent.width; spacing: 8
                Text { text: "Name"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize; font.weight: Font.DemiBold }
                Field {
                    id: nameField
                    width: parent.width
                    placeholder: I18n.tr("z. B. kali")
                    onAccepted: imageField.input.forceActiveFocus()
                }
                Text {
                    visible: nameField.text !== "" && !page.nameOk
                    text: Backend.boxByName(nameField.text) ? I18n.tr("Diesen Namen gibt es schon") : I18n.tr("Nur Kleinbuchstaben, Ziffern und „-“")
                    color: Theme.error; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            Column {
                width: parent.width; spacing: 8
                Text { text: "Image"; color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize; font.weight: Font.DemiBold }
                Field {
                    id: imageField
                    width: parent.width
                    mono: true
                    placeholder: I18n.tr("z. B. kalilinux/kali-rolling")
                    onAccepted: page.submit()
                }
                Text {
                    visible: imageField.text.indexOf("ubi") >= 0
                    width: parent.width; wrapMode: Text.WordWrap
                    text: I18n.tr("Hinweis: Das freie Red-Hat-Image (UBI) hat nur einen Teil der RHEL-Pakete. Für mehr ohne Abo: Rocky oder Alma (1:1 kompatibel).")
                    color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                }
            }

            Rectangle {
                width: parent.width; height: pentestCol.height + 28
                radius: Theme.radius; color: Theme.surface
                Column {
                    id: pentestCol
                    anchors { left: parent.left; right: tgl.left; margins: 16; verticalCenter: parent.verticalCenter }
                    spacing: 4
                    Text { text: I18n.tr("Pentest-Netzwerk"); color: Theme.text; font.family: Theme.sans; font.pixelSize: Theme.fontSize + 1; font.weight: Font.DemiBold }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: I18n.tr("Box nutzt das Netzwerk des Rechners direkt und darf Raw-Pakete senden (nmap-SYN-Scan, Wireshark-Mitschnitt, WLAN-Adapter). Nur für Sicherheits-Tools einschalten.")
                        color: Theme.textDim; font.family: Theme.sans; font.pixelSize: Theme.fontSize - 1
                    }
                }
                Toggle {
                    id: tgl
                    anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    checked: page.pentest
                    onToggled: v => page.pentest = v
                }
            }

            Row {
                spacing: 10
                Btn {
                    kind: "filled"; text: I18n.tr("Box anlegen")
                    enabled_: page.nameOk && page.imageOk && !(Backend.job && Backend.job.running)
                    onClicked: page.submit()
                }
                Btn { kind: "text"; text: I18n.tr("Abbrechen"); onClicked: page.cancel() }
            }
        }
    }
}
