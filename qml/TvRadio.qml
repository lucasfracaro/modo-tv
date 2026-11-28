import QtQuick
import QtQuick.Controls

RadioButton {
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    implicitHeight: Math.round(48 * s)
    font.bold: true
    Keys.onReturnPressed: if (enabled) checked = true
    Keys.onEnterPressed: if (enabled) checked = true
    FocusRing {}
}
