#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Remove o Modo TV e tudo que ele criou. Não remove pacotes do sistema.
#
#   bash uninstall.sh            desinstala
#   bash uninstall.sh --simular  mostra o que faria

set -euo pipefail

SIMULAR=0
[[ ${1:-} == --simular || ${1:-} == --dry-run ]] && SIMULAR=1

DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
[[ $DATA_HOME == /* ]] || DATA_HOME=$HOME/.local/share
CONFIG_HOME=${XDG_CONFIG_HOME:-$HOME/.config}
[[ $CONFIG_HOME == /* ]] || CONFIG_HOME=$HOME/.config
APP_DIR=$DATA_HOME/modo-tv
WRAPPER=$HOME/.local/bin/modo-tv
HELPER=$APP_DIR/helper/modotv-root-helper

remove_if_ours() {  # remove só arquivos marcados como do Modo TV
  local file=$1 marker=$2
  [[ -e $file ]] || return 0
  if grep -q -- "$marker" "$file"; then
    if ((SIMULAR)); then echo "  [simulação] rm $file"; else rm -f -- "$file"; echo "  removido: $file"; fi
  else
    echo "  mantido (não é do Modo TV): $file"
  fi
}

# Se estiver no modo TV por troca na mesma sessão, volta ao Desktop antes.
# O próprio app sabe detectar a troca (inclusive a feita pelo swap-session,
# que não aparece na linha de comando) e encerra o tradutor de controle.
if [[ ${XDG_SESSION_DESKTOP:-} != *bigscreen* ]] && pgrep -x plasmashell >/dev/null 2>&1; then
  echo "• Voltando ao Desktop antes de desinstalar (se estiver no modo TV)"
  if ((SIMULAR)); then echo "  [simulação] modo-tv --trocar desktop"
  elif [[ -x $WRAPPER ]]; then "$WRAPPER" --trocar desktop || true
  fi
fi

echo "• Login automático"
for dm_dir in /etc/sddm.conf.d /etc/plasmalogin.conf.d; do
  conf=$dm_dir/zz-modo-tv.conf
  [[ -f $conf ]] || continue
  dm=$(basename "$dm_dir" .conf.d)
  if ((SIMULAR)); then
    echo "  [simulação] pkexec $HELPER autologin-clear $dm"
  elif [[ -x $HELPER ]]; then
    pkexec "$HELPER" autologin-clear "$dm" || echo "  não foi possível remover $conf (remova manualmente com sudo)"
  else
    echo "  remova manualmente: sudo rm $conf"
  fi
done

# Reativa o login automático que o Modo TV comentou em outros arquivos.
for dm in sddm plasmalogin; do
  for conf in "/etc/$dm.conf" "/etc/$dm.conf.d"/*.conf; do
    [[ -f $conf && $conf != */zz-modo-tv.conf ]] || continue
    grep -q '^#modo-tv# ' "$conf" 2>/dev/null || continue
    if ((SIMULAR)); then
      echo "  [simulação] pkexec $HELPER autologin-restore-other $dm $conf"
    elif [[ -x $HELPER ]]; then
      pkexec "$HELPER" autologin-restore-other "$dm" "$conf" \
        || echo "  não foi possível restaurar $conf (tire o prefixo '#modo-tv# ' das linhas com sudo)"
    else
      echo "  restaure manualmente: tire o prefixo '#modo-tv# ' das linhas de $conf (com sudo)"
    fi
  done
done

echo "• Atalhos e autostart"
for f in "$DATA_HOME"/applications/modo-tv-*.desktop "$CONFIG_HOME/autostart/modo-tv-autostart.desktop" \
         "$DATA_HOME/applications/modo-tv.desktop"; do
  remove_if_ours "$f" '^X-ModoTV=true'
done

echo "• Aplicativo"
remove_if_ours "$WRAPPER" 'Criado pelo instalador do Modo TV'
if [[ -d $APP_DIR ]]; then
  if ((SIMULAR)); then echo "  [simulação] rm -r $APP_DIR"; else rm -rf -- "${APP_DIR:?}"; echo "  removido: $APP_DIR"; fi
fi
((SIMULAR)) || { command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true; }

echo
echo "Registros e relatórios ficam em ${XDG_STATE_HOME:-$HOME/.local/state}/modo-tv (apague se quiser)."
echo "Pacotes instalados (plasma-bigscreen etc.) continuam no sistema."
