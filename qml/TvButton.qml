import QtQuick
import QtQuick.Controls

Button {
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    implicitHeight: Math.round(56 * s)
    leftPadding: Math.round(24 * s)
    rightPadding: Math.round(24 * s)
    font.bold: true
    Keys.onReturnPressed: if (enabled) clicked()
    Keys.onEnterPressed: if (enabled) clicked()
    FocusRing {}
}
