import QtQuick
import Quickshell

WidgetWindow {
    id: root
    title: "Scottland widget: Weather"
    rowGap: 6
    readonly property color muted: palette.muted || "#97a3ab"
    readonly property real iconSize: 48 * textScale
    readonly property real fontSize: 20 * textScale
    readonly property real updatedSize: 13 * textScale

    readonly property string status: typeof reading.status === "string" ? reading.status : "unavailable"
    readonly property string iconName: typeof reading.icon === "string" ? reading.icon : ""
    readonly property string temperature: typeof reading.temperature === "string" ? reading.temperature : ""
    readonly property string updated: typeof reading.updated === "string" ? reading.updated : ""
    readonly property bool showingReading: (status === "current" || status === "stale")
        && iconName.length > 0 && temperature.length > 0
        && (status !== "stale" || updated.length > 0)
    readonly property bool stale: showingReading && status === "stale"
    readonly property string message: status === "no-location" ? "No location" : "Weather unavailable"
    readonly property string iconSource: iconName ? Quickshell.iconPath(iconName, true) : ""
    readonly property string updatedTime: {
        const date = new Date(updated)
        return isNaN(date.getTime()) ? updated : Qt.formatTime(date, "h:mm AP")
    }

    TextMetrics {
        id: temperatureMetrics
        text: root.temperature
        font.family: root.fontFamily
        font.pixelSize: root.fontSize
        font.weight: Font.DemiBold
    }
    TextMetrics {
        id: updatedMetrics
        text: "Updated " + root.updatedTime
        font.family: root.fontFamily
        font.pixelSize: root.updatedSize
    }
    TextMetrics {
        id: messageMetrics
        text: root.message
        font.family: root.fontFamily
        font.pixelSize: root.fontSize
        font.weight: Font.DemiBold
    }

    implicitWidth: Math.max(188, Math.ceil(2 * padding + Math.max(
        showingReading ? iconSize + rowGap + temperatureMetrics.advanceWidth : messageMetrics.advanceWidth,
        stale ? updatedMetrics.advanceWidth : 0)))
    implicitHeight: Math.max(82, Math.ceil(2 * padding + (showingReading ? iconSize : fontSize)
        + (stale ? rowGap + updatedSize : 0)))

    rows: [
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: root.rowGap
            visible: root.showingReading

            Image {
                width: root.iconSize
                height: root.iconSize
                source: root.iconSource
                sourceSize: Qt.size(width, height)
                fillMode: Image.PreserveAspectFit
                asynchronous: true
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: root.temperature
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: root.fontSize
                font.weight: Font.DemiBold
            }
        },

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: root.stale
            text: "Updated " + root.updatedTime
            color: root.muted
            font.family: root.fontFamily
            font.pixelSize: root.updatedSize
        },

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !root.showingReading
            text: root.message
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: root.fontSize
            font.weight: Font.DemiBold
        }
    ]
}
