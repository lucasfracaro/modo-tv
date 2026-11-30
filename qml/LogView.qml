// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls

// Texto longo somente leitura com rolagem.
// ↑/↓ rolam o texto; no topo/fim, passam o foco para o item anterior/seguinte.
ScrollView {
    id: view
    property alias text: area.text
    property bool followEnd: false
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    readonly property Flickable flick: contentItem

    activeFocusOnTab: false
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    function scrollBy(dy) {
        var maxY = Math.max(0, flick.contentHeight - flick.height)
        var before = flick.contentY
        flick.contentY = Math.max(0, Math.min(maxY, flick.contentY + dy))
        return flick.contentY !== before
    }
    onVisibleChanged: if (followEnd && visible) Qt.callLater(scrollToEnd)
    Connections {
        target: view.flick
        function onContentHeightChanged() { if (view.followEnd) Qt.callLater(view.scrollToEnd) }
        function onHeightChanged() { if (view.followEnd) Qt.callLater(view.scrollToEnd) }
    }

    function scrollToEnd() {
        flick.contentY = Math.max(0, flick.contentHeight - flick.height)
    }

    TextArea {
        id: area
        readOnly: true
        activeFocusOnTab: true
        wrapMode: TextEdit.Wrap
        font.family: "monospace"
        font.pixelSize: Math.round(15 * view.s)
        onTextChanged: if (view.followEnd) Qt.callLater(view.scrollToEnd)
        onHeightChanged: if (view.followEnd) Qt.callLater(view.scrollToEnd)

        Keys.onUpPressed: function(event) { event.accepted = view.scrollBy(-area.font.pixelSize * 3) }
        Keys.onDownPressed: function(event) { event.accepted = view.scrollBy(area.font.pixelSize * 3) }
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_PageUp) { view.scrollBy(-view.height * 0.9); event.accepted = true }
            else if (event.key === Qt.Key_PageDown) { view.scrollBy(view.height * 0.9); event.accepted = true }
        }
    }

    Rectangle {
        parent: view
        anchors.fill: parent
        anchors.margins: -5
        radius: 8
        color: "transparent"
        border.width: 4
        border.color: ApplicationWindow.window ? ApplicationWindow.window.accent : "#3daee9"
        visible: area.activeFocus
        z: 100
    }
}
