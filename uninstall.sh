#!/bin/bash
# Jinn System Monitor: remove a from-source (./install.sh) install: panel widgets + files.
# Installed with dnf / apt / pacman? Run `jinn-sysmon-setup --remove`, then remove the package.
set -euo pipefail
B="$HOME/.local/bin"; I="$HOME/.local/share/icons/hicolor/scalable/apps"
if [ -x "$B/jinn-sysmon-setup" ]; then "$B/jinn-sysmon-setup" --remove || true
elif command -v jinn-sysmon-setup >/dev/null; then jinn-sysmon-setup --remove || true; fi
rm -f "$B"/jinn-sysmon-{panel,popup,setup} "$B/jinn-sysmon-panel.sh" "$B/jinn-sysmon-popup.py" \
      "$I"/jinn-{cpu,ram,net}.svg
rm -rf "${XDG_RUNTIME_DIR:-/tmp}/sysmon"
gtk-update-icon-cache -q -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
printf '\033[1;33m==>\033[0m Removed. Panel backups are kept in ~/.local/share/jinn-sysmon/.\n'
