import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Cartão de status: título, valor e uma cor de estado (ok, aviso, erro, neutro).
Rectangle {
    id: card
    property string title
    property string value
    property string detail
    property string state_: "neutral"
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    readonly property color stateColor: state_ === "ok" ? "#2e9e5b"
                                       : state_ === "warn" ? "#d98c1a"
                                       : state_ === "error" ? "#d64545" : "#7f8c8d"
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.preferredWidth: 1
    implicitHeight: col.implicitHeight + Math.round(32 * s)
    radius: Math.round(12 * s)
    color: Qt.alpha(ApplicationWindow.window ? ApplicationWindow.window.fg : "black", 0.05)
    border.color: Qt.alpha(ApplicationWindow.window ? ApplicationWindow.window.fg : "black", 0.12)

    Rectangle {
        width: Math.round(6 * card.s); radius: width / 2
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: Math.round(12 * card.s) }
        color: card.stateColor
    }
    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                  leftMargin: Math.round(32 * card.s); rightMargin: Math.round(16 * card.s) }
        spacing: Math.round(4 * card.s)
        Label { text: card.title; opacity: 0.7; font.pixelSize: Math.round(15 * card.s) }
        Label { text: card.value; font.bold: true; font.pixelSize: Math.round(22 * card.s)
                Layout.fillWidth: true; wrapMode: Text.Wrap }
        Label { text: card.detail; visible: text.length > 0; opacity: 0.75
                Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Math.round(15 * card.s) }
    }
}
