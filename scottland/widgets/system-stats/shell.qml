import QtQuick

WidgetWindow {
    id: root
    title: "Scottland widget: System Stats"
    rowGap: 4
    readonly property real fontSize: 18 * textScale

    readonly property bool cpuAvailable: typeof reading.cpu === "number"
        && Number.isInteger(reading.cpu) && reading.cpu >= 0 && reading.cpu <= 100
    readonly property bool memoryAvailable: typeof reading.memory === "number"
        && Number.isInteger(reading.memory) && reading.memory >= 0 && reading.memory <= 100
    readonly property string cpuText: cpuAvailable ? `CPU ${reading.cpu}%` : "CPU unavailable"
    readonly property string memoryText: memoryAvailable ? `Mem ${reading.memory}%` : "Mem unavailable"

    TextMetrics { id: cpuMetrics; text: root.cpuText; font.family: root.fontFamily; font.pixelSize: root.fontSize }
    TextMetrics { id: memoryMetrics; text: root.memoryText; font.family: root.fontFamily; font.pixelSize: root.fontSize }

    implicitWidth: Math.max(184, Math.ceil(Math.max(cpuMetrics.advanceWidth, memoryMetrics.advanceWidth)) + 2 * padding)
    implicitHeight: Math.max(96, Math.ceil(2 * fontSize + rowGap + 2 * padding))

    rows: [
        Text {
            text: root.cpuText
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: root.fontSize
            font.weight: Font.DemiBold
        },

        Text {
            text: root.memoryText
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: root.fontSize
            font.weight: Font.DemiBold
        }
    ]
}
