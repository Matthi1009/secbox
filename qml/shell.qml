// secbox: Oberfläche (ein Quickshell-Prozess). Fenster werden nur bei Bedarf geladen.
//   secbox          Verwaltung öffnen
//   secbox quick    Schnellstart-Popup
// Ohne "secbox daemon" beendet sich der Prozess, sobald kein Fenster mehr offen ist.
import QtQuick
import Quickshell
import Quickshell.Io
import "core"
import "manager"
import "quick"

ShellRoot {
    id: shell

    property bool managerOpen: false
    property bool quickOpen: false
    readonly property bool persistent: Quickshell.env("SECBOX_PERSIST") === "1"

    // Wunsch für das Verwaltungsfenster ("new" oder Box-Name). Das Fenster wird verzögert
    // geladen, daher übernimmt es den Wunsch selbst, sobald es existiert.
    property string pendingView: ""
    function openManager(view) {
        pendingView = view || "";
        managerOpen = true;
        if (managerLoader.item) applyView(managerLoader.item);
    }
    function applyView(win) {
        if (pendingView === "new" || pendingView === "settings") win.page = pendingView;
        else if (pendingView !== "") { win.page = "box"; win.selected = pendingView; }
        pendingView = "";
    }

    Binding { target: Backend; property: "active"; value: shell.managerOpen || shell.quickOpen }

    LazyLoader {
        id: managerLoader
        active: shell.managerOpen
        ManagerWindow {
            visible: true
            onClosed: shell.managerOpen = false
            Component.onCompleted: shell.applyView(this)
        }
    }

    LazyLoader {
        active: shell.quickOpen
        QuickPopup {
            visible: true
            onCloseRequested: shell.quickOpen = false
            onOpenManager: shell.openManager("")
        }
    }

    // Beenden, wenn nichts mehr offen ist und kein Vorgang läuft (spart RAM)
    Timer {
        id: idleQuit
        interval: 1500
        running: !shell.persistent && !shell.managerOpen && !shell.quickOpen
                 && !(Backend.job && Backend.job.running) && Backend.pending === 0
        onTriggered: Qt.quit()
    }

    IpcHandler {
        target: "secbox"
        function ping(): string { return "pong"; }
        function manager(): void { shell.openManager(""); }
        function newBox(): void { shell.openManager("new"); }
        function settings(): void { shell.openManager("settings"); }
        function select(name: string): void { shell.openManager(name); }
        function toggleManager(): void { shell.managerOpen = !shell.managerOpen; }
        function quick(): void { shell.quickOpen = true; }
        function toggleQuick(): void { shell.quickOpen = !shell.quickOpen; }
        function refresh(): void { Backend.refresh(); }
        // Welche Farben gerade aktiv sind (zum Nachsehen ohne Screenshot)
        function theme(): string {
            return JSON.stringify({ source: Theme.source, active: Theme.activeSource ? Theme.activeSource.label : "",
                                    mode: Theme.mode, primary: Theme.primary.toString(), background: Theme.bg.toString(),
                                    sources: (Theme.sources || []).map(s => s.label) });
        }
        // Für `secbox update`: wie die Oberfläche nach dem Update wieder gestartet wird
        function mode(): string { return shell.persistent ? "daemon" : "normal"; }
        function quit(): void { Qt.quit(); }
    }

    Component.onCompleted: {
        var start = Quickshell.env("SECBOX_START");
        if (start === "quick") shell.quickOpen = true;
        else if (start === "new" || start === "settings") shell.openManager(start);
        else if (start !== "none") shell.openManager("");
    }
}
