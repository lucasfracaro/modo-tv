import QtQuick
import QtQuick.Controls

// Contorno bem visível de foco, para enxergar de longe na TV.
Rectangle {
    anchors.fill: parent
    anchors.margins: -5
    radius: 8
    color: "transparent"
    border.width: 4
    border.color: ApplicationWindow.window ? ApplicationWindow.window.accent : "#3daee9"
    visible: parent.activeFocus
    z: 100
}
