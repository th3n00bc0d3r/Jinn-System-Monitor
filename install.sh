#!/bin/bash
# Jinn System Monitor installer.
#   ./install.sh               install for this user and add the CPU / RAM / Network widgets to the panel
#   ./install.sh --no-panel    install the files only (add "Generic Monitor" widgets yourself)
#   ./install.sh --panel 2     put the widgets on panel 2 instead of the first panel
# Running it again updates an existing install; widgets are never added twice.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

BIN="$HOME/.local/bin"
ICONDIR="$HOME/.local/share/icons/hicolor/scalable/apps"
DATA="$HOME/.local/share/jinn-sysmon"
SETUP_PANEL=1
PANEL=""

while [ $# -gt 0 ]; do
  case "$1" in
    --no-panel) SETUP_PANEL=0 ;;
    --panel) PANEL="${2:?--panel needs a number}"; shift ;;
    -h|--help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
  shift
done

say()  { printf '\033[1;33m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;31m!!\033[0m  %s\n' "$*" >&2; }

# ------------------------------------------------------------------ dependencies
missing=()
python3 - <<'EOF' 2>/dev/null || missing+=("python3 GTK 3 bindings, cairo and psutil")
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo
import cairo, psutil
EOF
compgen -G "/usr/lib*/xfce4/panel/plugins/libgenmon.so" >/dev/null \
  || compgen -G "/usr/lib/*/xfce4/panel/plugins/libgenmon.so" >/dev/null \
  || missing+=("xfce4-genmon-plugin")
if [ ${#missing[@]} -gt 0 ]; then
  warn "Missing: ${missing[*]}"
  echo "   Fedora:        sudo dnf install xfce4-genmon-plugin python3-gobject python3-cairo python3-psutil"
  echo "   Debian/Ubuntu: sudo apt install xfce4-genmon-plugin python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-psutil"
  echo "   Arch:          sudo pacman -S xfce4-genmon-plugin python-gobject python-cairo python-psutil"
  exit 1
fi
for t in pkexec resolvectl nmcli ip ping; do
  command -v "$t" >/dev/null || warn "Optional tool '$t' not found: some details or buttons won't work."
done

# ------------------------------------------------------------------ files
say "Installing to $BIN"
install -Dm755 jinn-sysmon-panel.sh "$BIN/jinn-sysmon-panel.sh"
install -Dm755 jinn-sysmon-popup.py "$BIN/jinn-sysmon-popup.py"
mkdir -p "$ICONDIR" "$DATA"
install -m644 icons/jinn-cpu.svg icons/jinn-ram.svg icons/jinn-net.svg "$ICONDIR/"
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

[ "$SETUP_PANEL" = 1 ] || { say "Done (panel left alone)."; exit 0; }
if ! command -v xfconf-query >/dev/null || ! xfconf-query -c xfce4-panel -p /panels >/dev/null 2>&1; then
  warn "No Xfce panel configuration found; files are installed, add the widgets by hand (see README)."
  exit 0
fi

# ------------------------------------------------------------------ panel widgets
q() { xfconf-query -c xfce4-panel "$@"; }
ints() { q -p "$1" 2>/dev/null | grep -E '^[0-9]+$' || true; }   # read an int array

ts=$(date +%Y%m%d-%H%M%S)
q -lv > "$DATA/panel-backup-$ts.txt"
say "Panel settings backed up to $DATA/panel-backup-$ts.txt"

# existing widgets (from this or an earlier install): plugin id + mode
declare -A have=()
while read -r prop cmd mode; do
  id=${prop#/plugins/plugin-}; id=${id%/command}
  case "$mode" in cpu|ram|net) have[$mode]=$id ;; esac
done < <(q -lv | awk '$1 ~ /^\/plugins\/plugin-[0-9]+\/command$/ && $2 ~ /sysmon-panel\.sh$/ {print $1, $2, $3}')

# which panel: --panel, else the one already holding a widget, else the first panel
if [ -z "$PANEL" ]; then
  for p in $(ints /panels); do
    for id in $(ints "/panels/panel-$p/plugin-ids"); do
      for m in "${!have[@]}"; do [ "${have[$m]}" = "$id" ] && PANEL=$p; done
    done
    [ -n "$PANEL" ] && break
  done
  PANEL=${PANEL:-$(ints /panels | head -1)}
fi
ints /panels | grep -qx "$PANEL" || { warn "Panel $PANEL does not exist."; exit 1; }

say "Stopping the panel for a moment"
xfce4-panel -q 2>/dev/null || true
for _ in $(seq 50); do pgrep -u "$USER" -x xfce4-panel >/dev/null || break; sleep 0.1; done

next=$(( $(q -l | sed -nE 's#^/plugins/plugin-([0-9]+)$#\1#p' | sort -n | tail -1) + 1 ))
new=()
for m in cpu ram net; do
  id=${have[$m]:-}
  if [ -z "$id" ]; then
    id=$next; next=$((next + 1)); new+=("$id")
    q -p "/plugins/plugin-$id" -n -t string -s genmon
    q -p "/plugins/plugin-$id/enable-single-row" -n -t bool -s true
    q -p "/plugins/plugin-$id/use-label" -n -t bool -s false
    q -p "/plugins/plugin-$id/text" -n -t string -s "(genmon)"
    q -p "/plugins/plugin-$id/update-period" -n -t int -s 2000
    q -p "/plugins/plugin-$id/command" -n -t string -s "$BIN/jinn-sysmon-panel.sh $m"
  else
    q -p "/plugins/plugin-$id/command" -s "$BIN/jinn-sysmon-panel.sh $m"
  fi
done

if [ ${#new[@]} -gt 0 ]; then
  # insert before the notification area if the panel has one, otherwise at the end
  ids=($(ints "/panels/panel-$PANEL/plugin-ids"))
  out=(); placed=0
  for id in "${ids[@]}"; do
    if [ $placed = 0 ] && [ "$(q -p "/plugins/plugin-$id" 2>/dev/null)" = systray ]; then
      out+=("${new[@]}"); placed=1
    fi
    out+=("$id")
  done
  [ $placed = 1 ] || out+=("${new[@]}")
  args=(); for id in "${out[@]}"; do args+=(-t int -s "$id"); done
  q -p "/panels/panel-$PANEL/plugin-ids" -r 2>/dev/null || true
  q -p "/panels/panel-$PANEL/plugin-ids" -n -a "${args[@]}"
  say "Added ${#new[@]} widget(s) to panel $PANEL"
else
  say "Widgets already on the panel; updated them"
fi

setsid -f xfce4-panel >/dev/null 2>&1
say "Done. Click the CPU, RAM or Network widget in the panel."
