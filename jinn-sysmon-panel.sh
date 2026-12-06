#!/bin/bash
# Jinn System Monitor: panel widgets for xfce4-genmon-plugin.
# https://github.com/th3n00bc0d3r/Jinn-System-Monitor  (MIT licence)
# Usage: jinn-sysmon-panel.sh cpu|ram|net   (one genmon plugin each; clicking opens jinn-sysmon-popup.py)
# Each run also appends a sample to $XDG_RUNTIME_DIR/sysmon/<mode>.hist so the popup's
# graph already has history when it opens.
MODE=${1:-cpu}
RUN="${XDG_RUNTIME_DIR:-/tmp}/sysmon"; mkdir -p "$RUN"
POP="$(dirname "$(readlink -f "$0")")/jinn-sysmon-popup.py $MODE"
STATE="$RUN/$MODE.state"
HIST="$RUN/$MODE.hist"
now=$(date +%s%N)
FS=$' '   # figure space: same width as a digit, keeps the panel from jiggling

hist() {
  echo "$now $*" >> "$HIST"
  if [ "$(wc -l < "$HIST")" -gt 400 ]; then tail -n 200 "$HIST" > "$HIST.tmp" && mv "$HIST.tmp" "$HIST"; fi
}
human() {  # bytes/s -> compact, fixed width
  awk -v b="$1" -v fs="$FS" 'BEGIN{
    if (b>=1073741824) s=sprintf("%.1fG", b/1073741824);
    else if (b>=1048576) s=sprintf((b>=104857600)?"%.0fM":"%.1fM", b/1048576);
    else if (b>=1024) s=sprintf("%.0fK", b/1024);
    else s=sprintf("%dB", b);
    while (length(s) < 3) s=fs s; printf "%s", s }'
}

case "$MODE" in
cpu)
  read -r _ u n s i w q sq st _ < /proc/stat
  total=$((u+n+s+i+w+q+sq+st)); idle=$((i+w)); cpu=0
  if [ -r "$STATE" ]; then
    read -r ptotal pidle < "$STATE"; dt=$((total-ptotal)); di=$((idle-pidle))
    [ "$dt" -gt 0 ] && cpu=$(( (100*(dt-di) + dt/2) / dt ))
  fi
  echo "$total $idle" > "$STATE"
  temp="?"
  for h in /sys/class/hwmon/hwmon*; do
    [ "$(<"$h/name")" = coretemp ] && { temp=$(( $(<"$h/temp1_input") / 1000 )); break; }
  done
  hist "$cpu"
  pct=$(printf '%d%%' "$cpu"); while [ ${#pct} -lt 4 ]; do pct="$FS$pct"; done
  tstr="${temp}°"
  if [ "$temp" != "?" ]; then
    if [ "$temp" -ge 90 ]; then tstr="<span foreground='#ff5555'>${temp}°</span>"
    elif [ "$temp" -ge 75 ]; then tstr="<span foreground='#ffb86c'>${temp}°</span>"; fi
  fi
  echo "<icon>jinn-cpu</icon>"
  echo "<txt>$pct  $tstr </txt>"
  printf '<tool>CPU %d%%  ·  %s°C\nLoad %s\nClick for details</tool>\n' "$cpu" "$temp" "$(cut -d' ' -f1-3 /proc/loadavg)"
  ;;
ram)
  read -r mt ma st sf < <(awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} /^SwapTotal:/{s=$2} /^SwapFree:/{f=$2} END{print t,a,s,f}' /proc/meminfo)
  used=$(awk -v t="$mt" -v a="$ma" 'BEGIN{printf "%.1f", (t-a)/1048576}')
  tot=$(awk -v t="$mt" 'BEGIN{printf "%.0f", t/1048576}')
  pct=$(( 100*(mt-ma)/mt ))
  swap=$(awk -v s="$st" -v f="$sf" 'BEGIN{printf "%.1f", (s-f)/1048576}')
  col=""; [ "$pct" -ge 90 ] && col="#ff5555"; [ "$pct" -lt 90 ] && [ "$pct" -ge 80 ] && col="#ffb86c"
  label="${used}G"; [ -n "$col" ] && label="<span foreground='$col'>$label</span>"
  echo "<icon>jinn-ram</icon>"
  echo "<txt>$label </txt>"
  printf '<tool>RAM %s / %s GiB (%d%%)\nSwap %s GiB\nClick for details</tool>\n' "$used" "$tot" "$pct" "$swap"
  ;;
net)
  IF=$(ip route show default 2>/dev/null | awk '{print $5; exit}')
  rx=0; tx=0
  if [ -n "$IF" ] && [ -d "/sys/class/net/$IF" ]; then
    rx=$(<"/sys/class/net/$IF/statistics/rx_bytes"); tx=$(<"/sys/class/net/$IF/statistics/tx_bytes")
  fi
  down=0; up=0
  if [ -r "$STATE" ]; then
    read -r prx ptx pnow pif < "$STATE"; ns=$((now-pnow))
    if [ "$ns" -gt 0 ] && [ "$IF" = "$pif" ]; then
      down=$(( (rx-prx) * 1000000000 / ns )); up=$(( (tx-ptx) * 1000000000 / ns ))
      [ "$down" -lt 0 ] && down=0; [ "$up" -lt 0 ] && up=0
    fi
  fi
  echo "$rx $tx $now $IF" > "$STATE"
  hist "$down $up"
  echo "<icon>jinn-net</icon>"
  if [ -z "$IF" ]; then
    echo "<txt><span foreground='#ffb86c'>offline</span> </txt>"
  else
    echo "<txt>↓$(human "$down") ↑$(human "$up") </txt>"
  fi
  printf '<tool>%s\n↓ %s/s   ↑ %s/s\nClick for details</tool>\n' "${IF:-No connection}" "$(human "$down")" "$(human "$up")"
  ;;
esac
echo "<iconclick>$POP</iconclick>"
echo "<txtclick>$POP</txtclick>"
