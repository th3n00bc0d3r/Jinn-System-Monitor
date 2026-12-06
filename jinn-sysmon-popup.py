#!/usr/bin/python3 -I
"""Jinn System Monitor: CPU / RAM / Network popups for the Xfce panel.
https://github.com/th3n00bc0d3r/Jinn-System-Monitor  (MIT licence)

    jinn-sysmon-popup.py cpu   live CPU graph, per-thread bars, frequency/temp/load, top processes
    jinn-sysmon-popup.py ram   pie chart of what is using memory, close heavy apps, Clear RAM
    jinn-sysmon-popup.py net   live down/up graph, Wi-Fi + addresses + public IP, Flush DNS

Click the same panel widget again, press Esc or click elsewhere to close.
Clicking a different widget while one is open switches to it."""
import json, math, os, re, signal, subprocess, sys, threading, time, urllib.request
from collections import deque

MODES = ("cpu", "ram", "net")
MODE = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in MODES else "cpu"
RUN = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "sysmon")
os.makedirs(RUN, exist_ok=True)
PIDFILE = os.path.join(RUN, "popup.pid")
CLOSED = os.path.join(RUN, "popup.closed")
DEMO = bool(os.environ.get("SYSMON_DEMO"))      # fake addresses, for screenshots


def _words(path):
    try:
        return open(path).read().split()
    except OSError:
        return []


# --- the panel click that closed us (focus-out) also launches us again: ignore it
try:
    if time.time() - os.path.getmtime(CLOSED) < 0.5 and _words(CLOSED)[:1] == [MODE]:
        sys.exit(0)
except (FileNotFoundError, IndexError):
    pass

# --- toggle / switch: close the open popup; if it was this same one, stop there
_old = _words(PIDFILE)
if len(_old) == 2 and _old[0].isdigit():
    try:
        if b"sysmon-popup" in open(f"/proc/{_old[0]}/cmdline", "rb").read():
            os.kill(int(_old[0]), signal.SIGTERM)
            if _old[1] == MODE:
                os.remove(PIDFILE)
                sys.exit(0)
    except OSError:
        pass
with open(PIDFILE, "w") as f:
    f.write(f"{os.getpid()} {MODE}")

import gi, cairo  # noqa: E402  (imported after the fast exit paths above)
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo  # noqa: E402
import psutil  # noqa: E402

# ------------------------------------------------------------------ palette (JinnOS gold on black)
GOLD = (0.863, 0.675, 0.322)
GOLD_HI = (0.949, 0.788, 0.431)
TEXT = (0.953, 0.886, 0.722)
SURFACE = (0.055, 0.039, 0.024)          # card background, also the 2px gap between pie slices


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# validated categorical palette, dark-mode steps, fixed order (dataviz reference palette)
SERIES = [hexrgb(h) for h in ("#338ced", "#e76624", "#00a888", "#d28e05",
                              "#e24d8b", "#0aac23", "#9887ef", "#eb6263")]
GRAY_OTHER = hexrgb("#8a8a8a")
GRAY_KERNEL = hexrgb("#5e5e5e")
CACHE = hexrgb("#4a4237")
DOWN, UP = SERIES[0], SERIES[1]

CSS = b"""
window.sysmon { background: transparent; }
.card { background-color: #0e0a06; border: 1px solid alpha(#dcac52, 0.45);
        border-radius: 14px; padding: 16px 18px 14px 18px; }
.card label { color: #f3e2b8; text-shadow: none; }
.card label.title { font-weight: bold; font-size: 11.5pt; color: #dcac52; }
.card label.sub, .card label.dim { color: alpha(#f3e2b8, 0.6); }
.card label.sub { font-size: 9pt; }
.card label.hero { font-size: 24pt; font-weight: 300; color: #f2c96e; }
.card label.section { font-weight: bold; font-size: 8.5pt; color: alpha(#dcac52, 0.85);
                      letter-spacing: 1px; margin-top: 2px; }
.card label.k { color: alpha(#f3e2b8, 0.55); font-size: 9pt; }
.card label.v { font-size: 9.5pt; }
.card label.small { font-size: 8.5pt; }
.card label.ok { color: #6fd08c; }
.card label.warn { color: #f0b35a; }
.card separator { background: alpha(#dcac52, 0.18); min-height: 1px; margin: 2px 0; }
.card button.jb { background-image: none; background-color: alpha(#dcac52, 0.10);
        border: 1px solid alpha(#dcac52, 0.35); border-radius: 8px; box-shadow: none;
        text-shadow: none; -gtk-icon-shadow: none; padding: 5px 12px; outline: none;
        transition: all 150ms ease-out; }
.card button.jb label { color: #f3e2b8; }
.card button.jb image { color: #dcac52; }
.card button.jb:hover { background-color: alpha(#dcac52, 0.22); border-color: alpha(#dcac52, 0.65); }
.card button.jb:active { background-color: alpha(#dcac52, 0.32); }
.card button.jb:disabled { opacity: 0.55; }
.card button.primary { background-color: #dcac52; border-color: #f2c96e; }
.card button.primary label, .card button.primary image { color: #140e06; font-weight: bold; }
.card button.primary:hover { background-color: #f2c96e; }
.card button.mini { padding: 0 5px; min-height: 18px; min-width: 18px; border-radius: 6px; }
.card button.mini label { font-size: 8pt; }
.card button.confirm { background-color: alpha(#eb6263, 0.28); border-color: #eb6263; }
.card levelbar trough { background: alpha(#dcac52, 0.10); border: none; border-radius: 4px;
                       min-height: 8px; padding: 0; box-shadow: none; }
.card levelbar block.filled { background: #dcac52; border: none; border-radius: 4px; box-shadow: none; }
.card levelbar block.empty { background: transparent; border: none; box-shadow: none; }
.card .row:hover { background-color: alpha(#dcac52, 0.07); border-radius: 6px; }
"""


# ------------------------------------------------------------------ small helpers
def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def approach(cur, target, dt, tau):
    return target + (cur - target) * math.exp(-dt / tau)


def fmt_bytes(b, unit=""):
    b = float(b)
    for suf in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(b) < 1024 or suf == "TiB":
            if suf == "B":
                return f"{b:.0f} B{unit}"
            return f"{b:.1f} {suf}{unit}" if b < 100 else f"{b:.0f} {suf}{unit}"
        b /= 1024


def fmt_rate(b):
    return fmt_bytes(b, "/s")


def run(*cmd, timeout=4):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def meminfo():
    d = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1)
        d[k] = int(v.split()[0]) * 1024
    return d


def read_hist(name, ncols):
    """Panel samples: '<realtime ns> v1 [v2]' -> [(monotonic seconds, [v...])]."""
    out = []
    off = time.monotonic() - time.time()
    try:
        for line in open(os.path.join(RUN, f"{name}.hist")):
            p = line.split()
            if len(p) == 1 + ncols:
                out.append((int(p[0]) / 1e9 + off, [float(x) for x in p[1:]]))
    except (OSError, ValueError):
        pass
    return out


def label(text="", cls=(), xalign=0.0, chars=None, ellipsize=False):
    lb = Gtk.Label(label=text, xalign=xalign)
    for c in cls:
        lb.get_style_context().add_class(c)
    if chars:
        lb.set_width_chars(chars)
    if ellipsize:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
        lb.set_max_width_chars(chars or 20)
    return lb


def button(text, icon=None, cls=("jb",), cb=None):
    b = Gtk.Button.new_with_label(text) if text else Gtk.Button()
    if icon:
        b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        b.set_always_show_image(True)
    for c in cls:
        b.get_style_context().add_class(c)
    b.set_can_focus(False)
    if cb:
        b.connect("clicked", cb)
    return b


def kv_grid(rows, cols=2):
    """rows: list of keys; returns (grid, {key: value_label}) laid out in `cols` column pairs."""
    g = Gtk.Grid(column_spacing=10, row_spacing=4)
    vals = {}
    per = math.ceil(len(rows) / cols)
    for i, k in enumerate(rows):
        c, r = divmod(i, per)
        g.attach(label(k, ("k",)), c * 2, r, 1, 1)
        v = label("…", ("v",), chars=12, ellipsize=True)
        v.set_hexpand(True)
        g.attach(v, c * 2 + 1, r, 1, 1)
        vals[k] = v
    return g, vals


def text_layout(cr, text, size=8.0, bold=False):
    lay = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription(f"Sans {'Bold ' if bold else ''}{size}")
    lay.set_font_description(fd)
    lay.set_text(text, -1)
    return lay


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


# ------------------------------------------------------------------ live line graph
class LiveGraph(Gtk.DrawingArea):
    """Smooth, continuously scrolling area graph. Points are placed by their timestamp and drawn
    one sample interval late, so new data slides in from the right instead of jumping."""

    def __init__(self, series, window=60.0, height=120, fixed_max=None, fmt=str, interval=1.0,
                 min_max=1.0):
        super().__init__()
        self.series = series                      # [(name, rgb)]
        self.data = [deque(maxlen=400) for _ in series]
        self.window, self.fixed_max, self.fmt, self.interval = window, fixed_max, fmt, interval
        self.min_max = min_max
        self.ymax = fixed_max or min_max
        self.hover = None
        self.last = time.monotonic()
        self.set_size_request(-1, height)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("motion-notify-event", lambda w, e: setattr(self, "hover", e.x))
        self.connect("leave-notify-event", lambda *a: setattr(self, "hover", None))
        self.connect("draw", self.on_draw)
        self.add_tick_callback(self.tick)

    def push(self, t, values):
        for d, v in zip(self.data, values):
            if d and t <= d[-1][0]:
                continue
            d.append((t, v))

    def target_max(self, tnow):
        if self.fixed_max:
            return self.fixed_max
        vis = [v for d in self.data for (t, v) in d if tnow - t <= self.window + self.interval]
        m = max(vis + [self.min_max]) * 1.15
        return 2 ** math.ceil(math.log2(m))       # power of two -> tidy KiB/MiB gridlines

    def tick(self, w, clock):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        self.ymax = approach(self.ymax, self.target_max(now), dt, 0.35)
        self.queue_draw()
        return True

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        top, bot = 4.0, H - 1.0
        ph = bot - top
        # plot surface
        rounded(cr, 0.5, 0.5, W - 1, H - 1, 9)
        cr.set_source_rgba(*GOLD, 0.045); cr.fill_preserve()
        cr.set_source_rgba(*GOLD, 0.16); cr.set_line_width(1); cr.stroke()
        rounded(cr, 1, 1, W - 2, H - 2, 8.5); cr.clip()
        # recessive grid: 1/4, 1/2, 3/4 of the scale; labels on the top two
        for frac in (0.25, 0.5, 0.75):
            y = round(bot - ph * frac) + 0.5
            cr.set_source_rgba(*TEXT, 0.07)
            cr.move_to(0, y); cr.line_to(W, y); cr.stroke()
        for frac in (0.5, 1.0):
            lay = text_layout(cr, self.fmt(self.ymax * frac), 7.5)
            y = bot - ph * frac
            cr.set_source_rgba(*TEXT, 0.42)
            cr.move_to(7, y + 2 if frac == 1.0 else y - 13)
            PangoCairo.show_layout(cr, lay)

        tnow = time.monotonic() - self.interval
        xof = lambda t: W - (tnow - t) / self.window * W  # noqa: E731
        yof = lambda v: bot - min(v / self.ymax, 1.0) * ph if self.ymax > 0 else bot  # noqa: E731
        for (name, rgb), d in zip(self.series, self.data):
            pts = [(xof(t), yof(v)) for (t, v) in d if xof(t) > -W * 0.1]
            if len(pts) < 2:
                continue
            # smooth curve through the midpoints (quadratic -> cubic): no overshoot below zero
            cr.new_path()
            cr.move_to(*pts[0])
            for i in range(1, len(pts)):
                (cx, cy), (px, py) = pts[i - 1], pts[i]
                mx, my = (cx + px) / 2, (cy + py) / 2
                x0, y0 = cr.get_current_point()
                cr.curve_to(x0 + 2 / 3 * (cx - x0), y0 + 2 / 3 * (cy - y0),
                            mx + 2 / 3 * (cx - mx), my + 2 / 3 * (cy - my), mx, my)
            cr.line_to(*pts[-1])
            line = cr.copy_path()
            cr.line_to(pts[-1][0], bot); cr.line_to(pts[0][0], bot); cr.close_path()
            g = cairo.LinearGradient(0, top, 0, bot)
            g.add_color_stop_rgba(0, *rgb, 0.32)
            g.add_color_stop_rgba(1, *rgb, 0.02)
            cr.set_source(g); cr.fill()
            cr.append_path(line)
            cr.set_source_rgb(*rgb); cr.set_line_width(2)
            cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.stroke()

        if self.hover is None:
            return
        # crosshair + tooltip at the hovered time
        hx = self.hover
        th = tnow - (W - hx) / W * self.window
        lines, dots = [], []
        for (name, rgb), d in zip(self.series, self.data):
            if not d:
                continue
            t, v = min(d, key=lambda s: abs(s[0] - th))
            if abs(t - th) > 3:
                continue
            dots.append((xof(t), yof(v), rgb))
            lines.append(f"{name}  {self.fmt(v)}" if name else self.fmt(v))
        if not lines:
            return
        cr.set_source_rgba(*TEXT, 0.30); cr.set_line_width(1)
        cr.move_to(round(hx) + 0.5, top); cr.line_to(round(hx) + 0.5, bot); cr.stroke()
        for x, y, rgb in dots:
            cr.arc(x, y, 5, 0, 2 * math.pi); cr.set_source_rgb(*SURFACE); cr.fill()
            cr.arc(x, y, 3.5, 0, 2 * math.pi); cr.set_source_rgb(*rgb); cr.fill()
        ago = max(0, time.monotonic() - th)
        lines.append(f"{ago:.0f} s ago")
        lay = text_layout(cr, "\n".join(lines), 8)
        tw, tht = lay.get_pixel_size()
        bx = hx + 10 if hx + 10 + tw + 14 < W else hx - 10 - tw - 14
        by = 8
        rounded(cr, bx, by, tw + 14, tht + 10, 6)
        cr.set_source_rgba(0.09, 0.065, 0.04, 0.96); cr.fill_preserve()
        cr.set_source_rgba(*GOLD, 0.45); cr.set_line_width(1); cr.stroke()
        cr.set_source_rgb(*TEXT); cr.move_to(bx + 7, by + 5)
        PangoCairo.show_layout(cr, lay)


# ------------------------------------------------------------------ per-thread CPU bars
class CoreBars(Gtk.DrawingArea):
    def __init__(self, n):
        super().__init__()
        self.target = [0.0] * n
        self.shown = [0.0] * n
        self.last = time.monotonic()
        self.set_size_request(-1, 44)
        self.connect("draw", self.on_draw)
        self.add_tick_callback(self.tick)

    def set(self, values):
        self.target = list(values)
        self.set_tooltip_text("   ".join(f"T{i}: {v:.0f}%" for i, v in enumerate(values)))

    def tick(self, w, clock):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        self.shown = [approach(s, t, dt, 0.18) for s, t in zip(self.shown, self.target)]
        self.queue_draw()
        return True

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        n = len(self.shown)
        gap = 6
        bw = (W - gap * (n - 1)) / n
        bh = H - 14
        for i, v in enumerate(self.shown):
            x = i * (bw + gap)
            rounded(cr, x, 0, bw, bh, 4)
            cr.set_source_rgba(*GOLD, 0.09); cr.fill()
            fh = max(bh * v / 100, 0)
            if fh > 0.5:
                rounded(cr, x, bh - fh, bw, fh, min(4, fh / 2))
                g = cairo.LinearGradient(0, 0, 0, bh)
                g.add_color_stop_rgb(0, *GOLD_HI)
                g.add_color_stop_rgb(1, *GOLD)
                cr.set_source(g); cr.fill()
            lay = text_layout(cr, str(i), 7)
            tw, _ = lay.get_pixel_size()
            cr.set_source_rgba(*TEXT, 0.45)
            cr.move_to(x + (bw - tw) / 2, bh + 2)
            PangoCairo.show_layout(cr, lay)


# ------------------------------------------------------------------ donut chart
class Donut(Gtk.DrawingArea):
    def __init__(self, size=172):
        super().__init__()
        self.slices = []                  # [(key, name, value, rgba)] in draw order
        self.shown = {}                   # key -> animated value
        self.hover_key = None
        self.on_hover = None              # callback(key or None)
        self.center = ("", "", "")
        self.t0 = time.monotonic()
        self.last = self.t0
        self.pop = {}                     # key -> animated hover offset
        self.set_size_request(size, size)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("leave-notify-event", lambda *a: self.set_hover(None))
        self.connect("draw", self.on_draw)
        self.add_tick_callback(self.tick)
        self.geom = []

    def set_slices(self, slices):
        self.slices = slices
        for k, *_ in slices:
            self.shown.setdefault(k, 0.0)

    def set_hover(self, key):
        if key != self.hover_key:
            self.hover_key = key
            if self.on_hover:
                self.on_hover(key)

    def tick(self, w, clock):
        now = time.monotonic()
        dt, self.last = now - self.last, now
        live = {k: v for k, _, v, _ in self.slices}
        for k in list(self.shown):
            self.shown[k] = approach(self.shown[k], live.get(k, 0.0), dt, 0.22)
            self.pop[k] = approach(self.pop.get(k, 0.0), 1.0 if k == self.hover_key else 0.0, dt, 0.08)
            if k not in live and self.shown[k] < 1:
                del self.shown[k]
        self.queue_draw()
        return True

    def on_motion(self, w, e):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        dx, dy = e.x - W / 2, e.y - H / 2
        r = math.hypot(dx, dy)
        ang = (math.atan2(dy, dx) + math.pi / 2) % (2 * math.pi)
        key = None
        for k, a0, a1, rin, rout in self.geom:
            if rin - 2 <= r <= rout + 8 and a0 <= ang < a1:
                key = k
        self.set_hover(key)

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        cx, cy = W / 2, H / 2
        rout = min(W, H) / 2 - 7
        rin = rout * 0.64
        prog = ease((time.monotonic() - self.t0) / 0.7)    # opening sweep
        order = [(k, rgba) for k, _, _, rgba in self.slices] + \
                [(k, (0.5, 0.5, 0.5, 1)) for k in self.shown if k not in {s[0] for s in self.slices}]
        total = sum(self.shown.get(k, 0) for k, _ in order) or 1
        a = 0.0
        self.geom = []
        for k, rgba in order:
            span = self.shown.get(k, 0) / total * 2 * math.pi * prog
            if span <= 0.0005:
                continue
            ro = rout + 5 * self.pop.get(k, 0)
            a0, a1 = a - math.pi / 2, a + span - math.pi / 2
            cr.new_path()
            cr.arc(cx, cy, ro, a0, a1)
            cr.arc_negative(cx, cy, rin, a1, a0)
            cr.close_path()
            dim = 0.45 if self.hover_key and self.hover_key != k else 1.0
            cr.set_source_rgba(rgba[0], rgba[1], rgba[2], rgba[3] * dim)
            cr.fill_preserve()
            cr.set_source_rgb(*SURFACE); cr.set_line_width(2); cr.stroke()   # 2px surface gap
            self.geom.append((k, a, a + span, rin, ro))
            a += span
        # centre text
        t1, t2, t3 = self.center
        if self.hover_key:
            for k, name, v, _ in self.slices:
                if k == self.hover_key:
                    tot = sum(s[2] for s in self.slices) or 1
                    t1, t2, t3 = name, fmt_bytes(v), f"{100 * v / tot:.0f}% of RAM"
        y = cy - 22
        for txt, size, bold, alpha in ((t1, 8, False, 0.6), (t2, 14, True, 1.0), (t3, 8, False, 0.6)):
            lay = text_layout(cr, txt, size, bold)
            lay.set_width(int((rin * 2 - 16) * Pango.SCALE))
            lay.set_ellipsize(Pango.EllipsizeMode.END)
            lay.set_alignment(Pango.Alignment.CENTER)
            tw, th = lay.get_pixel_size()
            cr.set_source_rgba(*(GOLD_HI if bold else TEXT), alpha)
            cr.move_to(cx - (rin - 8), y)
            PangoCairo.show_layout(cr, lay)
            y += th + 1


class Swatch(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.rgba = (0, 0, 0, 0)
        self.set_size_request(10, 10)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self.on_draw)

    def set(self, rgba):
        self.rgba = rgba
        self.queue_draw()

    def on_draw(self, w, cr):
        rounded(cr, 0, 0, 10, 10, 3)
        cr.set_source_rgba(*self.rgba); cr.fill_preserve()
        cr.set_source_rgba(*GOLD, 0.25); cr.set_line_width(1); cr.stroke()


# ------------------------------------------------------------------ the popup window
class Popup(Gtk.Window):
    WIDTH = {"cpu": 430, "ram": 440, "net": 430}

    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_title("System monitor")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.stick()
        self.get_style_context().add_class("sysmon")
        scr = self.get_screen()
        if scr.get_rgba_visual() and scr.is_composited():
            self.set_visual(scr.get_rgba_visual())
        self.set_app_paintable(True)
        self.connect("draw", self.on_win_draw)
        self.busy = False                 # e.g. password dialog open: don't close on focus-out
        self.connect("key-press-event", lambda w, e: e.keyval == Gdk.KEY_Escape and self.quit())
        if not os.environ.get("SYSMON_STAY"):          # SYSMON_STAY=1: keep open (testing)
            self.connect("focus-out-event", lambda *a: self.busy or self.quit())

        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(scr, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.card.get_style_context().add_class("card")
        self.card.set_size_request(self.WIDTH[MODE], -1)
        self.add(self.card)
        getattr(self, f"build_{MODE}")()

    # --- shared pieces
    def header(self, icon, title):
        hb = Gtk.Box(spacing=12)
        try:
            pb = Gtk.IconTheme.get_default().load_icon(icon, 34, Gtk.IconLookupFlags.FORCE_SIZE)
            img = Gtk.Image.new_from_pixbuf(pb)
        except GLib.Error:
            img = Gtk.Image.new_from_icon_name("utilities-system-monitor", Gtk.IconSize.DND)
        hb.pack_start(img, False, False, 0)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        v.set_valign(Gtk.Align.CENTER)
        v.pack_start(label(title, ("title",)), False, False, 0)
        sub = label("", ("sub",), chars=30, ellipsize=True)
        v.pack_start(sub, False, False, 0)
        hb.pack_start(v, True, True, 0)
        hero = label("", ("hero",), xalign=1.0)
        hb.pack_end(hero, False, False, 0)
        self.card.pack_start(hb, False, False, 0)
        return sub, hero

    def section(self, text):
        self.card.pack_start(label(text.upper(), ("section",)), False, False, 0)

    def flash(self, lb, text, cls="ok", secs=6):
        """Show a short status message in a label, then fade it back to empty."""
        ctx = lb.get_style_context()
        for c in ("ok", "warn", "dim"):
            ctx.remove_class(c)
        ctx.add_class(cls)
        lb.set_text(text)
        lb.set_opacity(1.0)
        token = object()
        lb._flash = token

        def fade(start=[None]):
            if getattr(lb, "_flash", None) is not token:
                return False
            start[0] = start[0] or time.monotonic()
            t = (time.monotonic() - start[0]) / 0.5
            lb.set_opacity(1 - ease(t))
            if t >= 1:
                lb.set_text("")
                lb.set_opacity(1.0)
                return False
            return True
        GLib.timeout_add(secs * 1000, lambda: GLib.timeout_add(16, fade) and False)

    # ============================================================== CPU
    def build_cpu(self):
        self.sub, self.hero = self.header("jinn-cpu", "Processor")
        model = "CPU"
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                model = line.split(":", 1)[1]
                break
        model = re.sub(r"\((R|TM)\)|\bCPU\b|@.*|\d+(th|st|nd|rd) Gen", "", model)
        self.ncpu = os.cpu_count() or 1
        self.sub.set_text(f"{' '.join(model.split())}  ·  {psutil.cpu_count(False)} cores / {self.ncpu} threads")

        self.graph = LiveGraph([("", GOLD)], fixed_max=100, fmt=lambda v: f"{v:.0f}%", height=120)
        for t, (v,) in read_hist("cpu", 1):
            self.graph.push(t, [v])
        self.card.pack_start(self.graph, False, False, 0)

        self.section("Threads")
        self.bars = CoreBars(self.ncpu)
        self.card.pack_start(self.bars, False, False, 0)

        grid, self.cv = kv_grid(["Speed", "Temperature", "Load", "Uptime", "Processes", "Power mode"])
        for v in self.cv.values():
            v.set_width_chars(14)
        self.card.pack_start(grid, False, False, 0)
        self.card.pack_start(Gtk.Separator(), False, False, 0)

        self.section("Top processes")
        self.top_rows = []
        tb = Gtk.Grid(column_spacing=10, row_spacing=3)
        for i in range(5):
            n = label("", ("v",), chars=24, ellipsize=True); n.set_hexpand(True)
            p = label("", ("v",), xalign=1.0, chars=6)
            tb.attach(n, 0, i, 1, 1); tb.attach(p, 1, i, 1, 1)
            self.top_rows.append((n, p))
        self.card.pack_start(tb, False, False, 0)

        bb = Gtk.Box(spacing=8)
        bb.pack_end(button("Task Manager…", "utilities-system-monitor-symbolic",
                           cb=lambda *a: (subprocess.Popen(["xfce4-taskmanager"]), self.quit())), False, False, 0)
        self.card.pack_start(bb, False, False, 0)

        self.cpu_prev = self.read_stat()
        self.cv["Power mode"].set_text(run("powerprofilesctl", "get").strip().replace("-", " ").capitalize() or "—")
        psutil.cpu_percent(percpu=True)
        for p in psutil.process_iter():          # prime per-process CPU counters
            try:
                p.cpu_percent()
            except psutil.Error:
                pass
        self.cpu_tick()
        GLib.timeout_add(1000, self.cpu_tick)
        GLib.timeout_add(1200, self.cpu_top_async)
        GLib.timeout_add(2000, self.cpu_top_async)

    @staticmethod
    def read_stat():
        out = []
        for line in open("/proc/stat"):
            if not line.startswith("cpu"):
                break
            v = [int(x) for x in line.split()[1:9]]
            out.append((sum(v), v[3] + v[4]))
        return out

    def cpu_tick(self):
        cur = self.read_stat()
        pcts = []
        for (t1, i1), (t0, i0) in zip(cur, self.cpu_prev):
            dt = t1 - t0
            pcts.append(100 * (dt - (i1 - i0)) / dt if dt > 0 else 0.0)
        self.cpu_prev = cur
        total = pcts[0] if pcts else 0
        if getattr(self, "cpu_primed", False):    # first reading spans ~0 s: not a real sample
            self.graph.push(time.monotonic(), [total])
        self.cpu_primed = True
        self.bars.set(pcts[1:])
        self.hero.set_text(f"{total:.0f}%")

        freqs = []
        for i in range(self.ncpu):
            try:
                freqs.append(int(open(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq").read()))
            except (OSError, ValueError):
                pass
        try:
            fmax = int(open("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq").read()) / 1e6
        except (OSError, ValueError):
            fmax = 0
        if freqs:
            self.cv["Speed"].set_text(f"{sum(freqs) / len(freqs) / 1e6:.2f} GHz" + (f" / {fmax:.1f}" if fmax else ""))
        temp = None
        for h in os.listdir("/sys/class/hwmon"):
            try:
                if open(f"/sys/class/hwmon/{h}/name").read().strip() == "coretemp":
                    temp = int(open(f"/sys/class/hwmon/{h}/temp1_input").read()) / 1000
                    break
            except OSError:
                pass
        self.cv["Temperature"].set_text(f"{temp:.0f} °C" if temp is not None else "—")
        la = open("/proc/loadavg").read().split()
        self.cv["Load"].set_text("  ".join(la[:3]))
        self.cv["Load"].set_tooltip_text("Load average over 1, 5 and 15 minutes")
        up = int(float(open("/proc/uptime").read().split()[0]))
        d, r = divmod(up, 86400)
        self.cv["Uptime"].set_text((f"{d}d " if d else "") + f"{r // 3600}h {r % 3600 // 60:02d}m")
        self.cv["Processes"].set_text(f"{len(psutil.pids())}  ({la[3].split('/')[1]} thr)")
        return True

    def cpu_top_async(self):
        def work():
            agg = {}
            for p in psutil.process_iter(["name", "cpu_percent", "pid"]):
                c = p.info["cpu_percent"] or 0
                if c > 0 and p.info["pid"] != os.getpid():
                    n = self.PRETTY.get(p.info["name"], p.info["name"] or "?")
                    a = agg.setdefault(n, [0.0, 0])
                    a[0] += c / self.ncpu
                    a[1] += 1
            rows = sorted(((c, f"{n}  ×{k}" if k > 1 else n) for n, (c, k) in agg.items()), reverse=True)
            GLib.idle_add(self.cpu_top_apply, rows[:5])
        threading.Thread(target=work, daemon=True).start()
        return True

    def cpu_top_apply(self, rows):
        for i, (n, p) in enumerate(self.top_rows):
            if i < len(rows):
                n.set_text(rows[i][1]); p.set_text(f"{rows[i][0]:.1f}%")
            else:
                n.set_text(""); p.set_text("")
        return False

    # ============================================================== RAM
    DESKTOP = {"Xorg", "Thunar", "nm-applet", "blueman-applet", "blueman-tray", "wrapper-2.0",
               "at-spi-bus-laun", "at-spi2-registr", "pipewire", "pipewire-pulse", "wireplumber",
               "dbus-broker", "dbus-broker-lau", "dbus-daemon", "systemd", "(sd-pam)", "gnome-keyring-d",
               "imsettings-daem", "ibus-daemon", "ibus-portal", "ibus-dconf", "ibus-x11",
               "ibus-extension-", "ibus-engine-sim", "polkit-gnome-au", "light-locker", "abrt-applet",
               "xdg-desktop-por", "xdg-document-po", "xdg-permission-", "dconf-service", "tumblerd"}
    PRETTY = {"chrome": "Google Chrome", "chrome_crashpad": "Google Chrome", "claude": "Claude Code",
              "xfce4-terminal": "Terminal", "firefox": "Firefox", "geany": "Geany",
              "Isolated Web Co": "Firefox", "Web Content": "Firefox", "WebExtensions": "Firefox",
              "Privileged Cont": "Firefox", "RDD Process": "Firefox", "Socket Process": "Firefox",
              "Utility Process": "Firefox", "pavucontrol": "Volume Control"}
    PROTECTED = {"Desktop", "System services", "Claude Code"}

    def build_ram(self):
        self.sub, self.hero = self.header("jinn-ram", "Memory")
        mi = meminfo()
        self.sub.set_text(f"{fmt_bytes(mi['MemTotal'])} installed  ·  {fmt_bytes(mi['MemAvailable'])} available")

        row = Gtk.Box(spacing=16)
        self.donut = Donut()
        self.donut.set_valign(Gtk.Align.CENTER)
        self.donut.on_hover = self.legend_hover
        row.pack_start(self.donut, False, False, 0)

        self.legend = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.legend.set_valign(Gtk.Align.CENTER)
        self.lrows = []
        for i in range(9):
            eb = Gtk.EventBox()
            eb.get_style_context().add_class("row")
            hb = Gtk.Box(spacing=7)
            hb.set_margin_start(4); hb.set_margin_end(2); hb.set_margin_top(1); hb.set_margin_bottom(1)
            sw = Swatch()
            nm = label("", ("v",), chars=15, ellipsize=True)
            sz = label("", ("v",), xalign=1.0, chars=8)
            cl = button("", "window-close-symbolic", cls=("jb", "mini"))
            cl.set_no_show_all(True)
            cl.set_valign(Gtk.Align.CENTER)
            hb.pack_start(sw, False, False, 0)
            hb.pack_start(nm, True, True, 0)
            hb.pack_start(sz, False, False, 0)
            holder = Gtk.Box(); holder.set_size_request(30, -1)
            holder.pack_end(cl, False, False, 0)
            hb.pack_start(holder, False, False, 0)
            eb.add(hb)
            r = {"eb": eb, "sw": sw, "nm": nm, "sz": sz, "cl": cl, "key": None, "group": None, "arm": 0}
            eb.connect("enter-notify-event", lambda w, e, r=r: self.donut.set_hover(r["key"]))
            eb.connect("leave-notify-event",
                       lambda w, e: e.detail != Gdk.NotifyType.INFERIOR and self.donut.set_hover(None))
            cl.connect("clicked", self.on_close_app, r)
            eb.set_no_show_all(True)
            self.legend.pack_start(eb, False, False, 0)
            self.lrows.append(r)
        row.pack_start(self.legend, True, True, 0)
        self.card.pack_start(row, False, False, 0)

        sb = Gtk.Box(spacing=10)
        sb.pack_start(label("Swap (zram)", ("k",)), False, False, 0)
        self.swapbar = Gtk.LevelBar()
        self.swapbar.set_valign(Gtk.Align.CENTER)
        self.swapbar.set_hexpand(True)
        sb.pack_start(self.swapbar, True, True, 0)
        self.swaplbl = label("", ("v",), xalign=1.0, chars=17)
        sb.pack_start(self.swaplbl, False, False, 0)
        self.card.pack_start(sb, False, False, 0)
        self.card.pack_start(Gtk.Separator(), False, False, 0)

        bb = Gtk.Box(spacing=10)
        self.clearbtn = button("Clear RAM", "edit-clear-all-symbolic", cls=("jb", "primary"), cb=self.on_clear_ram)
        self.clearbtn.set_valign(Gtk.Align.CENTER)
        bb.pack_start(self.clearbtn, False, False, 0)
        info = label("Drops the disk cache and moves swap back into RAM; apps keep running. "
                     "To free memory an app is using, close it from the list.", ("dim", "small"))
        info.set_line_wrap(True); info.set_max_width_chars(34)
        bb.pack_start(info, True, True, 0)
        self.card.pack_start(bb, False, False, 0)
        self.ramstatus = label("", ("ok", "small"))
        self.ramstatus.set_line_wrap(True)
        self.card.pack_start(self.ramstatus, False, False, 0)

        self.colors = {}                   # entity -> slot (colour follows the app, not its rank)
        self.ram_apply(self.ram_collect())
        GLib.timeout_add(3000, self.ram_async)

    def ram_collect(self):
        me, mypid = os.getuid(), os.getpid()
        groups = {}
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                st = {}
                for line in open(f"/proc/{pid}/status"):
                    k, _, v = line.partition(":")
                    st[k] = v.strip()
                name = st.get("Name", "?")
                uid = int(st.get("Uid", "0").split()[0])
                ppid = int(st.get("PPid", "0"))
                mem = None
                try:
                    pss = {}
                    for line in open(f"/proc/{pid}/smaps_rollup"):
                        if line.startswith(("Pss_Anon:", "Pss_Shmem:")):
                            k, v = line.split(":")
                            pss[k] = int(v.split()[0])
                    if pss:
                        mem = sum(pss.values()) * 1024
                except OSError:
                    pass
                if mem is None:   # not ours to read: resident anonymous + shared memory
                    mem = sum(int(st.get(k, "0 kB").split()[0]) for k in ("RssAnon", "RssShmem")) * 1024
            except (OSError, ValueError):
                continue
            if mem <= 0:
                continue
            if uid != me:
                g = "System services"
            elif name in self.DESKTOP or name.startswith(("xfce", "xfwm", "xfdesktop", "xfsettings",
                                                          "xfconf", "panel-", "gvfs", "evolution-")):
                g = "Desktop"
            elif int(pid) == mypid:
                g = "Desktop"
            else:
                if len(name) == 15:       # comm is cut at 15 chars: use the full script/program name
                    try:
                        for a in open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[:3]:
                            b = os.path.basename(a.decode(errors="replace"))
                            if b.startswith(name):
                                name = b
                                break
                    except OSError:
                        pass
                g = self.PRETTY.get(name, re.sub(r"\.(py|sh)$", "", name))
            e = groups.setdefault(g, {"mem": 0, "pids": {}, "uids": set()})
            e["mem"] += mem
            e["pids"][int(pid)] = ppid
            e["uids"].add(uid)
        return groups, meminfo()

    def ram_async(self):
        threading.Thread(target=lambda: GLib.idle_add(self.ram_apply, self.ram_collect()), daemon=True).start()
        return True

    def ram_apply(self, res):
        groups, mi = res
        total = mi["MemTotal"]
        cache = max(mi["Buffers"] + mi["Cached"] + mi.get("SReclaimable", 0) - mi.get("Shmem", 0), 0)
        free = mi["MemFree"]
        used = max(total - free - cache, 0)
        procsum = sum(g["mem"] for g in groups.values())
        scale = min(1.0, used / procsum) if procsum else 1.0      # never let apps exceed "used"
        ranked = sorted(groups.items(), key=lambda kv: -kv[1]["mem"])
        apps, other = ranked[:5], ranked[5:]
        # stable colours: keep an app's slot while it is visible; give new ones a free slot
        visible = {n for n, _ in apps}
        for n in [n for n in self.colors if n not in visible]:
            del self.colors[n]
        for n, _ in apps:
            if n not in self.colors:
                used_slots = set(self.colors.values())
                self.colors[n] = next(i for i in range(len(SERIES)) if i not in used_slots)
        slices = [(f"app:{n}", n, g["mem"] * scale, (*SERIES[self.colors[n]], 1.0), n, g) for n, g in apps]
        othermem = sum(g["mem"] for _, g in other) * scale
        kernel = max(used - procsum * scale, 0)
        slices += [("other", f"Other apps ({len(other)})", othermem, (*GRAY_OTHER, 1.0), None, None),
                   ("kernel", "Kernel", kernel, (*GRAY_KERNEL, 1.0), None, None),
                   ("cache", "Disk cache", cache, (*CACHE, 1.0), None, None),
                   ("free", "Free", free, (*GOLD, 0.10), None, None)]
        self.donut.set_slices([s[:4] for s in slices])
        self.donut.center = ("in use", fmt_bytes(used), f"of {fmt_bytes(total)}")
        self.hero.set_text(f"{100 * (total - mi['MemAvailable']) / total:.0f}%")
        self.sub.set_text(f"{fmt_bytes(total)} installed  ·  {fmt_bytes(mi['MemAvailable'])} available")

        me = os.getuid()
        for r, (key, name, val, rgba, gname, g) in zip(self.lrows, slices):
            if r["arm"] and r.get("armed", (None,))[0] != gname:
                self.disarm(r)            # rows re-ranked under a pending "Close?": cancel it
            r["key"], r["group"] = key, (gname, g)
            r["sw"].set(rgba)
            r["nm"].set_text(name)
            r["sz"].set_text(fmt_bytes(val))
            r["eb"].set_tooltip_text(f"{name}: {fmt_bytes(val)} ({100 * val / total:.1f}% of RAM)")
            closable = bool(g) and gname not in self.PROTECTED and g["uids"] == {me}
            if closable:
                if not r["arm"]:
                    r["cl"].set_label(""); r["cl"].set_image(
                        Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
                    r["cl"].set_tooltip_text(f"Close {gname} (frees about {fmt_bytes(val)})")
                r["cl"].show()
            else:
                r["cl"].hide()
                r["cl"].set_tooltip_text(None)
            r["eb"].show()
            r["eb"].get_child().show_all()       # (show_all on the EventBox is a no-op: no_show_all)
        for r in self.lrows[len(slices):]:
            r["eb"].hide()

        st, sf = mi.get("SwapTotal", 0), mi.get("SwapFree", 0)
        self.swapbar.set_value((st - sf) / st if st else 0)
        self.swaplbl.set_text(f"{fmt_bytes(st - sf)} / {fmt_bytes(st)}")
        return False

    def legend_hover(self, key):
        for r in self.lrows:
            r["eb"].set_opacity(0.5 if key and r["key"] != key else 1.0)

    def disarm(self, r):
        r["arm"] = 0
        r.pop("armed", None)
        btn = r["cl"]
        btn.get_style_context().remove_class("confirm")
        btn.set_label("")
        btn.set_image(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))

    def on_close_app(self, btn, r):
        if r["arm"] == 0:                 # first click: ask (and pin the app being closed)
            gname, g = r["group"]
            if not g:
                return
            r["armed"] = (gname, g)
            r["arm"] = 1
            btn.set_image(None); btn.set_label("Close?")
            btn.get_style_context().add_class("confirm")
            GLib.timeout_add(3000, lambda: r["arm"] == 1 and self.disarm(r) and False)
            return
        gname, g = r["armed"]
        pids = g["pids"]
        if r["arm"] == 1:                 # second click: polite quit of the app's top processes
            roots = [p for p, pp in pids.items() if pp not in pids] or list(pids)
            for p in roots:
                try:
                    os.kill(p, signal.SIGTERM)
                except OSError:
                    pass
            r["arm"] = 2
            btn.set_label("…")
            self.flash(self.ramstatus, f"Asked {gname} to quit.", "dim", 4)

            def check():
                if r.get("armed", (None,))[0] != gname:
                    return False
                alive = [p for p in pids if os.path.exists(f"/proc/{p}")]
                if alive:
                    r["arm"] = 3
                    btn.set_label("Force")
                    btn.set_tooltip_text(f"{gname} is still running. Click to force it to quit.")
                else:
                    self.disarm(r)
                    self.flash(self.ramstatus, f"✓ {gname} closed.")
                    self.ram_async()
                return False
            GLib.timeout_add(3500, check)
        elif r["arm"] == 3:               # still alive: force
            for p in pids:
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
            self.disarm(r)
            self.flash(self.ramstatus, f"✓ {gname} force-closed.")
            GLib.timeout_add(600, lambda: self.ram_async() and False)

    CLEAR_SCRIPT = r"""
sync
echo 3 > /proc/sys/vm/drop_caches
awk 'NR>1 {print $1, $4, $5}' /proc/swaps | while read -r dev used prio; do
  avail=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
  if [ "$used" -gt 0 ] && [ "$avail" -gt $((used + 524288)) ]; then
    swapoff "$dev" && swapon -p "$prio" "$dev"
  fi
done
exit 0
"""

    def on_clear_ram(self, *a):
        self.busy = True                  # the password dialog takes focus; stay open
        self.clearbtn.set_sensitive(False)
        self.clearbtn.set_label("Clearing…")
        before = meminfo()

        def work():
            try:
                rc = subprocess.run(["pkexec", "/bin/sh", "-c", self.CLEAR_SCRIPT],
                                    capture_output=True, timeout=300).returncode
            except Exception:
                rc = -1
            GLib.idle_add(done, rc)

        def done(rc):
            self.busy = False
            self.clearbtn.set_sensitive(True)
            self.clearbtn.set_label("Clear RAM")
            self.present()
            if rc in (126, 127):
                self.flash(self.ramstatus, "Cancelled: no changes made.", "warn")
            elif rc != 0:
                self.flash(self.ramstatus, "Could not clear RAM (pkexec failed).", "warn")
            else:
                after = meminfo()
                c = lambda m: m["Buffers"] + m["Cached"] + m.get("SReclaimable", 0) - m.get("Shmem", 0)  # noqa: E731
                s = lambda m: m.get("SwapTotal", 0) - m.get("SwapFree", 0)  # noqa: E731
                msg = f"✓ Dropped {fmt_bytes(max(c(before) - c(after), 0))} of cache"
                moved = s(before) - s(after)
                msg += f" · moved {fmt_bytes(moved)} from swap back to RAM." if moved > 0 else " · swap was empty."
                self.flash(self.ramstatus, msg, "ok", 8)
            self.ram_async()
            return False
        threading.Thread(target=work, daemon=True).start()

    # ============================================================== Network
    def build_net(self):
        self.sub, self.hero = self.header("jinn-net", "Network")
        self.hero.get_style_context().remove_class("hero")
        self.hero.get_style_context().add_class("title")

        lg = Gtk.Box(spacing=18)
        self.netval = []
        for name, rgb in (("Download", DOWN), ("Upload", UP)):
            b = Gtk.Box(spacing=7)
            sw = Swatch(); sw.set((*rgb, 1.0))
            b.pack_start(sw, False, False, 0)
            b.pack_start(label(name, ("k",)), False, False, 0)
            v = label("", ("v",), chars=11)
            b.pack_start(v, False, False, 0)
            self.netval.append(v)
            lg.pack_start(b, False, False, 0)
        self.card.pack_start(lg, False, False, 0)

        self.graph = LiveGraph([("↓", DOWN), ("↑", UP)], fmt=fmt_rate, height=120, min_max=16 * 1024)
        for t, vals in read_hist("net", 2):
            self.graph.push(t, vals)
        self.card.pack_start(self.graph, False, False, 0)

        self.section("Connection")
        g1, self.nv = kv_grid(["Network", "Signal", "Band", "Link rate", "Latency", "Security"])
        self.card.pack_start(g1, False, False, 0)
        self.section("Addresses")
        g2, nv2 = kv_grid(["Public IP", "Location", "Provider", "Local IPv4", "IPv6", "Gateway",
                           "DNS", "MAC", "Since boot"], cols=1)
        self.nv.update(nv2)
        for k in nv2:
            nv2[k].set_selectable(True)
            nv2[k].set_can_focus(False)
            nv2[k].set_max_width_chars(40)
        self.card.pack_start(g2, False, False, 0)
        self.card.pack_start(Gtk.Separator(), False, False, 0)

        bb = Gtk.Box(spacing=8)
        self.dnsbtn = button("Flush DNS", "view-refresh-symbolic", cls=("jb", "primary"), cb=self.on_flush_dns)
        bb.pack_start(self.dnsbtn, False, False, 0)
        bb.pack_start(button("Copy IP", "edit-copy-symbolic", cb=self.on_copy_ip), False, False, 0)
        nb = button("", "preferences-system-network-symbolic",
                    cb=lambda *a: (subprocess.Popen(["nm-connection-editor"]), self.quit()))
        nb.set_tooltip_text("Network connections…")
        bb.pack_end(nb, False, False, 0)
        self.card.pack_start(bb, False, False, 0)
        self.netstatus = label("", ("ok", "small"))
        self.card.pack_start(self.netstatus, False, False, 0)

        self.iface, self.netprev, self.public = None, None, None
        self.net_details(first=True)
        self.net_tick()
        GLib.timeout_add(1000, self.net_tick)
        GLib.timeout_add(5000, self.net_details_async)
        threading.Thread(target=self.fetch_public, daemon=True).start()
        threading.Thread(target=self.ping, daemon=True).start()
        GLib.timeout_add(10000, lambda: threading.Thread(target=self.ping, daemon=True).start() or True)

    def net_tick(self):
        now = time.monotonic()
        rx = tx = 0
        if self.iface:
            try:
                rx = int(open(f"/sys/class/net/{self.iface}/statistics/rx_bytes").read())
                tx = int(open(f"/sys/class/net/{self.iface}/statistics/tx_bytes").read())
            except OSError:
                pass
        if self.netprev and self.netprev[3] == self.iface:
            dt = now - self.netprev[0]
            down = max(rx - self.netprev[1], 0) / dt
            up = max(tx - self.netprev[2], 0) / dt
            self.graph.push(now, [down, up])
            self.netval[0].set_text(fmt_rate(down))
            self.netval[1].set_text(fmt_rate(up))
        self.netprev = (now, rx, tx, self.iface)
        if self.iface:
            self.nv["Since boot"].set_text(f"↓ {fmt_bytes(rx)}   ↑ {fmt_bytes(tx)}")
        return True

    def gather_net(self):
        d = {}
        try:
            r = json.loads(run("ip", "-j", "route", "show", "default") or "[]")
            d["iface"] = r[0].get("dev") if r else None
            d["gateway"] = r[0].get("gateway", "—") if r else "—"
        except (ValueError, IndexError):
            d["iface"], d["gateway"] = None, "—"
        ifc = d["iface"]
        if not ifc:
            return d
        try:
            a = json.loads(run("ip", "-j", "addr", "show", "dev", ifc) or "[]")[0]
            d["mac"] = a.get("address", "—")
            v4 = [f"{x['local']}/{x['prefixlen']}" for x in a.get("addr_info", []) if x["family"] == "inet"]
            v6 = [x["local"] for x in a.get("addr_info", [])
                  if x["family"] == "inet6" and x.get("scope") == "global"]
            d["v4"] = ", ".join(v4) or "—"
            d["v6"] = v6[0] if v6 else "none"
        except (ValueError, IndexError, KeyError):
            pass
        dns = run("resolvectl", "dns", ifc).split(":", 1)
        d["dns"] = "  ".join(dns[1].split()[:2]) if len(dns) == 2 and dns[1].strip() else "—"
        d["wifi"] = None
        if os.path.isdir(f"/sys/class/net/{ifc}/wireless"):
            for line in run("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,RATE,FREQ,SECURITY,CHAN",
                            "dev", "wifi", "list", "ifname", ifc, "--rescan", "no").splitlines():
                f = [x.replace("\\:", ":") for x in re.split(r"(?<!\\):", line)]
                if f and f[0] == "*" and len(f) >= 7:
                    d["wifi"] = dict(zip(("in", "ssid", "signal", "rate", "freq", "sec", "chan"), f))
                    break
        else:
            try:
                d["speed"] = int(open(f"/sys/class/net/{ifc}/speed").read())
            except (OSError, ValueError):
                d["speed"] = None
        return d

    def net_details_async(self):
        threading.Thread(target=lambda: GLib.idle_add(self.net_apply, self.gather_net()), daemon=True).start()
        return True

    def net_details(self, first=False):
        self.net_apply(self.gather_net())

    def net_apply(self, d):
        changed = d.get("iface") != self.iface
        self.iface = d.get("iface")
        if not self.iface:
            self.sub.set_text("Not connected")
            self.hero.set_text("Offline")
            return False
        w = d.get("wifi")
        nv = self.nv
        if w:
            try:
                mhz = int(w["freq"].split()[0])
                band = "6 GHz" if mhz >= 5925 else "5 GHz" if mhz >= 4900 else "2.4 GHz"
                band += f"  ·  ch {w['chan']}"
            except (ValueError, IndexError):
                band = w["freq"]
            sig = int(w["signal"]) if w["signal"].isdigit() else 0
            q = "Excellent" if sig >= 75 else "Good" if sig >= 55 else "Fair" if sig >= 35 else "Weak"
            self.sub.set_text(f"Wi-Fi  ·  {self.iface}")
            self.hero.set_text(w["ssid"] or "Hidden network")
            nv["Network"].set_text(w["ssid"] or "Hidden")
            nv["Signal"].set_text(f"{sig}%  ·  {q}")
            nv["Band"].set_text(band)
            nv["Link rate"].set_text(w["rate"].replace("Mbit/s", "Mb/s"))
            nv["Security"].set_text(w["sec"] or "Open")
        else:
            self.sub.set_text(f"Wired  ·  {self.iface}")
            self.hero.set_text("Ethernet")
            nv["Network"].set_text("Ethernet")
            nv["Signal"].set_text("—"); nv["Band"].set_text("—"); nv["Security"].set_text("—")
            sp = d.get("speed")
            nv["Link rate"].set_text(f"{sp} Mb/s" if sp and sp > 0 else "—")
        nv["Local IPv4"].set_text(d.get("v4", "—"))
        nv["IPv6"].set_text(d.get("v6", "—"))
        nv["Gateway"].set_text(d.get("gateway", "—"))
        nv["DNS"].set_text(d.get("dns", "—"))
        nv["MAC"].set_text(d.get("mac", "—"))
        if DEMO:
            for k, v in (("Network", "Home-WiFi"), ("Local IPv4", "192.168.1.23/24"), ("IPv6", "2001:db8::23"),
                         ("Gateway", "192.168.1.1"), ("DNS", "192.168.1.1"), ("MAC", "02:00:00:aa:bb:cc")):
                nv[k].set_text(v)
            if w:
                self.hero.set_text("Home-WiFi")
        key = f"{self.iface} {d.get('gateway')}"
        if changed and self.public is not None and self.public.get("key") != key:
            threading.Thread(target=self.fetch_public, daemon=True).start()
        self.netkey = key
        return False

    def fetch_public(self, force=False):
        """Public IP + rough location from ipinfo.io (cached 10 min per network)."""
        cache = os.path.join(RUN, "public.json")
        key = getattr(self, "netkey", "")
        data = None
        try:
            c = json.load(open(cache))
            if not force and c.get("key") == key and time.time() - c.get("ts", 0) < 600:
                data = c
        except (OSError, ValueError):
            pass
        if data is None:
            GLib.idle_add(lambda: self.nv["Public IP"].set_text("looking up…") and False)
            try:
                req = urllib.request.Request("https://ipinfo.io/json", headers={"User-Agent": "curl/8"})
                j = json.load(urllib.request.urlopen(req, timeout=5))
                data = {"key": key, "ts": time.time(), "ip": j.get("ip", "?"),
                        "loc": ", ".join(x for x in (j.get("city"), j.get("region"), j.get("country")) if x),
                        "org": re.sub(r"^AS\d+\s+", "", j.get("org", "")) or "—"}
            except Exception:
                try:
                    ip = urllib.request.urlopen("https://api.ipify.org", timeout=5).read().decode().strip()
                    data = {"key": key, "ts": time.time(), "ip": ip, "loc": "—", "org": "—"}
                except Exception:
                    data = {"key": key, "ts": 0, "ip": "unavailable (offline?)", "loc": "—", "org": "—"}
            if data["ts"]:
                try:
                    json.dump(data, open(cache, "w"))
                except OSError:
                    pass
        if DEMO:
            data = dict(data, ip="203.0.113.42", loc="Example City, EX", org="Example ISP")
        self.public = data

        def apply():
            self.nv["Public IP"].set_text(data["ip"])
            self.nv["Location"].set_text(data["loc"] or "—")
            self.nv["Provider"].set_text(data["org"])
            return False
        GLib.idle_add(apply)

    def ping(self):
        out = run("ping", "-n", "-q", "-c", "3", "-i", "0.25", "-W", "1", "1.1.1.1", timeout=6)
        m = re.search(r"= [\d.]+/([\d.]+)/", out)
        loss = re.search(r"(\d+)% packet loss", out)
        txt = f"{float(m.group(1)):.0f} ms  (1.1.1.1)" if m else "no reply"
        if m and loss and loss.group(1) != "0":
            txt += f"  ·  {loss.group(1)}% loss"
        GLib.idle_add(lambda: self.nv["Latency"].set_text(txt) and False)

    def on_flush_dns(self, *a):
        def entries():
            m = re.search(r"Current Cache Size:\s*(\d+)", run("resolvectl", "statistics"))
            return int(m.group(1)) if m else None
        n = entries()
        r = subprocess.run(["resolvectl", "flush-caches"], capture_output=True, text=True)
        if r.returncode == 0:
            self.flash(self.netstatus, f"✓ DNS cache flushed" + (f": {n} cached entries cleared." if n else "."))
        else:
            self.flash(self.netstatus, f"Flush failed: {r.stderr.strip() or 'unknown error'}", "warn")

    def on_copy_ip(self, *a):
        ip = (self.public or {}).get("ip")
        if ip and ip[0].isdigit() or (ip and ":" in ip):
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(ip, -1)
            self.flash(self.netstatus, f"✓ Copied {ip}")
        else:
            self.flash(self.netstatus, "Public IP not known yet.", "warn")

    # ============================================================== window plumbing
    def on_win_draw(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    def place(self):
        self.set_opacity(0.0)
        self.show_all()
        disp = Gdk.Display.get_default()
        _, px, py = disp.get_default_seat().get_pointer().get_position()
        mon = disp.get_monitor_at_point(px, py).get_workarea()
        w, h = self.get_size()
        x = min(max(px - w // 2, mon.x + 6), mon.x + mon.width - w - 6)
        y = mon.y + 6 if py < mon.y + mon.height // 2 else mon.y + mon.height - h - 6
        self.move(x, y)
        self.present()
        t0 = time.monotonic()

        def fade():
            t = (time.monotonic() - t0) / 0.16
            self.set_opacity(ease(t))
            return t < 1
        GLib.timeout_add(12, fade)
        GLib.timeout_add(150, lambda: self.get_window() and self.get_window().focus(Gdk.CURRENT_TIME) and False)

    def quit(self, *a):
        try:
            with open(CLOSED, "w") as f:
                f.write(MODE)
        except OSError:
            pass
        try:
            if _words(PIDFILE)[:1] == [str(os.getpid())]:
                os.remove(PIDFILE)
        except OSError:
            pass
        Gtk.main_quit()


signal.signal(signal.SIGTERM, lambda *a: GLib.idle_add(Gtk.main_quit))
win = Popup()
win.connect("destroy", win.quit)
win.place()
Gtk.main()
