import QtQuick
import QtQuick.Controls

CheckBox {
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    implicitHeight: Math.round(48 * s)
    Keys.onReturnPressed: if (enabled) toggle()
    Keys.onEnterPressed: if (enabled) toggle()
    FocusRing {}
}
