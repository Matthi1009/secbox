// Verbindung zum Python-Backend (secbox-core). Jeder Aufruf ist ein eigener Prozess,
// der JSON-Lines liefert. Hier liegen auch die gemeinsamen Daten (Boxen, exportierte Apps).
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    // Pfad zu secbox-core: vom Starter gesetzt, sonst relativ zum Repo
    readonly property string core: Quickshell.env("SECBOX_CORE")
        || decodeURIComponent(Qt.resolvedUrl("../../bin/secbox-core").toString().replace("file://", ""))

    property bool active: false            // ein Fenster ist sichtbar: Status regelmäßig abfragen
    property int pending: 0                 // laufende secbox-core-Prozesse (vor dem Beenden abwarten)
    property var boxes: []
    property var exportedApps: []
    property var commands: []
    property bool loaded: false
    property string runtime: ""
    property string version: ""
    property var busy: ({})                 // Box-Name -> laufende Aktion ("start", "stop" …)

    // Ein länger laufender Vorgang (Anlegen, Installieren …) mit Log
    property var job: null                  // { title, lines, running, ok, error }
    signal jobFinished(bool ok)

    // Kurze Meldung unten im Fenster
    property string toast: ""
    property bool toastError: false
    function notify(text, isError) { toastError = !!isError; toast = ""; toast = text; toastTimer.restart(); }
    Timer { id: toastTimer; interval: 4500; onTriggered: root.toast = "" }

    Component {
        id: procComp
        Process {
            id: proc
            property var lineHandler: null
            property var doneHandler: null
            property var result: null
            stdout: SplitParser {
                onRead: line => proc.handle(line)
            }
            stderr: StdioCollector { id: errOut }
            function handle(line) {
                var ev;
                try { ev = JSON.parse(line); } catch (e) { return; }
                if (ev.event === "result") proc.result = ev;
                else if (proc.lineHandler) proc.lineHandler(ev);
            }
            onExited: (code, status) => {
                root.pending = Math.max(0, root.pending - 1);
                var r = proc.result || { ok: false, error: (errOut.text || "").trim().split("\n").pop() || I18n.tr("secbox-core beendet mit Code %1").arg(code) };
                if (proc.doneHandler) proc.doneHandler(r);
                Qt.callLater(() => proc.destroy());
            }
        }
    }

    // Ruft secbox-core auf; done(result) bekommt {ok, data|error}, onEvent(ev) jede Fortschrittszeile
    function call(args, done, onEvent) {
        var p = procComp.createObject(root, {
            command: [root.core].concat(args),
            environment: ({ SECBOX_LANG: I18n.lang }),   // Meldungen des Backends in derselben Sprache
            lineHandler: onEvent || null,
            doneHandler: done || null
        });
        root.pending++;
        p.running = true;
        return p;
    }

    // Wie call(), meldet Fehler aber selbst und lädt danach die Liste neu
    function act(args, okText, done) {
        call(args, function (r) {
            if (r.ok) { if (okText) notify(okText, false); }
            else notify(r.error, true);
            refresh();
            if (done) done(r);
        });
    }

    function setBusy(name, what) {
        var b = Object.assign({}, busy);
        if (what) b[name] = what; else delete b[name];
        busy = b;
    }

    function boxAction(name, what, okText) {
        setBusy(name, what);
        act([what, name], okText, function () { root.setBusy(name, ""); });
    }

    function runJob(title, args, done) {
        if (job && job.running) { notify(I18n.tr("Es läuft schon ein Vorgang"), true); return; }
        job = { title: title, lines: [], step: "", running: true, ok: false, error: "" };
        call(args, function (r) {
            var j = Object.assign({}, root.job);
            j.running = false; j.ok = r.ok; j.error = r.ok ? "" : r.error;
            root.job = j;
            root.refresh();
            root.jobFinished(r.ok);
            if (done) done(r);
        }, function (ev) {
            var j = Object.assign({}, root.job);
            var l = j.lines.slice(-400);   // Log begrenzen
            l.push({ step: ev.event === "step", text: ev.text || "" });
            j.lines = l;
            if (ev.event === "step") j.step = ev.text || "";
            root.job = j;
        });
    }
    function closeJob() { if (job && !job.running) job = null; }

    property bool refreshing: false
    function refresh() {
        if (refreshing) return;
        refreshing = true;
        call(["list"], function (r) {
            root.refreshing = false;
            if (r.ok) { root.boxes = r.data; root.loaded = true; }
            else if (!root.loaded) { root.loaded = true; root.notify(r.error, true); }
        });
        call(["exported"], function (r) { if (r.ok) root.exportedApps = r.data; });
        call(["bins"], function (r) { if (r.ok) root.commands = r.data; });
    }

    function boxByName(name) {
        for (var i = 0; i < boxes.length; i++) if (boxes[i].name === name) return boxes[i];
        return null;
    }

    // Startet eine App aus der Box (losgelöst, die Oberfläche wartet nicht)
    function launch(box, command, terminal) {
        Quickshell.execDetached([core, "run", box].concat(terminal ? ["--terminal"] : []).concat(["--"]).concat(command));
        notify(I18n.tr("Starte %1 in %2 …").arg(command[0]).arg(box), false);
        refreshSoon.restart();
    }
    function openTerminal(box) { act(["terminal", box], ""); }

    // ---------------- Selbst-Update
    // updateInfo: { state: available|current|unknown|unsupported, version, latest_version, commits[] … }
    property var updateInfo: null
    property bool updateChecking: false
    readonly property bool updateAvailable: !!updateInfo && updateInfo.state === "available"
    function checkUpdate(force, done) {
        if (updateChecking) return;
        updateChecking = true;
        call(["update-check"].concat(force ? ["--force"] : []), function (r) {
            root.updateChecking = false;
            if (r.ok) root.updateInfo = r.data;
            if (done) done(r);
        });
    }
    function setUpdateChannel(channel) {
        call(["update-channel", channel], function (r) {
            if (!r.ok) { root.notify(r.error, true); return; }
            root.checkUpdate(true);
        });
    }
    // Das Update selbst läuft im Terminal (install.sh ersetzt die Dateien dieser Oberfläche)
    function startUpdate(done) { act(["self-update", "--terminal"], I18n.tr("Update läuft im Terminalfenster …"), done); }

    Connections {
        target: I18n
        function onLangChanged() { if (root.updateInfo) root.checkUpdate(false); }
    }

    Timer { id: refreshSoon; interval: 1500; onTriggered: root.refresh() }
    Timer {
        interval: 3000; repeat: true; triggeredOnStart: true
        running: root.active
        onTriggered: root.refresh()
    }
    // matugen-Ausgaben und System-Modus: beim Start und alle 30 s, solange ein Fenster offen ist
    // (so werden neu entstandene Dateien und ein Wechsel von hell/dunkel im System erkannt)
    function scanTheme() {
        call(["theme-status", "--quick"], function (r) {
            if (!r.ok) return;
            Theme.systemMode = r.data.system_mode;
            Theme.updateSources(r.data.sources);
        });
    }
    Timer { interval: 30000; repeat: true; running: root.active; onTriggered: root.scanTheme() }
    Component.onCompleted: {
        call(["info"], function (r) { if (r.ok) { root.runtime = r.data.runtime; root.version = r.data.version; } else root.notify(r.error, true); });
        scanTheme();
    }

    function formatBytes(b) {
        if (b === null || b === undefined) return "";
        if (b < 1048576) return Math.round(b / 1024) + " KB";
        if (b < 1073741824) return Math.round(b / 1048576) + " MB";
        return (b / 1073741824).toFixed(1) + " GB";
    }
}
