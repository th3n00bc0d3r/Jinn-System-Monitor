#!/bin/bash
# Jinn System Monitor: install from source for the current user (no root), then add the panel widgets.
#   ./install.sh               install to ~/.local and add the CPU / RAM / Network widgets to the panel
#   ./install.sh --no-panel    install the files only (run jinn-sysmon-setup later)
#   ./install.sh --panel 2     put the widgets on panel 2
# Prefer your package manager if you can: see README.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PANEL=1; SETUP_ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --no-panel) PANEL=0 ;;
    --panel) SETUP_ARGS+=(--panel "${2:?}"); shift ;;
    -h|--help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac; shift
done
warn() { printf '\033[1;31m!!\033[0m  %s\n' "$*" >&2; }

missing=()
python3 - <<'PY' 2>/dev/null || missing+=("python3 GTK 3 bindings, cairo and psutil")
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo
import cairo, psutil
PY
compgen -G "/usr/lib*/xfce4/panel/plugins/libgenmon.so" >/dev/null \
  || compgen -G "/usr/lib/*/xfce4/panel/plugins/libgenmon.so" >/dev/null || missing+=("xfce4-genmon-plugin")
if [ ${#missing[@]} -gt 0 ]; then
  warn "Missing: ${missing[*]}"
  echo "   Fedora:        sudo dnf install xfce4-genmon-plugin python3-gobject python3-cairo python3-psutil"
  echo "   Debian/Ubuntu: sudo apt install xfce4-genmon-plugin python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-psutil"
  echo "   Arch:          sudo pacman -S xfce4-genmon-plugin python-gobject python-cairo python-psutil"
  exit 1
fi

B="$HOME/.local/bin"; I="$HOME/.local/share/icons/hicolor/scalable/apps"
install -Dm755 -t "$B" jinn-sysmon-panel jinn-sysmon-popup jinn-sysmon-setup
install -Dm644 -t "$I" icons/jinn-cpu.svg icons/jinn-ram.svg icons/jinn-net.svg
rm -f "$B/jinn-sysmon-panel.sh" "$B/jinn-sysmon-popup.py"          # files from v0 (pre-1.0)
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
printf '\033[1;33m==>\033[0m Installed to %s\n' "$B"
[ "$PANEL" = 1 ] && exec "$B/jinn-sysmon-setup" "${SETUP_ARGS[@]}"
echo "Run jinn-sysmon-setup to add the widgets to your panel."
