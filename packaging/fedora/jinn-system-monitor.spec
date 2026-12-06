Name:           jinn-system-monitor
Version:        1.0.0
Release:        1%{?dist}
Summary:        Animated CPU, RAM and network monitor for the Xfce panel

License:        MIT
URL:            https://github.com/th3n00bc0d3r/Jinn-System-Monitor
Source0:        %{url}/archive/refs/tags/v%{version}/Jinn-System-Monitor-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  make

Requires:       xfce4-genmon-plugin
Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       python3-cairo
Requires:       python3-psutil
Requires:       iproute
Requires:       hicolor-icon-theme
Recommends:     NetworkManager
Recommends:     systemd-resolved
Recommends:     polkit
Recommends:     iputils

%description
Three small widgets for the Xfce panel (CPU, RAM, Network). Click one to open
a popup with a smooth live graph and details: per-thread CPU bars and top
processes; a RAM pie chart of what uses memory, with buttons to close heavy
apps and to clear cache and swap; Wi-Fi details, public IP and Flush DNS.

After installing, run "jinn-sysmon-setup" once to add the widgets to your panel.

%prep
%autosetup -n Jinn-System-Monitor-%{version}

%build
# nothing to build

%install
%make_install PREFIX=%{_prefix}
rm -rf %{buildroot}%{_datadir}/licenses %{buildroot}%{_docdir}

%files
%license LICENSE
%doc README.md
%{_bindir}/jinn-sysmon-panel
%{_bindir}/jinn-sysmon-popup
%{_bindir}/jinn-sysmon-setup
%{_datadir}/icons/hicolor/scalable/apps/jinn-cpu.svg
%{_datadir}/icons/hicolor/scalable/apps/jinn-ram.svg
%{_datadir}/icons/hicolor/scalable/apps/jinn-net.svg

%changelog
* Sat Dec 05 2026 Muhammad Bilal <46890402+th3n00bc0d3r@users.noreply.github.com> - 1.0.0-1
- First release
