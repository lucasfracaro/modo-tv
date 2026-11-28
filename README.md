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
git clone <seu-repo> modo-tv && cd modo-tv
bash install.sh --simular   # opcional: só mostra o que faria
bash install.sh
```

Funciona igual se o seu shell for o Fish: o instalador sempre roda em Bash.
Se o `~/.local/bin` não estiver no PATH, rode `fish_add_path ~/.local/bin` no Fish.

Requisitos: Plasma 6.7 ou mais novo em Wayland, `python3`, `pyside6` (o instalador oferece instalar)
e `polkit` (`pkexec`, que já vem com o Plasma).

Para testar sem instalar: `python3 run.py`.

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
- **Voltar ao Desktop:** `plasmashell --replace -p org.kde.plasma.desktop`.
- Os processos são iniciados com `systemd-run --user`, para não morrerem junto com a janela.
- Um `flock` em `$XDG_RUNTIME_DIR` impede duas trocas ao mesmo tempo.
- A troca só é dada como confirmada quando o processo `plasmashell` certo aparece.
  Se a entrada no modo TV falhar, o app tenta restaurar o Desktop.

## Segurança e reversibilidade

- O app roda como usuário normal. Só duas coisas pedem senha (pelo `pkexec`): instalar pacotes
  e ligar ou desligar o login automático.
- O helper administrativo (`helper/modotv-root-helper`) aceita só uma lista fixa de pacotes,
  valida usuário e sessão, nunca roda `pacman -Sy` (atualização parcial) e só escreve o próprio
  arquivo: `/etc/sddm.conf.d/zz-modo-tv.conf` ou `/etc/plasmalogin.conf.d/zz-modo-tv.conf`.
- Os arquivos do usuário criados pelo app têm a marca `X-ModoTV=true`. O app nunca sobrescreve
  nem apaga um arquivo sem essa marca.
- `bash uninstall.sh` remove o app, os atalhos, o autostart e o login automático.
  Os pacotes ficam no sistema.

Atenção: com login automático, qualquer pessoa que ligar o PC entra na sua conta.

## Limitações conhecidas (valide na sua máquina)

- Este app ainda não foi testado num CachyOS real. Os testes rodaram com um status simulado.
- Nos testes iniciais houve relatos de problema com o `saved-env` do `swap-session`.
  Se a troca falhar, gere o diagnóstico e tente a opção "Direto na TV (sessão Bigscreen)",
  que é a mais estável.
- O login automático suporta SDDM e Plasma Login Manager. Se `/etc/sddm.conf` tiver uma seção
  `[Autologin]`, ela pode ter prioridade; a página "Ao ligar o PC" avisa quando encontra isso.
- Em jogos que leem o controle direto (Steam), use a "suspensão de entrada" do Bigscreen para não
  haver comandos duplicados.
- Ainda não confirmamos se os atalhos aparecem na tela inicial do Bigscreen ou só na busca.

## Desenvolvimento

```bash
python3 -m pytest tests/                                  # testes da lógica (sem Qt)
QT_QPA_PLATFORM=offscreen python3 tests/render_pages.py   # captura de todas as páginas
shellcheck install.sh uninstall.sh helper/modotv-root-helper
```

Estrutura: `modotv/system.py` (detecção e ações, sem Qt), `modotv/backend.py` (ponte com o QML),
`qml/` (interface), `helper/` (ações de root), `tests/`.

Licença: escolha antes de publicar (sugestão: GPL-3.0, compatível com o ecossistema KDE).
