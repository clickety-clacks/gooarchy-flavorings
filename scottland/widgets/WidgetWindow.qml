import QtQuick
import Quickshell
import Quickshell.Io

FloatingWindow {
    id: root
    color: "transparent"

    property var reading: ({})
    property var palette: ({})
    readonly property color background: palette.background || "#2e3440"
    readonly property color foreground: palette.foreground || "#d8dee9"
    readonly property string fontFamily: palette.font_family || Qt.application.font.family
    readonly property real textScale: Math.max(0.5, Math.min(3, Number(palette.text_scale) || 1))
    readonly property real padding: 18
    required property real rowGap
    property alias rows: layout.data

    minimumSize: Qt.size(implicitWidth, implicitHeight)
    maximumSize: Qt.size(implicitWidth, implicitHeight)

    FileView {
        path: Quickshell.env("SCOTTLAND_PALETTE") || ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try { root.palette = JSON.parse(text()) }
            catch (_error) { root.palette = ({}) }
        }
    }

    Process {
        id: dataReader
        command: ["python3", Quickshell.shellRoot + "/data.py"]
        running: true
        stdout: SplitParser {
            onRead: data => {
                try {
                    const value = JSON.parse(data)
                    root.reading = value && typeof value === "object" && !Array.isArray(value) ? value : ({})
                } catch (_error) {
                    root.reading = ({})
                }
            }
        }
    }

    Process {
        id: openWindow
        command: ["busctl", "--user", "call", "org.scottland.Widgets",
            "/org/scottland/widget/" + (Quickshell.env("SCOTTLAND_WIDGET_ID") || ""),
            "org.scottland.Widget", "Open"]
    }

    Rectangle {
        anchors.fill: parent
        radius: 16
        color: root.background

        Column {
            id: layout
            anchors.centerIn: parent
            spacing: root.rowGap
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: openWindow.running = true
        }
    }

    Connections {
        target: Quickshell
        function onLastWindowClosed() {
            dataReader.running = false
            Qt.quit()
        }
    }
}
