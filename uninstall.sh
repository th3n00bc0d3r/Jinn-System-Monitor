#!/bin/bash
# Jinn System Monitor uninstaller: removes the panel widgets and the installed files.
set -euo pipefail
BIN="$HOME/.local/bin"
ICONDIR="$HOME/.local/share/icons/hicolor/scalable/apps"
say() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }

if command -v xfconf-query >/dev/null && xfconf-query -c xfce4-panel -p /panels >/dev/null 2>&1; then
  q() { xfconf-query -c xfce4-panel "$@"; }
  ints() { q -p "$1" 2>/dev/null | grep -E '^[0-9]+$' || true; }
  mine=$(q -lv | awk '$1 ~ /^\/plugins\/plugin-[0-9]+\/command$/ && $2 ~ /jinn-sysmon-panel\.sh$/ {print $1}' \
         | sed -E 's#^/plugins/plugin-([0-9]+)/command$#\1#')
  if [ -n "$mine" ]; then
    say "Removing panel widgets: $(echo $mine)"
    xfce4-panel -q 2>/dev/null || true
    for _ in $(seq 50); do pgrep -u "$USER" -x xfce4-panel >/dev/null || break; sleep 0.1; done
    for p in $(ints /panels); do
      ids=($(ints "/panels/panel-$p/plugin-ids")); keep=()
      for id in "${ids[@]}"; do grep -qx "$id" <<<"$mine" || keep+=("$id"); done
      if [ ${#keep[@]} -ne ${#ids[@]} ]; then
        args=(); for id in "${keep[@]}"; do args+=(-t int -s "$id"); done
        q -p "/panels/panel-$p/plugin-ids" -r
        [ ${#args[@]} -gt 0 ] && q -p "/panels/panel-$p/plugin-ids" -n -a "${args[@]}"
      fi
    done
    for id in $mine; do q -p "/plugins/plugin-$id" -r -R; done
    setsid -f xfce4-panel >/dev/null 2>&1
  fi
fi

say "Removing files"
rm -f "$BIN/jinn-sysmon-panel.sh" "$BIN/jinn-sysmon-popup.py" \
      "$ICONDIR/jinn-cpu.svg" "$ICONDIR/jinn-ram.svg" "$ICONDIR/jinn-net.svg"
rm -rf "${XDG_RUNTIME_DIR:-/tmp}/sysmon"
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
say "Done. Panel backups (if any) are kept in ~/.local/share/jinn-sysmon/."
