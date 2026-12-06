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

## Install

Packages for **Fedora, Debian/Ubuntu and Arch** are also attached to each
[GitHub release](https://github.com/th3n00bc0d3r/Jinn-System-Monitor/releases/latest).
They pull in everything they need (xfce4-genmon-plugin, Python GTK bindings, psutil).

**Fedora** (COPR)
```bash
sudo dnf copr enable th3n00bc0d3r/jinn-system-monitor
sudo dnf install jinn-system-monitor
```

**Arch / Manjaro / EndeavourOS** (signed pacman repo)
```bash
curl -s https://th3n00bc0d3r.github.io/Jinn-System-Monitor/key.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 2067C89A3FA3BC4E207D24E5937FFFCAE15F157A
printf '\n[jinn]\nServer = https://th3n00bc0d3r.github.io/Jinn-System-Monitor/arch\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Sy jinn-system-monitor
```

**Debian / Ubuntu / Mint**
```bash
wget https://github.com/th3n00bc0d3r/Jinn-System-Monitor/releases/download/v1.0.0/jinn-system-monitor_1.0.0-1_all.deb
sudo apt install ./jinn-system-monitor_1.0.0-1_all.deb
```

### Then add the widgets to your panel

Run this once, as your normal user (not with sudo):

```bash
jinn-sysmon-setup
```

It adds the CPU, RAM and Network widgets to your first panel, just before the notification area, and restarts
the panel for a moment. Your panel settings are backed up to `~/.local/share/jinn-sysmon/` first.
Use `jinn-sysmon-setup --panel 2` to pick another panel. Running it again is safe: it never adds the widgets twice.

### From source

Requirements: Xfce 4.16+ with **xfce4-genmon-plugin**, and Python 3 with GTK 3 (PyGObject), pycairo and psutil.
Optional: NetworkManager (`nmcli`, Wi-Fi details), systemd-resolved (`resolvectl`, DNS and Flush DNS),
polkit (`pkexec`, Clear RAM) and `ping`.

```bash
git clone https://github.com/th3n00bc0d3r/Jinn-System-Monitor.git
cd Jinn-System-Monitor
./install.sh          # installs to ~/.local (no root) and runs jinn-sysmon-setup
```

Or system-wide: `sudo make install`, then `jinn-sysmon-setup`.

## Uninstall

```bash
jinn-sysmon-setup --remove       # take the widgets off the panel
sudo dnf remove jinn-system-monitor   # or: sudo apt remove … / sudo pacman -R …
```

From source: `./uninstall.sh`.

## Building packages

`packaging/build.sh` builds the source tarball, `.rpm`, `.deb` and Arch package into `dist/`
(the `.deb` and Arch package are built in podman containers). The packaging files are in `packaging/`.
`packaging/publish-arch-repo.sh` signs the Arch package and updates the pacman repo on the `gh-pages` branch.

## Privacy

To show your public IP, location and provider, the Network popup makes one request to `https://ipinfo.io/json`
(falling back to `https://api.ipify.org`) when it opens. The result is cached for 10 minutes per network.
Nothing else leaves your machine.

## Tips

- `SYSMON_STAY=1 jinn-sysmon-popup ram` keeps a popup open when it loses focus (handy for testing).
- `SYSMON_DEMO=1` replaces your real addresses with example ones (useful for screenshots).
- Change Generic Monitor settings through the panel's own dialog. If you edit them with `xfconf-query`, stop the panel
  first (`xfce4-panel -q`), or the plugin writes its old values back.

## License

MIT, see [LICENSE](LICENSE).
