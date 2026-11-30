import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Página rolável navegável por setas: ↑/↓ movem o foco, ←/Esc voltam ao menu.
ScrollView {
    id: page
    property string title
    property string subtitle
    default property alias content: body.data
    readonly property real s: ApplicationWindow.window ? ApplicationWindow.window.s : 1
    signal backToMenu()

    contentWidth: availableWidth
    contentHeight: body.implicitHeight + Math.round(24 * s)
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    // Barra sempre visível quando há mais conteúdo (o Breeze a esconde até rolar).
    ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
    clip: true

    function isInside(item) {
        for (var it = item; it; it = it.parent)
            if (it === page) return true
        return false
    }
    function focusables() {
        var list = []
        var start = body.nextItemInFocusChain(true)
        var it = start
        for (var guard = 0; it && guard < 500; ++guard) {
            if (isInside(it) && it.visible && it.enabled && list.indexOf(it) < 0) list.push(it)
            it = it.nextItemInFocusChain(true)
            if (it === start) break
        }
        return list
    }
    function focusFirst() {
        var items = focusables()
        if (items.length > 0) items[0].forceActiveFocus(Qt.TabFocusReason)
        else page.backToMenu()
    }
    function move(step) {
        var items = focusables()
        if (items.length === 0) return
        var cur = ApplicationWindow.window.activeFocusItem
        var i = -1
        for (var k = 0; k < items.length; ++k)
            if (items[k] === cur || isChildOf(cur, items[k])) { i = k; break }
        var next = Math.max(0, Math.min(items.length - 1, i + step))
        items[next].forceActiveFocus(step > 0 ? Qt.TabFocusReason : Qt.BacktabFocusReason)
    }
    function isChildOf(item, ancestor) {
        for (var it = item; it; it = it.parent) if (it === ancestor) return true
        return false
    }
    function ensureVisible(item) {
        if (!item || !isInside(item)) return
        var flick = page.contentItem
        var p = item.mapToItem(flick.contentItem, 0, 0)
        var margin = 24 * s
        if (p.y - margin < flick.contentY)
            flick.contentY = Math.max(0, p.y - margin)
        else if (p.y + item.height + margin > flick.contentY + flick.height)
            flick.contentY = Math.min(flick.contentHeight - flick.height, p.y + item.height + margin - flick.height)
    }

    Keys.onUpPressed: move(-1)
    Keys.onDownPressed: move(1)
    Keys.onLeftPressed: page.backToMenu()
    Keys.onEscapePressed: page.backToMenu()
    Keys.onBackPressed: page.backToMenu()

    Connections {
        target: ApplicationWindow.window
        function onActiveFocusItemChanged() { page.ensureVisible(ApplicationWindow.window.activeFocusItem) }
    }

    ColumnLayout {
        id: body
        width: page.availableWidth - Math.round(16 * page.s)
        x: Math.round(8 * page.s)
        spacing: Math.round(16 * page.s)

        Item { implicitHeight: Math.round(8 * page.s) }
        Label {
            text: page.title
            font.pixelSize: Math.round(34 * page.s)
            font.bold: true
        }
        Label {
            text: page.subtitle
            visible: text.length > 0
            opacity: 0.75
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }
}
