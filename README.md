# Jinn System Monitor

Clean, animated **CPU / RAM / Network** monitor for the **Xfce panel**.
Three small widgets sit in your panel; click one to open a popup with a live graph and details.

![Panel widgets](screenshots/panel.png)

| CPU | RAM | Network |
|:---:|:---:|:---:|
| ![CPU popup](screenshots/cpu.png) | ![RAM popup](screenshots/ram.png) | ![Network popup](screenshots/net.png) |

## Features

**CPU**
- Live 60-second graph that scrolls smoothly (hover for exact values)
- Per-thread usage bars
- Clock speed, temperature, load average, uptime, process/thread count, power mode
- Top processes, grouped by app (e.g. all Chrome processes count as one)

**RAM**
- Donut chart of *what is using your memory*: your top 5 apps, other apps, kernel, disk cache and free
- Hover a slice or a legend row to highlight it
- **✕ to close an app** (click twice to confirm; if it won't quit, the button turns into *Force*).
  Desktop components, system services and Claude Code are protected.
- **Clear RAM** button (see below)
- zram / swap usage bar

**Network**
- Live download / upload graph
- Wi-Fi network, signal, band and channel, link rate, security
- Latency (ping to 1.1.1.1)
- Public IP, approximate location and provider
- Local IPv4 / IPv6, gateway, DNS servers, MAC address, data used since boot
- **Flush DNS** and **Copy IP** buttons

**Everywhere**
- Gold-on-black theme, rounded corners, fade-in, 60 fps animation
- Click the same widget again, press <kbd>Esc</kbd> or click elsewhere to close; click another widget to switch

## What "Clear RAM" does

Linux uses spare RAM as disk cache and gives it back as soon as an app needs it, so cache is not "wasted" memory.
**Clear RAM** does two things, after asking for your password (via `pkexec`):

1. `sync` then `echo 3 > /proc/sys/vm/drop_caches`: drops the page cache, dentries and inodes.
2. If swap (e.g. zram) is in use **and** there is enough free RAM to hold it, it turns that swap off and on again,
   which moves the swapped-out data back into RAM.

Your apps keep running. The cache fills up again as you use the system, so the effect is mostly cosmetic.
To free memory an app is *really* using, close that app with the ✕ button in the list.

## Requirements

- Xfce 4.16+ with **xfce4-genmon-plugin**
- Python 3 with GTK 3 (PyGObject), pycairo and psutil
- Optional: NetworkManager (`nmcli`, for Wi-Fi details), systemd-resolved (`resolvectl`, for DNS and Flush DNS),
  polkit (`pkexec`, for Clear RAM), `ping`

```bash
# Fedora
sudo dnf install xfce4-genmon-plugin python3-gobject python3-cairo python3-psutil
# Debian / Ubuntu / Mint
sudo apt install xfce4-genmon-plugin python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-psutil
# Arch / Manjaro
sudo pacman -S xfce4-genmon-plugin python-gobject python-cairo python-psutil
```

## Install

```bash
git clone https://github.com/th3n00bc0d3r/Jinn-System-Monitor.git
cd Jinn-System-Monitor
./install.sh
```

The installer copies the files to `~/.local/bin` and the icons to `~/.local/share/icons`, then adds the three widgets
to your first panel, just before the notification area. It restarts the panel for a moment and saves a backup of your
panel settings to `~/.local/share/jinn-sysmon/`. You don't need root.

- `./install.sh --panel 2`: put the widgets on panel 2
- `./install.sh --no-panel`: install the files only. Then add three **Generic Monitor** items yourself, with commands
  `~/.local/bin/jinn-sysmon-panel.sh cpu`, `… ram` and `… net`, a period of 2 s, and the label turned off.

Run `./install.sh` again to update; it never adds the widgets twice.

## Uninstall

```bash
./uninstall.sh
```

## Privacy

To show your public IP, location and provider, the Network popup makes one request to `https://ipinfo.io/json`
(falling back to `https://api.ipify.org`) when it opens. The result is cached for 10 minutes per network.
Nothing else leaves your machine.

## Tips

- `SYSMON_STAY=1 jinn-sysmon-popup.py ram` keeps a popup open when it loses focus (handy for testing).
- `SYSMON_DEMO=1` replaces your real addresses with example ones (useful for screenshots).
- Change Generic Monitor settings through the panel's own dialog. If you edit them with `xfconf-query`, stop the panel
  first (`xfce4-panel -q`), or the plugin writes its old values back.

## License

MIT, see [LICENSE](LICENSE).
