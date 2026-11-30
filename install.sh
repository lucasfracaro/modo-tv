#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Instala o Modo TV para o usuário atual (sem root, exceto para o PySide6 se faltar).
#
#   bash install.sh            instala ou atualiza
#   bash install.sh --simular  mostra o que faria, sem alterar nada
#
# Funciona a partir do Fish também: os scripts sempre rodam em Bash.

set -euo pipefail

SIMULAR=0
for arg in "$@"; do
  case "$arg" in
    --simular|--dry-run) SIMULAR=1 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) printf 'opção desconhecida: %s\n' "$arg" >&2; exit 2 ;;
  esac
done

[[ $EUID -ne 0 ]] || { echo "Rode como usuário normal, não como root." >&2; exit 1; }

SRC=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
[[ $DATA_HOME == /* ]] || DATA_HOME=$HOME/.local/share
APP_DIR=$DATA_HOME/modo-tv
BIN_DIR=$HOME/.local/bin
WRAPPER=$BIN_DIR/modo-tv
DESKTOP_FILE=$DATA_HOME/applications/modo-tv.desktop

say() { printf '• %s\n' "$*"; }
do_cmd() {
  if ((SIMULAR)); then
    printf '  [simulação] %s\n' "$*"
  else
    "$@"
  fi
}

# Escapa um caminho para o campo Exec de um arquivo .desktop.
desktop_quote() {
  local q=$1
  q=${q//\\/\\\\}
  q=${q//\"/\\\"}
  q=${q//\`/\\\`}
  q=${q//\$/\\\$}
  q="\"$q\""
  printf '%s' "${q//\\/\\\\}"
}

# --------------------------------------------------------------- requisitos
say "Verificando requisitos"
command -v python3 >/dev/null || { echo "python3 não encontrado." >&2; exit 1; }
command -v pkexec >/dev/null || echo "  aviso: pkexec não encontrado; instalar pacotes e login automático não vão funcionar."
command -v pacman >/dev/null || echo "  aviso: pacman não encontrado; este projeto foi feito para CachyOS/Arch."
if [[ ${XDG_SESSION_TYPE:-} != wayland ]]; then
  echo "  aviso: a sessão atual não é Wayland (${XDG_SESSION_TYPE:-desconhecida})."
fi

if ! python3 -c 'import PySide6' 2>/dev/null; then
  echo "  O PySide6 (Qt para Python) não está instalado."
  if ((SIMULAR)); then
    echo "  [simulação] sudo pacman -S --needed pyside6"
  else
    read -r -p "  Instalar agora com 'sudo pacman -S --needed pyside6'? [s/N] " resp
    if [[ $resp =~ ^[sSyY]$ ]]; then
      sudo pacman -S --needed pyside6
    else
      echo "Instale o pacote pyside6 e rode este script de novo." >&2
      exit 1
    fi
  fi
fi

# ------------------------------------------------------------------ arquivos
# Não sobrescreve arquivos com o mesmo nome que não foram criados por nós.
if [[ -e $WRAPPER ]] && ! grep -q 'Criado pelo instalador do Modo TV' "$WRAPPER"; then
  echo "$WRAPPER já existe e não é do Modo TV; abortando." >&2; exit 1
fi
if [[ -e $DESKTOP_FILE ]] && ! grep -q '^X-ModoTV=true' "$DESKTOP_FILE"; then
  echo "$DESKTOP_FILE já existe e não é do Modo TV; abortando." >&2; exit 1
fi

say "Copiando o aplicativo para $APP_DIR"
do_cmd mkdir -p "$APP_DIR" "$BIN_DIR" "$(dirname "$DESKTOP_FILE")"
for part in modotv qml helper run.py; do
  do_cmd rm -rf "${APP_DIR:?}/$part"
  do_cmd cp -r "$SRC/$part" "$APP_DIR/$part"
done
do_cmd find "$APP_DIR" -name '__pycache__' -prune -exec rm -rf {} +
do_cmd chmod 0755 "$APP_DIR/helper/modotv-root-helper"

say "Criando o comando $WRAPPER"
if ((!SIMULAR)); then
  {
    printf '#!/usr/bin/env bash\n'
    printf '# Criado pelo instalador do Modo TV.\n'
    printf 'export MODOTV_SELF=%q\n' "$WRAPPER"
    printf 'exec python3 -P %q "$@"\n' "$APP_DIR/run.py"
  } >"$WRAPPER.tmp"
  chmod 0755 "$WRAPPER.tmp"
  mv -f "$WRAPPER.tmp" "$WRAPPER"
else
  echo "  [simulação] escreveria $WRAPPER"
fi

say "Criando o atalho do menu ($DESKTOP_FILE)"
if ((!SIMULAR)); then
  cat >"$DESKTOP_FILE.tmp" <<EOF
[Desktop Entry]
Type=Application
Name=Modo TV
GenericName=Configurar o PC para TV
Comment=Instala e configura o Plasma Bigscreen para usar o PC na TV com controle
Exec=$(desktop_quote "$WRAPPER")
Icon=video-television
Categories=Settings;HardwareSettings;
Keywords=tv;bigscreen;controle;gamepad;steam;
X-ModoTV=true
EOF
  mv -f "$DESKTOP_FILE.tmp" "$DESKTOP_FILE"
  command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
else
  echo "  [simulação] escreveria $DESKTOP_FILE"
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "  aviso: $BIN_DIR não está no PATH. No Fish: fish_add_path ~/.local/bin" ;;
esac

echo
if ((SIMULAR)); then
  echo "Simulação concluída: nada foi alterado."
else
  echo "Pronto! Abra \"Modo TV\" pelo menu de aplicativos ou rode: modo-tv"
fi
