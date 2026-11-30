import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property var backend
    property bool startFullScreen: false

    // Escala: em tela cheia (TV) cresce com a tela, nunca abaixo de 1.
    // Em janela (monitor/notebook, visto de perto) segue a fonte do sistema
    // (Configurações do Plasma → Fontes): o texto base fica um pouco maior
    // que ela, não cresce ao maximizar e só diminui se a janela for pequena.
    readonly property bool tvLayout: visibility === Window.FullScreen
    readonly property real systemFontPx: Qt.application.font.pixelSize > 0
        ? Qt.application.font.pixelSize
        : Qt.application.font.pointSize * Screen.logicalPixelDensity * 25.4 / 72
    readonly property real desktopScale: Math.max(0.6, Math.min(1.2, systemFontPx * 1.1 / 18))
    readonly property real s: tvLayout ? Math.max(1, Math.min(width / 1280, height / 720))
                                       : desktopScale * Math.max(0.8, Math.min(1, width / 1280))
    readonly property color accent: palette.highlight
    readonly property color fg: palette.windowText
    readonly property var st: backend.status
    readonly property var packages: st.packages || []
    readonly property bool bigscreenInstalled: {
        for (var i = 0; i < packages.length; ++i)
            if (packages[i].name === "plasma-bigscreen") return packages[i].installed
        return false
    }

    width: 1280
    height: 760
    visible: true
    visibility: startFullScreen ? Window.FullScreen : Window.Windowed
    title: "Modo TV"
    font.pixelSize: Math.round(18 * s)

    function pkg(name) {
        for (var i = 0; i < packages.length; ++i)
            if (packages[i].name === name) return packages[i]
        return null
    }
    function shellLabel(v) {
        return v === "tv" ? "Modo TV (Bigscreen)" : v === "desktop" ? "Plasma Desktop" : "Desconhecida"
    }
    function backToMenu() { nav.forceActiveFocus() }
    function openPage(i) {
        nav.currentIndex = i
        pages.children[i].focusFirst()
    }

    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: Math.round(16 * s)
            anchors.rightMargin: Math.round(16 * s)
            spacing: Math.round(16 * s)
            Label {
                text: "📺  Modo TV"
                font.pixelSize: Math.round(24 * s)
                font.bold: true
            }
            Label {
                text: "Agora: " + shellLabel(st.shell)
                opacity: 0.75
            }
            Item { Layout.fillWidth: true }
            Label {
                visible: backend.dryRun
                text: "SIMULAÇÃO — nada será alterado"
                color: "#d98c1a"
                font.bold: true
            }
            BusyIndicator {
                running: backend.busy
                visible: running
                Layout.preferredHeight: Math.round(36 * s)
                Layout.preferredWidth: Math.round(36 * s)
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ------------------------------------------------------------ menu
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: Math.round(300 * s)
            color: Qt.alpha(fg, 0.04)

            ListView {
                id: nav
                objectName: "nav"
                anchors.fill: parent
                anchors.margins: Math.round(12 * s)
                spacing: Math.round(6 * s)
                focus: true
                keyNavigationEnabled: true
                currentIndex: 0
                model: [
                    { title: "Início", icon: "🏠" },
                    { title: "Instalar", icon: "📦" },
                    { title: "Ao ligar o PC", icon: "⏻" },
                    { title: "Atalhos", icon: "🎮" },
                    { title: "Diagnóstico", icon: "🩺" },
                    { title: "Desfazer", icon: "↩" }
                ]
                delegate: ItemDelegate {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: Math.round(60 * s)
                    text: modelData.icon + "   " + modelData.title
                    font.pixelSize: Math.round(20 * s)
                    font.bold: ListView.isCurrentItem
                    highlighted: ListView.isCurrentItem
                    onClicked: win.openPage(index)
                    background: Rectangle {
                        radius: Math.round(10 * s)
                        color: parent.highlighted ? Qt.alpha(win.accent, nav.activeFocus ? 0.35 : 0.18) : "transparent"
                        border.width: parent.highlighted && nav.activeFocus ? 3 : 0
                        border.color: win.accent
                    }
                }
                Keys.onRightPressed: win.openPage(currentIndex)
                Keys.onReturnPressed: win.openPage(currentIndex)
                Keys.onEnterPressed: win.openPage(currentIndex)
            }

            Label {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Math.round(16 * s) }
                wrapMode: Text.Wrap
                opacity: 0.6
                font.pixelSize: Math.round(14 * s)
                text: "Controle: direcional navega · A confirma · B volta"
            }
        }

        // --------------------------------------------------------- páginas
        StackLayout {
            id: pages
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: Math.round(24 * s)
            currentIndex: nav.currentIndex

            // ---------------------------------------------------- Início
            TvPage {
                title: "Início"
                subtitle: bigscreenInstalled
                    ? "Tudo pronto para usar o PC na TV. Escolha uma ação abaixo."
                    : "O Plasma Bigscreen ainda não está instalado. Comece pela página Instalar."
                onBackToMenu: win.backToMenu()

                GridLayout {
                    Layout.fillWidth: true
                    columns: win.width > 1100 ? 3 : 2
                    columnSpacing: Math.round(16 * s)
                    rowSpacing: Math.round(16 * s)

                    InfoCard {
                        title: "Plasma Bigscreen"
                        value: bigscreenInstalled ? "Instalado" : "Não instalado"
                        detail: bigscreenInstalled ? ("versão " + pkg("plasma-bigscreen").version) : "Necessário para o modo TV"
                        state_: bigscreenInstalled ? "ok" : "error"
                    }
                    InfoCard {
                        title: "Interface agora"
                        value: shellLabel(st.shell)
                        detail: st.plasma ? ("Plasma " + st.plasma) : ""
                        state_: st.shell === "nenhum" ? "warn" : "ok"
                    }
                    InfoCard {
                        title: "Sessão gráfica"
                        value: st.session && st.session.type ? st.session.type : "?"
                        detail: st.session && st.session.type === "wayland" ? "Compatível" : "O modo TV precisa de Wayland"
                        state_: st.session && st.session.type === "wayland" ? "ok" : "warn"
                    }
                    InfoCard {
                        readonly property var pads: st.controllers || []
                        title: "Controles"
                        value: pads.length === 0 ? "Nenhum detectado" : (pads.length + (pads.length > 1 ? " conectados" : " conectado"))
                        detail: pads.length ? pads.join(", ") : "Ligue o controle por USB ou Bluetooth"
                        state_: pads.length ? "ok" : "warn"
                    }
                    InfoCard {
                        title: "Ao ligar o PC"
                        value: backend.bootModes[st.boot_mode || "desktop"] || ""
                        state_: "neutral"
                    }
                    InfoCard {
                        title: "Login"
                        value: st.dm || "não detectado"
                        detail: st.dm_supported ? "Login automático disponível" : "Login automático indisponível"
                        state_: st.dm_supported ? "ok" : "warn"
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: Math.round(16 * s)
                    TvButton {
                        text: "📺  Entrar no Modo TV agora"
                        enabled: bigscreenInstalled && st.shell !== "tv" && !backend.busy
                        onClicked: backend.switchTo("tv")
                    }
                    TvButton {
                        text: "🖥  Voltar ao Desktop"
                        enabled: st.shell === "tv" && !backend.busy
                        onClicked: backend.switchTo("desktop")
                    }
                    TvButton {
                        text: "⟳  Atualizar"
                        enabled: !backend.busy
                        onClicked: backend.refresh()
                    }
                }
                TvCheck {
                    text: "Modo simulação (mostrar o que seria feito, sem alterar nada)"
                    checked: backend.dryRun
                    onToggled: backend.dryRun = checked
                }
            }

            // -------------------------------------------------- Instalar
            TvPage {
                id: installPage
                title: "Instalar"
                subtitle: "Pacotes dos repositórios oficiais. A instalação pede sua senha e não atualiza o resto do sistema."
                onBackToMenu: win.backToMenu()

                Repeater {
                    id: pkgRepeater
                    model: win.packages
                    delegate: RowLayout {
                        required property var modelData
                        property alias checked: box.checked
                        readonly property string name: modelData.name
                        Layout.fillWidth: true
                        spacing: Math.round(16 * s)
                        TvCheck {
                            id: box
                            text: modelData.label + (modelData.required ? "  (obrigatório)" : "")
                            enabled: !modelData.installed && modelData.available
                            checked: !modelData.installed && modelData.required
                            Layout.preferredWidth: Math.round(420 * s)
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            opacity: 0.8
                            text: modelData.description
                        }
                        Label {
                            font.bold: true
                            color: modelData.installed ? "#2e9e5b" : (modelData.available ? win.fg : "#d64545")
                            text: modelData.installed ? ("✓ " + modelData.version)
                                  : (modelData.available ? "disponível" : "não encontrado")
                        }
                    }
                }
                TvButton {
                    text: "📦  Instalar selecionados"
                    enabled: !backend.busy
                    onClicked: {
                        var names = []
                        for (var i = 0; i < pkgRepeater.count; ++i) {
                            var row = pkgRepeater.itemAt(i)
                            if (row && row.checked) names.push(row.name)
                        }
                        backend.installPackages(names)
                    }
                }
                LogView {
                    visible: backend.log.length > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.round(240 * s)
                    followEnd: true
                    text: backend.log
                }
            }

            // --------------------------------------------- Ao ligar o PC
            TvPage {
                title: "Ao ligar o PC"
                subtitle: "Escolha como o computador entra ao ser ligado. Login automático significa que quem ligar o PC entra na sua conta sem senha."
                onBackToMenu: win.backToMenu()

                ButtonGroup { id: bootGroup }

                Repeater {
                    model: [
                        { key: "desktop", text: "Desktop normal",
                          help: "O PC liga como hoje. Você entra no modo TV pelo atalho ou pela página Início." },
                        { key: "tv-session", text: "Direto na TV (sessão Bigscreen)",
                          help: "Liga direto na interface de TV. É a opção mais estável. Para ir ao Desktop, use o atalho \"Voltar ao Desktop\"." },
                        { key: "desktop+tv", text: "Desktop + abrir a TV em seguida (estilo Steam Deck)",
                          help: "Entra no Desktop e troca para a TV logo depois, na mesma sessão. Os apps continuam abertos quando você troca." }
                    ]
                    delegate: ColumnLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 0
                        TvRadio {
                            text: modelData.text
                            ButtonGroup.group: bootGroup
                            property string key: modelData.key
                            checked: (st.boot_mode || "desktop") === modelData.key
                            enabled: modelData.key === "desktop" || st.dm_supported === true
                        }
                        Label {
                            text: modelData.help
                            wrapMode: Text.Wrap
                            opacity: 0.75
                            Layout.fillWidth: true
                            Layout.leftMargin: Math.round(44 * s)
                        }
                    }
                }

                Label {
                    readonly property var others: st.autologin_others || []
                    visible: others.length > 0
                    color: "#d98c1a"
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    text: {
                        var t = "Atenção: outro arquivo já define login automático e pode ter prioridade:"
                        for (var i = 0; i < others.length; ++i)
                            t += "\n• " + others[i].file + " → " + (others[i].session || "(sem sessão)")
                        return t + "\nO Modo TV pode comentar essa seção (as linhas ficam marcadas e dá para desfazer)."
                    }
                }
                TvButton {
                    visible: (st.autologin_others || []).length > 0
                    text: "🔧  Desativar o login automático desses arquivos"
                    enabled: !backend.busy && st.dm_supported === true
                    onClicked: backend.disableOtherAutologin()
                }
                Label {
                    visible: st.dm_supported === false
                    color: "#d98c1a"
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    text: "Gerenciador de login \"" + (st.dm || "nenhum") + "\" não suportado. Funciona com SDDM e Plasma Login Manager."
                }
                TvButton {
                    text: "✔  Aplicar"
                    enabled: !backend.busy && bootGroup.checkedButton !== null
                    onClicked: backend.setBootMode(bootGroup.checkedButton.key)
                }
            }

            // --------------------------------------------------- Atalhos
            TvPage {
                title: "Atalhos"
                subtitle: "Cria ícones que aparecem na tela inicial do Bigscreen e no menu do Desktop. Só mexe em arquivos criados pelo Modo TV."
                onBackToMenu: win.backToMenu()

                Repeater {
                    id: launcherRepeater
                    model: [
                        { key: "steam", text: "Steam (Big Picture)", help: "Abre a Steam em modo TV dentro do Bigscreen." },
                        { key: "desktop", text: "Voltar ao Desktop", help: "Sai do modo TV usando só o controle." },
                        { key: "tv", text: "Entrar no Modo TV", help: "Aparece no menu do Desktop para trocar para a TV." }
                    ]
                    delegate: ColumnLayout {
                        required property var modelData
                        property alias checked: lbox.checked
                        readonly property string key: modelData.key
                        Layout.fillWidth: true
                        spacing: 0
                        TvCheck {
                            id: lbox
                            text: modelData.text + ((st.launchers || []).indexOf(modelData.key) >= 0 ? "  ✓ criado" : "")
                            checked: true
                        }
                        Label {
                            text: modelData.help
                            opacity: 0.75
                            wrapMode: Text.Wrap
                            Layout.fillWidth: true
                            Layout.leftMargin: Math.round(44 * s)
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Math.round(16 * s)
                    TvButton {
                        text: "➕  Criar / atualizar atalhos"
                        enabled: !backend.busy
                        onClicked: {
                            var keys = []
                            for (var i = 0; i < launcherRepeater.count; ++i) {
                                var row = launcherRepeater.itemAt(i)
                                if (row && row.checked) keys.push(row.key)
                            }
                            backend.createLaunchers(keys)
                        }
                    }
                    TvButton {
                        text: "🗑  Remover atalhos"
                        enabled: !backend.busy && (st.launchers || []).length > 0
                        onClicked: backend.removeLaunchers()
                    }
                }

                Label { text: "Botões do controle no Bigscreen"; font.bold: true; font.pixelSize: Math.round(22 * s) }
                GridLayout {
                    columns: 2
                    columnSpacing: Math.round(24 * s)
                    rowSpacing: Math.round(6 * s)
                    Repeater {
                        model: [
                            ["A", "Confirmar (Enter)"], ["B", "Voltar (Esc)"],
                            ["Direcional / analógico esquerdo", "Navegar"],
                            ["Analógico direito", "Mover o mouse"],
                            ["Guide (botão central)", "Menu lateral do Bigscreen"],
                            ["Start", "Tecla Games"]
                        ]
                        delegate: Label {
                            required property var modelData
                            required property int index
                            text: "<b>" + modelData[0] + "</b> — " + modelData[1]
                            textFormat: Text.StyledText
                        }
                    }
                }
            }

            // ----------------------------------------------- Diagnóstico
            TvPage {
                title: "Diagnóstico"
                subtitle: "Gera um relatório com versões, sessão, controles e arquivos do Modo TV. Não inclui senhas nem arquivos pessoais; revise antes de compartilhar."
                onBackToMenu: win.backToMenu()

                Flow {
                    Layout.fillWidth: true
                    spacing: Math.round(16 * s)
                    TvButton { text: "🩺  Gerar relatório"; onClicked: backend.makeReport() }
                    TvButton {
                        text: "📋  Copiar relatório"
                        enabled: backend.report.length > 0
                        onClicked: backend.copyText(backend.report)
                    }
                }
                LogView {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.round(320 * s)
                    text: backend.report || "Nenhum relatório ainda."
                }
                Label { text: "Registro de atividades"; font.bold: true; font.pixelSize: Math.round(22 * s) }
                LogView {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.round(260 * s)
                    followEnd: true
                    text: backend.log || "Nada por enquanto."
                }
            }

            // -------------------------------------------------- Desfazer
            TvPage {
                title: "Desfazer"
                subtitle: "Remove os atalhos, o autostart e o login automático criados pelo Modo TV, e reativa o login automático de outros arquivos que ele tiver desativado. Pacotes instalados ficam no sistema (remova pelo gerenciador de pacotes se quiser)."
                onBackToMenu: win.backToMenu()

                TvButton {
                    id: undoButton
                    property bool armed: false
                    text: armed ? "⚠  Confirmar: desfazer tudo" : "↩  Desfazer tudo"
                    enabled: !backend.busy
                    onClicked: {
                        if (!armed) { armed = true; disarm.restart(); return }
                        armed = false
                        backend.undoAll()
                    }
                    Timer { id: disarm; interval: 6000; onTriggered: undoButton.armed = false }
                }
            }
        }
    }

    // ------------------------------------------------------------ avisos
    Rectangle {
        id: toast
        property bool error: false
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.round(24 * s)
        width: Math.min(parent.width - 64, toastText.implicitWidth + Math.round(48 * s))
        height: toastText.implicitHeight + Math.round(24 * s)
        radius: Math.round(12 * s)
        color: error ? "#d64545" : "#2e9e5b"
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Label {
            id: toastText
            anchors.centerIn: parent
            width: Math.min(implicitWidth, toast.parent.width - 112)
            wrapMode: Text.Wrap
            color: "white"
            font.bold: true
        }
        Timer { id: toastTimer; interval: 4500; onTriggered: toast.opacity = 0 }
    }

    Connections {
        target: backend
        function onMessage(text, isError) {
            if (!text) return
            toastText.text = text
            toast.error = isError
            toast.opacity = 1
            toastTimer.restart()
        }
    }
}
