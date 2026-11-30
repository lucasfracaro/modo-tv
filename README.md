# Modo TV

App gráfico para usar o KDE Plasma na TV só com controle, no estilo Steam Deck / Steam Machine.
Ele instala e configura o **Plasma Bigscreen** (a interface de TV oficial do KDE desde o Plasma 6.7)
no CachyOS/Arch e troca entre o modo TV e o Desktop.

A própria janela funciona com controle: direcional navega, **A** confirma e **B** volta.
Isso funciona porque o tradutor de controle do Bigscreen (`plasma-bigscreen-inputhandler`)
transforma os botões em teclas.

## O que ele faz

| Página | Função |
|---|---|
| Início | Mostra o estado (Bigscreen, sessão, controles, login) e troca para TV/Desktop na hora |
| Instalar | Instala `plasma-bigscreen`, `kdeconnect`, `steam`, `plasma-keyboard` e `libcec` dos repositórios oficiais |
| Ao ligar o PC | Desktop normal · direto na sessão Bigscreen · Desktop e depois a TV automaticamente (estilo Steam Deck) |
| Atalhos | Cria "Steam (Big Picture)", "Voltar ao Desktop" e "Entrar no Modo TV" no menu de apps |
| Diagnóstico | Relatório em Markdown com versões, sessão, controles e arquivos criados |
| Desfazer | Remove tudo o que o app criou |

O **modo simulação** (caixa na página Início, ou `modo-tv --simular`) mostra cada passo sem alterar nada.

## Instalação

```bash
git clone https://github.com/lucasfracaro/modo-tv && cd modo-tv
bash install.sh --simular   # opcional: só mostra o que faria
bash install.sh
```

Funciona igual se o seu shell for o Fish: o instalador sempre roda em Bash.
Se o `~/.local/bin` não estiver no PATH, rode `fish_add_path ~/.local/bin` no Fish.

Requisitos: Plasma 6.7 ou mais novo em Wayland, `python3`, `pyside6` (o instalador oferece instalar)
e `polkit` (`pkexec`, que já vem com o Plasma).

Para testar sem instalar: `python3 run.py`.

### Como pacote (para todos os usuários)

Há um PKGBUILD em `packaging/arch/` que instala o app em `/usr/share/modo-tv`, com o comando
`/usr/bin/modo-tv`:

```bash
cd packaging/arch && makepkg -si
```

Use um jeito ou o outro: se já instalou com o `install.sh`, rode `bash uninstall.sh` antes.

## Linha de comando

```bash
modo-tv                         # interface gráfica
modo-tv --simular               # interface sem alterar nada
modo-tv --tela-cheia
modo-tv --trocar tv|desktop|alternar
modo-tv --diagnostico
```

Os atalhos e o autostart chamam o mesmo programa com `--trocar`.

## Como a troca funciona

- **Entrar no modo TV:** usa o `plasma-bigscreen-swap-session` do pacote oficial. Se ele não existir,
  usa `plasmashell --replace -p <shell do Bigscreen>`.
- **Voltar ao Desktop:** encerra o tradutor de controle (`plasma-bigscreen-inputhandler`) e roda
  `plasmashell --replace -p org.kde.plasma.desktop`.
- Os processos são iniciados com `systemd-run --user --scope`, para não morrerem junto com a
  janela. Tem que ser um *scope*: o `swap-session` abre o `plasmashell` em segundo plano e sai,
  e num serviço comum o systemd mataria esse `plasmashell` junto com ele.
- Nos dois sentidos, o app tira do ambiente as variáveis do Bigscreen (`PLASMA_DEFAULT_SHELL`,
  `PLASMA_PLATFORM`, `QT_FILE_SELECTORS`...). Sem isso, quem volta de dentro do modo TV abriria
  o Desktop com configurações de TV.
- Um `flock` em `$XDG_RUNTIME_DIR` impede duas trocas ao mesmo tempo.
- A troca só é dada como confirmada quando o `plasmashell` certo aparece: pelo `-p` da linha de
  comando ou, sem ele, pela variável `PLASMA_DEFAULT_SHELL` do processo (é assim que o
  `swap-session` abre a TV). O app espera até 30 s, porque na primeira troca o Bigscreen aplica
  as configurações antes de abrir. Se a entrada no modo TV falhar, o app restaura o Desktop.

## Segurança e reversibilidade

- O app roda como usuário normal. Só três coisas pedem senha (pelo `pkexec`): instalar pacotes,
  ligar ou desligar o login automático e desativar o login automático de outros arquivos.
- O helper administrativo (`helper/modotv-root-helper`) aceita só uma lista fixa de pacotes,
  valida usuário e sessão e nunca roda `pacman -Sy` (atualização parcial). Ele escreve o próprio
  arquivo (`/etc/sddm.conf.d/zz-modo-tv.conf` ou `/etc/plasmalogin.conf.d/zz-modo-tv.conf`) e,
  se você pedir, comenta a seção `[Autologin]` de `/etc/sddm.conf` (ou de um `.conf` da pasta
  `.conf.d`), marcando as linhas com `#modo-tv# ` para poder desfazer.
- Os arquivos do usuário criados pelo app têm a marca `X-ModoTV=true`. O app nunca sobrescreve
  nem apaga um arquivo sem essa marca.
- `bash uninstall.sh` remove o app, os atalhos, o autostart e o login automático, e reativa o
  login automático de outros arquivos que o app tenha desativado. Os pacotes ficam no sistema.

Atenção: com login automático, qualquer pessoa que ligar o PC entra na sua conta.

## Limitações conhecidas (valide na sua máquina)

- Testado num notebook com CachyOS e Plasma 6.8.3 (Wayland, SDDM): a troca para o modo TV
  funciona. A volta ao Desktop e o boot direto na TV ainda precisam ser confirmados na prática.
- Se a troca falhar, gere o diagnóstico (o registro das trocas fica em
  `~/.local/state/modo-tv/logs/modo-tv.log`) e tente a opção "Direto na TV (sessão Bigscreen)", que é a mais estável.
- Depois de atualizar o app, feche a janela dele por completo e abra de novo: a janela aberta
  continua com o código antigo na memória.
- O login automático suporta SDDM e Plasma Login Manager. Se `/etc/sddm.conf` tiver uma seção
  `[Autologin]`, ela tem prioridade sobre a do Modo TV; a página "Ao ligar o PC" avisa e oferece
  desativá-la.
- Em jogos que leem o controle direto (Steam), use a "suspensão de entrada" do Bigscreen para não
  haver comandos duplicados.
- Ainda não confirmamos se os atalhos aparecem na tela inicial do Bigscreen ou só na busca.

## Desenvolvimento

```bash
python3 -m pytest tests/                                  # testes da lógica (sem Qt)
QT_QPA_PLATFORM=offscreen python3 tests/render_pages.py /tmp/capturas 1920x1010 900x500
shellcheck install.sh uninstall.sh helper/modotv-root-helper
```

O `render_pages.py` captura todas as páginas nos tamanhos pedidos e sai com erro se o QML emitir
avisos. O GitHub Actions (`.github/workflows/ci.yml`) roda os três comandos num contêiner Arch a
cada push.

Estrutura: `modotv/system.py` (detecção e ações, sem Qt), `modotv/backend.py` (ponte com o QML),
`qml/` (interface), `helper/` (ações de root), `tests/`.

## Licença

GPL-3.0-or-later. Veja o arquivo [LICENSE](LICENSE).
