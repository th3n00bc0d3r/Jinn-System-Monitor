# Jinn System Monitor
#   make install                         system-wide (/usr/local), used by: sudo make install
#   make install PREFIX=/usr DESTDIR=…   for packages
PREFIX  ?= /usr/local
DESTDIR ?=
BINDIR  := $(DESTDIR)$(PREFIX)/bin
ICONDIR := $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps
DOCDIR  := $(DESTDIR)$(PREFIX)/share/doc/jinn-system-monitor
LICDIR  := $(DESTDIR)$(PREFIX)/share/licenses/jinn-system-monitor
BINS    := jinn-sysmon-panel jinn-sysmon-popup jinn-sysmon-setup
ICONS   := icons/jinn-cpu.svg icons/jinn-ram.svg icons/jinn-net.svg

all:
	@echo "Nothing to build. Run: make install"

install:
	install -Dm755 -t $(BINDIR) $(BINS)
	install -Dm644 -t $(ICONDIR) $(ICONS)
	install -Dm644 -t $(DOCDIR) README.md
	install -Dm644 -t $(LICDIR) LICENSE

uninstall:
	rm -f $(addprefix $(BINDIR)/,$(BINS)) $(addprefix $(ICONDIR)/,$(notdir $(ICONS)))
	rm -rf $(DOCDIR) $(LICDIR)

.PHONY: all install uninstall
