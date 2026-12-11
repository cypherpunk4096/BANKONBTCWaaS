#!/usr/bin/env python3
# ₿ANKON Launcher — a one-button GTK3 window to START / stop the ₿ANKON ₿TC WaaS UI.
# No terminal, no sudo. Press the big button.
import os
import sys
import json
import shutil
import signal
import subprocess
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib  # noqa: E402

APP = os.path.expanduser("~/bankon-tools/bankon-qt/bankon.sh")
LOG = os.path.expanduser("~/bankon-tools/bankon-qt/bankon.log")

ORANGE = "#F7931A"   # bitcoin orange — the launcher's highlight colour

CSS = b"""
decoration { border-radius: 12px; }   /* bottom corners rounded like the top */
window { background-color: #0e1116; }
label { color: #e6edf3; }
/* right-click / context menus and popovers: the global light label colour above made them white-on-white */
menu, .menu, .context-menu, popover, popover.background { background-color: #121a24; color: #e6edf3;
  border: 1px solid #14405c; }
menu menuitem, .context-menu menuitem, popover modelbutton { padding: 4px 12px; color: #e6edf3; }
menu menuitem label, .context-menu menuitem label, popover label { color: #e6edf3; }
menu menuitem:hover, .context-menu menuitem:hover, popover modelbutton:hover { background-color: #1d4a6b; }
menu menuitem:hover label, .context-menu menuitem:hover label { color: #ffffff; }
menu menuitem:disabled label, .context-menu menuitem:disabled label { color: #6b7b8b; }
menu separator, .context-menu separator { background-color: #14405c; min-height: 1px; }
menu accelerator { color: #8aa0b4; }
/* log-opacity slider: bitcoin-orange fill, raised round knob with depth */
scale.logfx trough { background-color: #1a2230; border: 1px solid #14405c; border-radius: 6px; min-height: 10px; }
scale.logfx highlight { background-color: #F7931A; border-radius: 6px;
  box-shadow: inset 0 1px 2px rgba(255,255,255,0.25); }
scale.logfx slider { background-color: #e8edf3; border: 2px solid #F7931A; border-radius: 999px;
  min-width: 20px; min-height: 20px;
  box-shadow: 0 2px 5px rgba(0,0,0,0.6), inset 0 1px 1px rgba(255,255,255,0.6); }
scale.logfx slider:hover { background-color: #ffffff; }
scale.logfx value { color: #F7931A; font-weight: 800; }
scale.res marks label, scale.res mark label { color: #8fb8d8; font-size: 12px; }
scale.res mark indicator { color: #14405c; }
button.logmini { border-radius: 8px; padding: 1px 8px; font-size: 11px;
  background-image: none; background-color: #10161f; color: #8fb8d8; border: 1px solid #14405c;
  box-shadow: 0 1px 3px rgba(0,0,0,0.5); }
button.logmini:hover { background-color: #14405c; color: #ffffff; }
button.viewon { background-image: none; background-color: #F7931A; color: #1a1200; font-weight: 800;
  border: 1px solid #b96f10; box-shadow: inset 0 2px 4px rgba(0,0,0,0.35); }   /* active view = pressed orange */
button { border-radius: 12px; margin: 2px;            /* corners equal + room for the shadow */
  box-shadow: 0 3px 7px rgba(0,0,0,0.55), 0 1px 2px rgba(0,0,0,0.45); }   /* outer DEPTH */
button.bankon { color: #0a2413; font-weight: 800; border: 2px solid #0b5d34;
  background-image: linear-gradient(to bottom, #1fc05c, #0f7a38);         /* START = raised green */
  box-shadow: 0 4px 9px rgba(0,0,0,0.6), inset 0 1px 0 rgba(255,255,255,0.25); }
button.bankon:hover { background-image: linear-gradient(to bottom, #27d96b, #14934a); }
button.bankon:disabled { background-image: none; background-color: #24352a;
                         color: #5a7a64; border-color: #2f4a3a; }
button.bankon-stop { font-weight: 800; font-size: 11px; padding: 1px 10px;
  background-image: linear-gradient(to bottom, #d63a41, #9e1c22);   /* STOP = raised red pill */
  border: 2px solid #7a1216;
  box-shadow: 0 2px 5px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.2); }
button.bankon-stop:hover { background-image: linear-gradient(to bottom, #ee4a52, #b5262d); }
button.bankon-stop:disabled { background-image: none; background-color: #3a2426; border-color: #4a2a2c; }
button.bankon-stop label { color: #2b0405;                            /* white boundary around the text */
  text-shadow: -1px -1px 0 #ffffff, 1px -1px 0 #ffffff, -1px 1px 0 #ffffff, 1px 1px 0 #ffffff,
               -1px 0 0 #ffffff, 1px 0 0 #ffffff, 0 -1px 0 #ffffff, 0 1px 0 #ffffff; }
button.core { color: #1a1200; font-weight: 700; font-size: 10px; padding: 1px 8px;
  background-image: linear-gradient(to bottom, #ffa62e, #d97f0a);   /* Core = raised orange */
  border: 1px solid #b96a06; border-radius: 8px;
  box-shadow: 0 2px 5px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.25); }
button.core:hover { background-image: linear-gradient(to bottom, #ffb954, #ef9312); }
button.bankon-close { font-weight: 800; font-size: 11px; padding: 1px 10px;
  background-image: linear-gradient(to bottom, #3a4a5c, #1d2936);   /* CLOSE = raised slate */
  border: 2px solid #0e1620; color: #ffffff;
  text-shadow: 0 0 3px rgba(0,0,0,0.9), 0 1px 2px rgba(0,0,0,0.8);  /* crisp white X, dark edge */
  box-shadow: 0 2px 5px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.18); }
button.bankon-close:hover { background-image: linear-gradient(to bottom, #4d6078, #2a3a4c);
  border-color: #00BFFF;
  box-shadow: 0 2px 7px rgba(0,191,255,0.45), inset 0 1px 0 rgba(255,255,255,0.25); }
button.ice { color: #04222e; font-weight: 700; font-size: 10px; padding: 1px 8px;
  background-image: linear-gradient(to bottom, #6fd8ff, #1899d6);   /* ICE = raised ice-blue */
  border: 1px solid #0c5c80; border-radius: 8px;
  box-shadow: 0 2px 5px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.35); }
button.ice:hover { background-image: linear-gradient(to bottom, #93e2ff, #2ab0ef); }
button.uninstall { background-image: none; background-color: transparent; color: #8a5a5a;
                   font-size: 10px; padding: 1px 8px; border: 1px solid #4a2a2c;
                   box-shadow: 0 1px 3px rgba(0,0,0,0.4); }
button.uninstall:hover { background-color: #c0262d; color: #fff; }
/* pressed-in look while the thing it starts is RUNNING - sinks BELOW the surface */
button.running, button.running:hover { background-image: none;
  box-shadow: inset 0 4px 10px rgba(0,0,0,0.75), inset 0 -1px 0 rgba(255,255,255,0.08),
              0 1px 2px rgba(0,0,0,0.3);
  background-color: #0a4a24; border-color: #06371b; color: #bfe8cd; }
button.core.running, button.core.running:hover { background-image: none;
  box-shadow: inset 0 3px 8px rgba(0,0,0,0.7), 0 1px 2px rgba(0,0,0,0.3);
  background-color: #8a500c; border-color: #5f3806; color: #ffd9a0; }
/* VIEW typography - the window carries view-s / view-m / view-l; full picks one from the screen */
/* S mobile: one column, thumb-sized (>=44px) tap targets, legible at arm's length */
window.view-s label { font-size: 14px; }
window.view-s button { min-height: 44px; border-radius: 14px; }
window.view-s button.logmini, window.view-s button.core, window.view-s button.ice,
window.view-s button.bankon-stop, window.view-s button.bankon-close { font-size: 13px; padding: 4px 10px; }
/* M desktop: the stock sizes above - nothing to override */
/* L television: a 10-foot UI - read from the couch, driven by a remote or a trackpad */
/* sizes (font-size / min-height) come from _tv_css, scaled to the screen - only shape lives here */
window.view-l button { border-radius: 16px; }
window.view-l button.core, window.view-l button.ice, window.view-l button.bankon-stop,
window.view-l button.bankon-close, window.view-l button.uninstall { padding: 8px 18px; }
window.view-l button.logmini { padding: 4px 14px; }
window.view-l scale.logfx slider { min-width: 32px; min-height: 32px; }
window.view-l scale.logfx trough { min-height: 16px; }
"""


def apply_style():
    prov = Gtk.CssProvider()
    prov.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


BITCOIND = os.path.expanduser("~/bitcoin-31.0/bin/bitcoind")
BITCOIN_CLI = os.path.expanduser("~/bitcoin-31.0/bin/bitcoin-cli")


def _pids(pattern, exact=False):
    try:
        out = subprocess.run(["pgrep", "-x" if exact else "-f", pattern],
                             capture_output=True, text=True).stdout
        return [int(x) for x in out.split()]
    except Exception:
        return []


def bankon_pids():
    return _pids("bankon_qt.py")


def core_pids():
    return _pids("bitcoind", exact=True)


class Launcher:
    def __init__(self):
        apply_style()
        w = Gtk.Window(title="₿ANKON Launcher")
        w.set_border_width(18)
        w.set_default_size(340, 260)
        w.connect("destroy", Gtk.main_quit)

        self.win = w
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.vbox = box
        w.add(box)

        title = Gtk.Label()
        title.set_markup(f"<b><span foreground='{ORANGE}'>₿ANKON ₿TC</span></b> — "
                         f"the wallet you can <span foreground='{ORANGE}'>₿ANKON</span>")
        tbox = Gtk.EventBox(); tbox.add(title); tbox.set_above_child(False)
        tbox.set_tooltip_text("Double-click: dock onto the console in small mode (and the docking directions) · double-click again: undock")
        tbox.connect("button-press-event", self._title_click)
        box.pack_start(tbox, False, False, 0)
        self._title_widget = title

        # START button with ✖ close INSIDE it; the red STOP sits OUTSIDE, right-adjacent,
        # at 1/7 of START's width. Both appear when ₿ANKON starts and persist while it runs.
        hrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.start = Gtk.Button()
        self.start.get_style_context().add_class("bankon")
        srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.start_lbl = Gtk.Label()
        self.start_lbl.set_markup(f"▶   START <span foreground='{ORANGE}' weight='800'>₿ANKON</span>")
        srow.pack_start(self.start_lbl, True, True, 0)
        self.close_btn = Gtk.Button(label="✖ close")  # stop ₿ANKON *and* close this launcher
        self.close_btn.get_style_context().add_class("bankon-close")
        self.close_btn.set_no_show_all(True)
        self.close_btn.set_tooltip_text("Stop ₿ANKON and close the launcher")
        self.close_btn.connect("clicked", self.on_close)
        srow.pack_end(self.close_btn, False, False, 0)
        self.start.add(srow)
        self._start_h = 56                            # per-view START height (S 64 · M 56 · L 100)
        self.start.set_size_request(-1, self._start_h)
        self.start.connect("clicked", self.on_start)
        hrow.pack_start(self.start, True, True, 0)
        self.stop = Gtk.Button(label="■\nstop")
        self.stop.get_style_context().add_class("bankon-stop")
        self.stop.set_no_show_all(True)               # hidden until ₿ANKON is running
        self.stop.set_tooltip_text("Stop ₿ANKON (launcher stays open)")
        self.stop.connect("clicked", self.on_stop)
        # keep STOP at 1/7 of START's actual width, same height
        self.start.connect("size-allocate",
                           lambda _w, a: self.stop.set_size_request(max(44, a.width // 7), self._start_h))
        hrow.pack_start(self.stop, False, False, 0)
        box.pack_start(hrow, False, False, 0)

        # ₿itcoin Core — deliberately small (~10% the size of START), under the main button
        crow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.core = Gtk.Button(label="⛓ core")
        self.core.get_style_context().add_class("core")
        self.core.set_size_request(90, 22)
        self.core.connect("clicked", self.on_core)
        crow.pack_start(self.core, False, False, 0)
        self.ice = Gtk.Button(label="🧊 ICE")
        self.ice.get_style_context().add_class("ice")
        self.ice.set_size_request(70, 22)
        self.ice.set_tooltip_text("Open the ICE controller — thermal + radio kill switch (AIRGAP)")
        self.ice.connect("clicked", self.on_ice)
        crow.pack_start(self.ice, False, False, 0)
        self._crow_spacer = Gtk.Label()
        crow.pack_start(self._crow_spacer, True, True, 0)   # spacer keeps it left + small
        self.crow = crow
        self.uninst = Gtk.Button(label="🗑 uninstall ₿ANKON")
        self.uninst.get_style_context().add_class("uninstall")
        self.uninst.connect("clicked", self.on_uninstall)
        crow.pack_end(self.uninst, False, False, 0)
        box.pack_start(crow, False, False, 0)

        self.status = Gtk.Label(label="…")
        box.pack_start(self.status, False, False, 0)

        # live log accordions — the actual logs, not pointers to them.
        # Packed WITHOUT expand: they claim window space only while open (see _on_expand).
        self.logx, self.logview = self._log_expander("📜 ₿ANKON logs (bankon.log)")
        box.pack_start(self.logx, False, False, 0)
        self.corelogx, self.corelogview = self._log_expander("⛓ ₿itcoin Core logs (debug.log)")
        box.pack_start(self.corelogx, False, False, 0)
        # transparency / brightness slider for BOTH log displays (orange fill + raised knob)
        self.fxrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.fxrow.pack_start(Gtk.Label(label="🔅"), False, False, 0)
        self.logfx = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 20, 100, 5)
        self.logfx.set_value(100); self.logfx.set_draw_value(True); self.logfx.set_value_pos(Gtk.PositionType.RIGHT)
        self.logfx.set_tooltip_text("🔆 brightness ↔ 🌑 blackness — toward black the log panels dim AND turn transparent.\n"
                                    "Starts at 100 % brightness. With 🖥 + console on, the ₿ANKON console window follows\n"
                                    "(its opacity never goes below 40 %, so it cannot vanish).")
        self.logfx.get_style_context().add_class("logfx")
        self.logfx.connect("value-changed", self._apply_logfx)
        self.fxrow.pack_start(self.logfx, True, True, 0)
        self.fxrow.pack_start(Gtk.Label(label="🔆"), False, False, 0)
        self.fx_console = Gtk.CheckButton(label="🖥 + console")
        self.fx_console.set_tooltip_text("Apply this brightness ↔ blackness setting to the ₿ANKON console window too "
                                         "(window opacity, floor 40 %). Off = the console back to fully opaque. Remembered.")
        self.fx_console.set_active(bool(self._prefs().get("fx_console", False)))
        self.fx_console.connect("toggled", self._on_fx_console)
        self.fxrow.pack_start(self.fx_console, False, False, 0)
        self._fx_wid = None; self._fx_tid = None
        box.pack_start(self.fxrow, False, False, 0)

        # ⚙ CORE RESOURCES — one dial for how much of this machine ₿itcoin Core may use.
        # Live at once (no restart): CPU cores, CPU quota, network pause at ⏸. Written to
        # bitcoin.conf for the next restart: dbcache, par, peers, mempool, RPC threads.
        # Backend: bankon-core-resources.py (shared with I.C.E.'s autonomous backoff).
        self.resrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.resrow.pack_start(Gtk.Label(label="⛓⚙"), False, False, 0)
        self.res = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 4, 1)
        self.res.set_draw_value(False); self.res.set_round_digits(0)
        for i, m in enumerate(("⏸", "🐢", "⚖", "🚀", "🔥")):
            self.res.add_mark(i, Gtk.PositionType.BOTTOM, m)
        self.res.get_style_context().add_class("logfx"); self.res.get_style_context().add_class("res")
        self.res.set_tooltip_text("₿itcoin Core resources — ⏸ pause · 🐢 quiet · ⚖ balanced · 🚀 normal · 🔥 full (your own bitcoin.conf)\n"
                                  "Live at once: CPU cores, CPU quota, network pause.\n"
                                  "Written to bitcoin.conf for the next restart: dbcache, par, peers, mempool, RPC threads — press ↻ apply.")
        self.res.connect("value-changed", self._on_res)
        self.resrow.pack_start(self.res, True, True, 0)
        self.res_lbl = Gtk.Label(label="…"); self.res_lbl.set_xalign(0)
        self.resrow.pack_start(self.res_lbl, False, False, 0)
        self.res_apply = Gtk.Button(label="↻ apply")
        self.res_apply.get_style_context().add_class("logmini")
        self.res_apply.set_tooltip_text("Restart ₿itcoin Core now so the bitcoin.conf levers take effect")
        self.res_apply.connect("clicked", self._on_res_apply)
        self.resrow.pack_start(self.res_apply, False, False, 0)
        box.pack_start(self.resrow, False, False, 0)

        # DOCK / CALL — window choreography between the ₿UTTON and the Overview
        self.wmrow = Gtk.Box(spacing=6)
        dk = self.dock_btn = Gtk.Button(label="⚓ DOCK")
        dk.set_tooltip_text("Click: DOCK to the console's footer and STAY docked — the ₿UTTON follows the console as it moves "
                            "or resizes · click again (⚓ DOCKED) or drag the ₿UTTON away to undock · Hold: console behind. Remembered.")
        dk.get_style_context().add_class("logmini")
        # two-mode gesture: short click vs press-and-hold (≥550 ms) — handled on press/release
        dk.connect("pressed", self._dock_pressed)
        dk.connect("released", self._dock_released)
        self.wmrow.pack_start(dk, True, True, 0)
        cl = Gtk.Button(label="📞 CALL")
        cl.set_tooltip_text("Bring ₿ANKON here, then dock")
        cl.get_style_context().add_class("logmini"); cl.connect("clicked", self.on_call)
        self.wmrow.pack_start(cl, True, True, 0)
        box.pack_start(self.wmrow, False, False, 0)

        # VIEW switcher — visible in EVERY view (fullscreen always has a way back)
        vrow = Gtk.Box(spacing=4)
        vrow.pack_start(Gtk.Label(label="view"), False, False, 0)
        self._viewbtns = {}
        for txt, mode, tip in (("📱 S", "s", "Mobile — one column, thumb-sized buttons, the essential choices"),
                               ("🖥 M", "m", "Desktop — buttons, tools and the log accordions"),
                               ("📺 L", "l", "Television — 10-foot layout: big type, big targets, live logs"),
                               ("⛶ full", "x", "Fullscreen on whatever device this is — typography follows the screen")):
            b = Gtk.Button(label=txt)
            b.set_tooltip_text(tip)
            b.get_style_context().add_class("logmini")
            b.connect("clicked", lambda _b, mo=mode: self._set_view(mo))
            self._viewbtns[mode] = b
            vrow.pack_start(b, True, True, 0)
        box.pack_start(vrow, False, False, 0)

        cpr = Gtk.Label()
        cpr.set_markup("<span foreground='#5a6b7b' size='8000'>© 2026 ₿ANKON — all rights preserved</span>")
        box.pack_end(cpr, False, False, 0)

        grip_row = Gtk.Box(); grip_row.pack_start(Gtk.Label(), True, True, 0)
        grip = Gtk.EventBox(); gl = Gtk.Label(); gl.set_markup("<span foreground='#5a6b7b' size='13000'>⇲</span>"); grip.add(gl)
        grip.set_tooltip_text("Pull this corner diagonally: width AND height together (under-dock keeps your size; widen to the screen edge)")
        grip.connect("realize", lambda g: g.get_window().set_cursor(Gdk.Cursor.new_from_name(Gdk.Display.get_default(), "se-resize")))
        grip.connect("button-press-event", lambda _g, e: (self.win.begin_resize_drag(Gdk.WindowEdge.SOUTH_EAST, e.button,
                                                                                    int(e.x_root), int(e.y_root), e.time), True)[1])
        grip_row.pack_end(grip, False, False, 0); box.pack_end(grip_row, False, False, 0)
        w.connect("configure-event", self._on_configure)
        w.show_all()
        self._apply_logfx(self.logfx)          # pin the dark log background from launch
        self._res_load()                       # read the resource dial's state (hides ↻ apply unless pending)
        GLib.timeout_add_seconds(30, self._res_load)
        self._set_view("m")                    # desktop is the launch view
        self.refresh()
        GLib.timeout_add(1500, self.refresh)

    def on_core(self, _b):
        if core_pids():
            # Core is running — this press means STOP (graceful bitcoin-cli stop)
            try:
                subprocess.Popen([BITCOIN_CLI, "stop"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.status.set_text("Stopping ₿itcoin Core (graceful)…")
                self.corelogx.set_expanded(True)      # watch the shutdown in debug.log
            except Exception as e:
                self.status.set_text(f"Core stop failed: {e}")
            return
        try:
            subprocess.Popen([BITCOIND], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            self.status.set_text("Starting ₿itcoin Core…")
            self.corelogx.set_expanded(True)          # watch the boot in debug.log
        except Exception as e:
            self.status.set_text(f"Core start failed: {e}")

    def on_start(self, _b):
        if bankon_pids():
            self.status.set_text("₿ANKON is already running.")
            return
        env = dict(os.environ)
        env.setdefault("QT_OPENGL", "software")
        try:
            with open(LOG, "w") as log:
                subprocess.Popen(["bash", APP], stdout=log, stderr=subprocess.STDOUT,
                                 env=env, start_new_session=True)
            self.status.set_text("Starting ₿ANKON…")
            self.logx.set_expanded(True)          # show the boot log as it happens
        except Exception as e:
            self.status.set_text(f"Failed: {e}")

    def on_stop(self, _b):
        pids = bankon_pids()
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except Exception:
                pass
        self.status.set_text("Stopping…" if pids else "Not running.")

    PREFS = os.path.expanduser("~/.config/BANKON/launcher.json")

    def _prefs(self):
        try:
            with open(self.PREFS) as f: return json.load(f)
        except Exception: return {}

    def _save_pref(self, k, v):
        d = self._prefs(); d[k] = v
        try:
            os.makedirs(os.path.dirname(self.PREFS), exist_ok=True)
            with open(self.PREFS, "w") as f: json.dump(d, f)
        except Exception: pass

    def _console_wid(self):
        """X window id of the ₿ANKON console (Qt) — by WM_CLASS, so the launcher itself is never matched."""
        try:
            out = subprocess.run(["wmctrl", "-lx"], capture_output=True, text=True, timeout=3).stdout
            for ln in out.splitlines():
                parts = ln.split(None, 3)
                if len(parts) >= 3 and parts[2].startswith("bankon_qt.py"): return parts[0]
        except Exception: pass
        return None

    def _console_opacity(self, frac=None):
        """Set (or, frac=None, clear) _NET_WM_WINDOW_OPACITY on the console window. Debounced by the caller."""
        wid = self._console_wid(); self._fx_wid = wid
        if not wid: return False
        try:
            if frac is None or frac >= 0.999:
                subprocess.run(["xprop", "-id", wid, "-remove", "_NET_WM_WINDOW_OPACITY"], timeout=3, capture_output=True)
            else:
                op = 0.40 + 0.60 * max(0.0, min(1.0, (frac - 0.20) / 0.80))     # slider 20…100 → opacity 40…100 %
                subprocess.run(["xprop", "-id", wid, "-f", "_NET_WM_WINDOW_OPACITY", "32c", "-set",
                                "_NET_WM_WINDOW_OPACITY", str(int(op * 0xFFFFFFFF))], timeout=3, capture_output=True)
        except Exception: pass
        return False

    def _fx_console_schedule(self):
        if self._fx_tid: GLib.source_remove(self._fx_tid)
        frac = self.logfx.get_value() / 100.0 if self.fx_console.get_active() else None
        self._fx_tid = GLib.timeout_add(150, lambda: (setattr(self, "_fx_tid", None), self._console_opacity(frac))[1])

    def _on_fx_console(self, btn):
        self._save_pref("fx_console", btn.get_active())
        self._fx_console_schedule()

    def _apply_logfx(self, scale):
        if getattr(self, "fx_console", None) is not None and self.fx_console.get_active():
            self._fx_console_schedule()
        # TRANSPARENCY is the effect; brightness is only a minor augment. The text colour stays in
        # a readable mid-grey band and the background is PINNED dark — never a white-out.
        frac = scale.get_value() / 100.0
        for v in (getattr(self, "logview", None), getattr(self, "corelogview", None)):
            if v is None:
                continue
            v.set_opacity(frac)                                   # primary: fade the whole panel
            lo, hi = 0x8a, 0xc8                                   # minor: dim grey → soft light grey
            g = int(lo + (hi - lo) * frac)
            css = ("textview, textview text {{ background-color: #0a0f16; }} "
                   "textview text {{ color: #{0:02x}{1:02x}{2:02x}; }}"
                   .format(g, min(255, g + 6), min(255, g + 12))).encode()
            prov = getattr(v, "_fxprov", None)
            if prov is None:
                prov = Gtk.CssProvider(); v.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)
                v._fxprov = prov
            try: prov.load_from_data(css)
            except Exception: pass
    # ── ⚙ core resources dial ─────────────────────────────────────────────────────────────
    RES_TOOL = os.path.expanduser("~/bankon-tools/bankon-core-resources.py")
    RES_NAMES = ("⏸ pause", "🐢 quiet", "⚖ balanced", "🚀 normal", "🔥 full")

    def _res_run(self, *args, done=None):
        """Run the resources tool off the UI thread; hand its JSON to done() on the UI thread."""
        import threading
        def work():
            try:
                out = subprocess.run([sys.executable, self.RES_TOOL, *args],
                                     capture_output=True, text=True, timeout=700).stdout
                d = json.loads(out or "{}")
            except Exception as e:
                d = {"error": str(e)}
            if done:
                GLib.idle_add(done, d)
        threading.Thread(target=work, daemon=True).start()

    def _res_load(self):
        self._res_run("get", done=self._res_show)
        return True                                       # keep the periodic refresh alive

    def _res_show(self, d):
        esc = GLib.markup_escape_text
        if "error" in d:
            self.res_lbl.set_markup(f"<span foreground='#f85149' size='small'>resources: {esc(d['error'])}</span>")
            return False
        lvl = int(d.get("level", 4))
        self._res_sync = True
        try: self.res.set_value(lvl)
        finally: self._res_sync = False
        bits = [self.RES_NAMES[lvl]]
        if d.get("running") and d.get("affinity"): bits.append(f"cores {d['affinity']}")
        q = (d.get("unit") or {}).get("CPUQuotaPerSecUSec")
        if q and q != "infinity": bits.append(f"cpu {q}")
        pend = bool(d.get("pending_restart"))
        if pend: bits.append("↻ restart to apply conf")
        self.res_lbl.set_markup(f"<span foreground='{'#F7931A' if pend else '#8fb8d8'}' size='small'>{esc(' · '.join(bits))}</span>")
        self.res_apply.set_visible(pend)
        return False

    def _on_res(self, scale):
        if getattr(self, "_res_sync", False):
            return
        lvl = int(round(scale.get_value()))
        if getattr(self, "_res_tid", None):                # debounce: apply once the knob settles
            GLib.source_remove(self._res_tid)
        self._res_tid = GLib.timeout_add(500, self._res_commit, lvl)

    def _res_commit(self, lvl):
        self._res_tid = None
        self.res_lbl.set_markup(f"<span foreground='#8fb8d8' size='small'>applying {GLib.markup_escape_text(self.RES_NAMES[lvl])}…</span>")
        # show the result in the caption for a moment, then fall back to the live state
        self._res_run("set", str(lvl), done=lambda d: (self._res_show_set(d),
                                                       GLib.timeout_add(4000, lambda: self._res_load() and False)) and False)
        return False

    def _res_show_set(self, d):
        if "error" in d:
            return self._res_show(d)
        parts = [f"{d.get('icon', '')} {d.get('name', '')}".strip()]
        if d.get("cores"): parts.append(f"{d['cores']} core{'s' if d['cores'] != 1 else ''} live")
        if d.get("cpu_quota") and d["cpu_quota"] != "unavailable": parts.append(f"quota {d['cpu_quota']}")
        if d.get("network"): parts.append(f"net {d['network']}")
        if d.get("conf"): parts.append(d["conf"])
        self.res_lbl.set_markup(f"<span foreground='#F7931A' size='small'>{GLib.markup_escape_text(' · '.join(parts))}</span>")
        return False

    def _on_res_apply(self, _b):
        self.status.set_text("⚙ restarting ₿itcoin Core to apply the resource levers (graceful stop can take a minute)…")
        self.corelogx.set_expanded(True)
        self._res_run("restart", done=lambda d: (self.status.set_text("⚙ " + str(d.get("restart", d))), self._res_load()) and False)

    def _log_expander(self, label):
        x = Gtk.Expander()
        x.set_label(label)
        view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        sw = Gtk.ScrolledWindow()
        sw.set_min_content_height(120)
        sw.add(view)
        # toolbar inside the accordion: copy the log + three display sizes (S / M / ⛶ max)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        bar = Gtk.Box(spacing=4)
        for txt, tip, cb in (("⛶", "Maximize the log display (and the window)", lambda _b, s=sw: self._log_size(s, "x")),
                             ("M", "Medium log display", lambda _b, s=sw: self._log_size(s, "m")),
                             ("S", "Regular small log display", lambda _b, s=sw: self._log_size(s, "s")),
                             ("⧉ Copy", "Copy the visible log to the clipboard", lambda _b, v=view: self._copy_log(v))):
            b = Gtk.Button(label=txt)
            b.set_tooltip_text(tip)
            b.get_style_context().add_class("logmini")
            b.connect("clicked", cb)
            bar.pack_end(b, False, False, 0)
        inner.pack_start(bar, False, False, 0)
        inner.pack_start(sw, True, True, 0)
        x.add(inner)
        x._sw = sw                      # view modes size the log panes through this
        x.connect("notify::expanded", self._on_expand)
        return x, view

    # ── window VIEW modes: 📱 S mobile · 🖥 M desktop · 📺 L television · ⛶ full (whatever device) ──
    VIEW_CLASSES = ("view-s", "view-m", "view-l")

    def _monitor(self):
        """(width, height) in px of the monitor the launcher sits on; 1920×1080 when unknown."""
        return self._monitor_geom()[:2]

    def _monitor_geom(self):
        """(width, height, x, y) of that monitor — x/y is its origin on the global screen."""
        try:
            disp = Gdk.Display.get_default()
            gw = self.win.get_window()
            mon = disp.get_monitor_at_window(gw) if gw else disp.get_primary_monitor()
            g = mon.get_geometry()
            if g.width > 0 and g.height > 0:
                return g.width, g.height, g.x, g.y
        except Exception:
            pass
        return 1920, 1080, 0, 0

    def _tv_css(self, k):
        """📺 sizes that follow the screen (k = 1 at 1080p): the ONLY place L sizes are defined."""
        css = ("window.view-l label {{ font-size: {0}px; }} "
               "window.view-l button {{ min-height: {1}px; }} "
               "window.view-l button.core, window.view-l button.ice, window.view-l button.bankon-stop, "
               "window.view-l button.bankon-close, window.view-l button.uninstall {{ font-size: {2}px; }} "
               "window.view-l button.logmini {{ min-height: {3}px; font-size: {4}px; }} "
               "window.view-l textview, window.view-l textview text {{ font-size: {5}px; }}"
               .format(int(22 * k), int(48 * k), int(18 * k), int(38 * k), int(16 * k), int(17 * k))).encode()
        prov = getattr(self, "_tvprov", None)
        if prov is None:
            prov = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            self._tvprov = prov
        try:
            prov.load_from_data(css)
        except Exception:
            pass

    def _set_view(self, mode):
        self._mark_view(mode)
        logs = (self.logx, self.corelogx)
        extras = (self.fxrow, self.wmrow)
        mw, mh = self._monitor()
        # ⛶ full is fullscreen on WHATEVER device: its typography follows the screen it lands on
        typo = mode if mode != "x" else ("s" if mw < 700 else "l" if mw >= 1600 else "m")
        wctx = self.win.get_style_context()
        for c in self.VIEW_CLASSES:
            wctx.remove_class(c)
        wctx.add_class("view-" + typo)
        self.res_lbl.set_visible(typo != "s")          # mobile: the dial stays, its caption steps aside
        k = min(2.5, max(0.7, mh / 1080.0))           # TV scale: 1080p = 1.0, 4K = 2.0, 768-px laptop 0.7
        self._start_h = {"s": 64, "m": 56, "l": int(100 * k)}[typo]
        self.start.set_size_request(-1, self._start_h)
        if typo == "l":
            self._tv_css(k)
        mobile = typo == "s"
        # mobile: ⛓ core + 🧊 ICE stretch across the one column; the spacer + uninstall step aside
        for b in (self.core, self.ice):
            self.crow.set_child_packing(b, mobile, mobile, 0, Gtk.PackType.START)
        (self._crow_spacer.hide if mobile else self._crow_spacer.show)()
        (self.uninst.hide if mobile else self.uninst.show)()
        if mode != "x":
            self.win.unfullscreen(); self.win.unmaximize()
        if mode == "s":                 # 📱 mobile — the essential choices, one thumb-wide column
            for x in logs:
                x.set_expanded(False); x.hide()
            for w in extras:
                w.hide()
            GLib.idle_add(lambda: self.win.resize(min(390, mw - 20), 1) and False)
            self.status.set_text("view 📱 S mobile — essential choices, thumb-sized.")
        elif mode == "m":               # 🖥 desktop — tools + collapsed log accordions, natural size
            for x in logs:
                x.show(); self._log_size(x._sw, "s", window=False); x.set_expanded(False)
            for w in extras:
                w.show()
            GLib.idle_add(lambda: self._shrink() and False)
            self.status.set_text("view 🖥 M desktop.")
        elif mode == "l":               # 📺 television — big type, live logs, ~¾ of the screen, centred
            for x in logs:
                x.show(); self._log_size(x._sw, "l", window=False); x.set_expanded(True)
            for w in extras:
                w.show()
            tw, th = int(mw * 0.72), int(mh * (0.78 if mh >= 1000 else 0.92))
            _w, _h, ox, oy = self._monitor_geom()          # centre on THIS monitor (TV may not be at 0,0)
            self.win.resize(tw, th)
            self.win.move(ox + max(0, (mw - tw) // 2), oy + max(0, (mh - th) // 2))
            self.status.set_text("view 📺 L television — 10-foot layout; ⛶ fills the screen.")
        else:                           # ⛶ full — the view row stays: the way back
            for x in logs:
                x.show(); self._log_size(x._sw, "x", window=False); x.set_expanded(True)
            for w in extras:
                w.show()
            self.win.fullscreen()
            self.status.set_text(f"view ⛶ full on this {mw}×{mh} screen — 📱 / 🖥 / 📺 bring it back down.")
        self.load_log()

    def _copy_log(self, view):
        buf = view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(text, -1); cb.store()
        self.status.set_text(f"⧉ copied {len(text.splitlines())} log lines to the clipboard.")

    def _log_size(self, sw, mode, window=True):
        # S = regular small · M = medium · L = television pane · ⛶ = maximize (window grows too).
        # window=False: a VIEW is sizing the panes and owns the window state itself.
        if window and self._view == "x":
            # a per-log button pressed while ⛶ fullscreen: the window is ours again → M desktop
            self.win.unfullscreen(); self._mark_view("m")
        if mode in ("x", "l"):
            # the pane FILLS the window (expand packing while open) — the window is what's sized
            # to the screen, so keep the floor small: a 768-px laptop must not overflow, a TV fills
            sw.set_min_content_height(60)
            if window and mode == "x":
                self.win.maximize()
        else:
            sw.set_min_content_height({"s": 120}.get(mode, 340))   # S floor: both open still fit 768 px
            if window:
                self.win.unmaximize()
                GLib.idle_add(lambda: self._shrink() and False)   # shrink-to-fit

    def _mark_view(self, mode):
        # the view state + the pressed-orange switcher button, without re-laying the window out
        self._view = mode
        for m, b in self._viewbtns.items():
            ctx = b.get_style_context()
            (ctx.add_class if m == mode else ctx.remove_class)("viewon")

    # ── DOCK / CALL: window choreography with the ₿ANKON (Overview) window via wmctrl ──
    def _wm_list(self):
        if not shutil.which("wmctrl"):
            return []
        try:
            out = subprocess.run(["wmctrl", "-lG"], capture_output=True, text=True, timeout=5).stdout
        except Exception:
            return []
        wins = []
        for ln in out.splitlines():
            p = ln.split(None, 7)
            if len(p) >= 8:
                try:
                    wins.append({"id": p[0], "x": int(p[2]), "y": int(p[3]),
                                 "w": int(p[4]), "h": int(p[5]), "title": p[7]})
                except ValueError:
                    pass
        return wins

    def _find_overview(self):
        me = (self.win.get_title() or "").lower()
        best = None
        for w in self._wm_list():
            t = w["title"].lower()
            if "launcher" in t or t == me or ("bankon" not in t and "₿ankon" not in t):
                continue
            if "wallet as a service" in t:      # the Qt console's exact title — always preferred
                return w
            best = best or w                    # fallback: any other ₿ANKON window (browser tab etc.)
        return best

    def _dock_pos(self, qt):
        # DOCK position = the console's BOTTOM FOOTER: flush against the window's bottom
        # edge (the © status-bar / banner strip), horizontally centred on it — the ₿UTTON
        # parks ON the footer like a tug against a hull.
        bw, bh = self.win.get_size()
        return (max(0, qt["x"] + (qt["w"] - bw) // 2),
                max(0, qt["y"] + qt["h"] - bh - 4))

    # ── DOCK gesture: click = dock onto the banner · press-and-hold = summon console behind ──
    _DOCK_HOLD_MS = 550

    def _dock_pressed(self, _b):
        self._dock_held = False
        self._dock_timer = GLib.timeout_add(self._DOCK_HOLD_MS, self._dock_hold_fire)

    def _dock_hold_fire(self):
        self._dock_timer = None
        self._dock_held = True                 # swallow the click that follows this release
        self._summon_console_behind()
        return False

    def _dock_released(self, _b):
        if getattr(self, "_dock_timer", None):
            GLib.source_remove(self._dock_timer)
            self._dock_timer = None
        if not getattr(self, "_dock_held", False):
            self.on_dock(None)                 # short click → dock onto the banner field

    def _summon_console_behind(self):
        """Press-and-hold DOCK: bring the console window up BEHIND the ₿UTTON (deploying it
        first if it isn't running), keeping the ₿UTTON on top."""
        qt = self._find_overview()
        if qt is None:
            self.on_start(None)                # deploy; _await_console raises it behind + docks
            self.status.set_text("⚓ deploying…")
            self._await_console()
            return
        subprocess.run(["wmctrl", "-i", "-a", qt["id"]], check=False)   # raise the console…
        self.win.present()                                              # …₿UTTON back on top
        self.status.set_text("⚓ console behind · click DOCK to park")

    # ── STICKY DOCK: once docked, the ₿UTTON rides the console's footer — it follows every move/resize of the
    #    console; dragging the ₿UTTON away (or clicking ⚓ DOCKED) undocks; the console closing undocks. ──
    _FOLLOW_MS = 700

    def _shrink(self):
        """Shrink-to-fit — except while UNDER-docked, where the size is the user's (corner pull) and must hold."""
        if getattr(self, "_docked", False) and getattr(self, "_dock_mode", "footer") == "under": return False
        self.win.resize(1, 1); return False

    # ── DOCK MODES: footer (on the console's bottom strip) · under (below the console, ≥ its width, widen to the
    #    screen edge) · left · right · top. Drag the ₿UTTON to a console edge and let go → it snaps there. ──
    DOCK_ZONE = 56

    def _screen_w(self):
        return self._monitor_geom()[0] + self._monitor_geom()[2]

    def _mode_pos(self, qt, mode):
        bw, bh = self.win.get_size()
        if mode == "under":
            w = max(bw, qt["w"]); w = min(w, self._screen_w())
            x = min(qt["x"], max(0, self._screen_w() - w))
            return x, qt["y"] + qt["h"] + 2, w
        if mode == "left":  return max(0, qt["x"] - bw - 6), qt["y"], None
        if mode == "right": return qt["x"] + qt["w"] + 6, qt["y"], None
        if mode == "top":   return max(0, qt["x"] + (qt["w"] - bw) // 2), max(0, qt["y"] - bh - 40), None
        x, y = self._dock_pos(qt); return x, y, None

    def _zone(self, qt):
        """Which console edge the ₿UTTON was dropped on — the CLOSEST matching edge wins (None = not near one)."""
        bx, by = self.win.get_position(); bw, bh = self.win.get_size(); Z = self.DOCK_ZONE
        qx, qy, qw, qh = qt["x"], qt["y"], qt["w"], qt["h"]
        hover = bx < qx + qw and bx + bw > qx; vover = by < qy + qh and by + bh > qy
        cand = []
        if hover: cand.append((abs(by - (qy + qh)), "under"))
        if hover and by > qy: cand.append((abs((by + bh) - (qy + qh)), "footer"))
        if vover: cand += [(abs((bx + bw) - qx), "left"), (abs(bx - (qx + qw)), "right")]
        if hover: cand.append((max(0, abs((by + bh) - qy) - 30), "top"))
        cand = [c for c in cand if c[0] <= Z]
        return min(cand)[1] if cand else None

    def _on_configure(self, *_):
        if time.monotonic() < getattr(self, "_prog_until", 0): return False     # our own move/resize
        if getattr(self, "_settle_tid", None): GLib.source_remove(self._settle_tid)
        self._settle_tid = GLib.timeout_add(450, self._settled)
        return False

    def _settled(self):
        self._settle_tid = None
        qt = self._find_overview()
        if not qt: return False
        z = self._zone(qt)
        if z and (not getattr(self, "_docked", False) or z != getattr(self, "_dock_mode", None)):
            self._dock_mode = z; self._save_pref("dock_mode", z); self._park(qt)
            self._set_docked(True, f"⚓ dropped → docked {self.DOCK_NAMES[z]}")
        return False

    DOCK_NAMES = {"footer": "on the footer", "under": "under the console", "left": "left of the console",
                  "right": "right of the console", "top": "above the console"}

    DIRECTIONS = ("<b>⚓ Docking the ₿UTTON to the ₿ANKON console</b>\n"
                  "• <b>double-click this title</b> — small mode, docked on the console's footer · again — undock\n"
                  "• <b>drag and let go</b> at a console edge — it snaps: <b>footer</b> (inside the bottom strip) · "
                  "<b>under</b> (below the console, full width — widen on to the screen edge) · <b>left</b> · <b>right</b> · <b>top</b>\n"
                  "• <b>⇲ pull the corner</b> — width and height together; under-dock keeps your size\n"
                  "• docked, it <b>follows</b> the console's moves and resizes · drag it away or click <b>⚓ DOCKED</b> to undock\n"
                  "• the dock and its place are <b>remembered</b>; START / 📞 CALL re-dock when the console appears")

    def _title_click(self, _w, e):
        if e.type != Gdk.EventType._2BUTTON_PRESS: return False
        if getattr(self, "_docked", False):
            self._set_docked(False, "⚓ undocked (double-click the title to dock again)"); return True
        self._set_view("s")                                          # small mode first …
        self._dock_mode = "footer"; self._save_pref("dock_mode", "footer")
        GLib.timeout_add(250, lambda: (self.on_dock(None), False)[1])  # … then dock once it has shrunk
        pop = Gtk.Popover(); pop.set_relative_to(self._title_widget)
        lab = Gtk.Label(); lab.set_markup(self.DIRECTIONS); lab.set_line_wrap(True); lab.set_max_width_chars(70)
        lab.set_margin_start(10); lab.set_margin_end(10); lab.set_margin_top(8); lab.set_margin_bottom(8)
        pop.add(lab); lab.show(); pop.popup()
        GLib.timeout_add_seconds(12, lambda: (pop.popdown(), False)[1])
        return True

    def _set_docked(self, on, why=""):
        self._docked = on
        self._save_pref("docked", on)
        self.dock_btn.set_label("⚓ DOCKED" if on else "⚓ DOCK")
        ctx = self.dock_btn.get_style_context(); (ctx.add_class if on else ctx.remove_class)("viewon")
        if on and not getattr(self, "_follow_tid", None):
            self._follow_tid = GLib.timeout_add(self._FOLLOW_MS, self._follow)
        if not on and getattr(self, "_follow_tid", None):
            GLib.source_remove(self._follow_tid); self._follow_tid = None
        if why: self.status.set_text(why)

    def _park(self, qt):
        mode = getattr(self, "_dock_mode", None) or self._prefs().get("dock_mode", "footer")
        self._dock_mode = mode
        x, y, w = self._mode_pos(qt, mode)
        self._prog_until = time.monotonic() + 0.8                    # our move must not read as a user drop
        if w:                                                       # under: ≥ the console's width, height fits below it
            sh = self._monitor_geom()[1] + self._monitor_geom()[3]
            h = self.win.get_size()[1]; room = sh - y - 48
            if room >= 160 and h > room: h = room
            if (w, h) != tuple(self.win.get_size()): self.win.resize(w, h)
        self._dock_at = (x, y); self._dock_geo = (qt["x"], qt["y"], qt["w"], qt["h"])
        self._dock_grace = 3                                         # every park: our own move is not a user drag
        self.win.move(x, y)
        self._dock_size = tuple(self.win.get_size())

    def _follow(self):
        if not getattr(self, "_docked", False):
            self._follow_tid = None; return False
        bx, by = self.win.get_position(); at = getattr(self, "_dock_at", None)
        if getattr(self, "_dock_grace", 0):                        # the WM may nudge a parked window to keep it on
            self._dock_at = at = (bx, by)                          # screen — where it actually landed IS the dock
        if at and (abs(bx - at[0]) > 40 or abs(by - at[1]) > 40) and not getattr(self, "_dock_grace", 0):
            self._follow_tid = None; self._set_docked(False, "⚓ undocked — you moved the ₿UTTON (drop it on an edge to re-dock)")
            self._on_configure(); return False                       # …a drop on another edge re-docks there
        self._dock_grace = max(0, getattr(self, "_dock_grace", 0) - 1)
        qt = self._find_overview()
        if qt is None:
            self._follow_tid = None; self._set_docked(False, "⚓ console closed · undocked (DOCK re-docks when it is back)")
            self._save_pref("docked", True)            # …but remember the wish: it re-docks when the console returns
            return False
        if (qt["x"], qt["y"], qt["w"], qt["h"]) != getattr(self, "_dock_geo", None) or \
           (getattr(self, "_dock_mode", "") != "under" and tuple(self.win.get_size()) != getattr(self, "_dock_size", None)) or \
           (getattr(self, "_dock_mode", "") == "under" and self.win.get_size()[0] < qt["w"]):
            self._park(qt); self._dock_grace = 2      # our own move must not read as the user dragging us
        return True

    def on_dock(self, _b):
        if getattr(self, "_docked", False):
            self._set_docked(False, "⚓ undocked"); return
        qt = self._find_overview()
        if qt:
            self._park(qt); self._dock_grace = 2
            self.win.present()                             # ₿UTTON floats above the console
            self._set_docked(True, "⚓ docked — following the console")
        else:
            scr = Gdk.Screen.get_default()
            w, h = self.win.get_size()
            self.win.move(max(0, (scr.get_width() - w) // 2), max(0, scr.get_height() - h - 48))
            self.status.set_text("⚓ no ₿ANKON window · docked to the screen edge")

    def on_call(self, _b):
        bx, by = self.win.get_position()
        bw, _bh = self.win.get_size()
        qt = self._find_overview()
        if qt is None:
            # DEPLOY from the ₿UTTON: start the console; when its window appears it opens BEHIND
            # the ₿UTTON, and the ₿UTTON snaps to the DOCK position on top of it.
            self.on_start(None)
            self.status.set_text("📞 deploying…")
            self._await_console()
            return
        # bring the console TO the ₿UTTON: position it so the ₿UTTON sits at its right-hand side
        # (the DOCK relation), raise it, then put the ₿UTTON back on top.
        qx = max(0, bx + bw + 18 - qt["w"])
        qy = max(0, by - 42)
        subprocess.run(["wmctrl", "-i", "-r", qt["id"], "-e", f"0,{qx},{qy},-1,-1"], check=False)
        subprocess.run(["wmctrl", "-i", "-a", qt["id"]], check=False)
        self.win.present()                                 # console behind, ₿UTTON in front
        qt = self._find_overview() or qt
        self._park(qt); self._dock_grace = 2
        self._set_docked(True, "📞 here · docked — following the console")

    def _await_console(self, tries=30):
        # poll for the console window after a CALL-deploy; when it appears: console behind,
        # ₿UTTON moved to the DOCK position and presented on top.
        self._await_left = tries

        def _poll():
            qt = self._find_overview()
            if qt:
                subprocess.run(["wmctrl", "-i", "-a", qt["id"]], check=False)   # raise the console…
                self._park(qt); self._dock_grace = 2
                self.win.present()                                             # …₿UTTON on top, docked
                self._set_docked(True, "📞 here · docked — following the console")
                return False
            self._await_left -= 1
            if self._await_left <= 0:
                self.status.set_text("📞 no window yet · press DOCK when it is up")
                return False
            return True
        GLib.timeout_add(1000, _poll)

    def _on_expand(self, x, *_):
        # give an OPEN accordion the window's spare space; on close, fully compress
        # and hand the reclaimed space back to the display (shrink-to-fit)
        self.vbox.set_child_packing(x, x.get_expanded(), x.get_expanded(),
                                    0, Gtk.PackType.START)
        if not x.get_expanded() and getattr(self, "_view", "m") not in ("l", "x"):
            GLib.idle_add(lambda: self._shrink() and False)   # snaps to natural size (not on a TV/full window)
        self.load_log()

    @staticmethod
    def _tail(path, max_bytes=32768, lines=150):
        # read only the end of the file — debug.log can be tens of MB
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", errors="replace")
        return "\n".join(data.splitlines()[-lines:])

    def _fill(self, view, path, empty_hint):
        try:
            text = self._tail(path) or "(log is empty)"
        except Exception:
            text = empty_hint
        buf = view.get_buffer()
        if buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False) != text:
            buf.set_text(text)
            GLib.idle_add(lambda: view.scroll_to_iter(               # keep tailing the end
                buf.get_end_iter(), 0.0, False, 0.0, 1.0) and False)

    def _log_age_label(self):
        try:
            age = max(0, int(time.time() - os.path.getmtime(LOG)))
            ago = f"{age} s" if age < 90 else f"{age // 60} min" if age < 5400 else f"{age // 3600} h"
            hint = "" if age < 600 or not bankon_pids() else " · quiet (the app logs only warnings and events)"
            self.logx.set_label(f"📜 ₿ANKON logs (bankon.log) · written {ago} ago{hint}")
        except OSError:
            self.logx.set_label("📜 ₿ANKON logs (bankon.log) · no log yet")

    def load_log(self):
        self._log_age_label()
        if self.logx.get_expanded():
            self._fill(self.logview, LOG, "(no log yet — press START)")
        if self.corelogx.get_expanded():
            self._fill(self.corelogview, os.path.expanduser("~/.bitcoin/debug.log"),
                       "(no debug.log — has ₿itcoin Core ever run here?)")

    @staticmethod
    def _pressed(btn, on):
        ctx = btn.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("running")

    def on_close(self, _b):
        self.on_stop(_b)                  # stop ₿ANKON first…
        GLib.timeout_add(300, Gtk.main_quit)   # …then close the launcher (let SIGTERM land)

    ICE_APP = os.path.expanduser("~/ICE/ice.py")

    def on_ice(self, _b):
        import shutil
        if not os.path.exists(self.ICE_APP):
            self.status.set_text("ICE app not found at ~/ICE/ice.py")
            return
        term = (shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal")
                or shutil.which("xterm"))
        try:
            subprocess.Popen([term, "-e", self.ICE_APP] if term else [self.ICE_APP],
                             start_new_session=True)
            self.status.set_text("Opening ICE controller…")
        except Exception as e:
            self.status.set_text(f"ICE launch failed: {e}")

    def on_uninstall(self, _b):
        d = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.OK_CANCEL,
                              text="Completely uninstall ₿ANKON?")
        d.format_secondary_text(
            "This stops every ₿ANKON process and deletes ~/bankon-tools\n"
            "(code, services, node_modules, logs, desktop entries).\n\n"
            "₿itcoin Core, the blockchain, bitcoin.conf and ALL wallets\n"
            "are NOT touched — the node keeps running.\n\n"
            "This cannot be undone.")
        resp = d.run(); d.destroy()
        if resp == Gtk.ResponseType.OK:
            subprocess.Popen(
                ["bash", os.path.expanduser("~/bankon-tools/bankon-uninstall.sh")],
                start_new_session=True)
            Gtk.main_quit()

    def refresh(self, *_):
        pids = bankon_pids()
        cpids = core_pids()
        # buttons LOOK PRESSED while the thing they started is running
        self._pressed(self.start, bool(pids))
        self._pressed(self.core, bool(cpids))
        self.core.get_child().set_text("⛓ core ● stop" if cpids else "⛓ core ▶ start")
        self.core.set_tooltip_text("₿itcoin Core is running — press for graceful stop" if cpids
                                   else "Start bitcoind")
        if pids:                                          # START shows pressed RUNNING state
            self.start_lbl.set_markup(
                f"●   <span foreground='{ORANGE}' weight='800'>₿ANKON</span> RUNNING")
            self.stop.show()                              # the inner stop appears and persists
            self.close_btn.show()                         # …accompanied by ✕ close
        else:
            self.start_lbl.set_markup(
                f"▶   START <span foreground='{ORANGE}' weight='800'>₿ANKON</span>")
            self.stop.hide()
            self.close_btn.hide()
        parts = []
        parts.append(f"<span foreground='{ORANGE}'>● Core running</span> (pid {cpids[0]})" if cpids
                     else "<span foreground='#888'>○ Core stopped</span>")
        parts.append(f"<span foreground='{ORANGE}'>● ₿ANKON running</span> (pid {pids[0]})" if pids
                     else "<span foreground='#888'>○ ₿ANKON stopped</span>")
        self.status.set_markup("   ·   ".join(parts))
        self.stop.set_sensitive(bool(pids))
        self.load_log()                                   # live-tail while the accordion is open
        if pids and not getattr(self, "_docked", False) and self._prefs().get("docked") and not getattr(self, "_redock_tried", False):
            qt = self._find_overview()                    # remembered dock: ride the console once it is up
            if qt:
                self._redock_tried = True; self._park(qt); self._dock_grace = 2
                self._set_docked(True, "⚓ re-docked (remembered) — following the console")
        if not pids: self._redock_tried = False
        return True


def _single_launcher():
    """One launcher at a time: an flock on a runtime file. A second launch raises the first and exits."""
    import fcntl
    run = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    fh = open(os.path.join(run, f"bankon-launcher-{os.getuid()}.lock"), "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB); fh.write(str(os.getpid())); fh.flush()
        return fh                                        # keep the handle open for the life of the launcher
    except OSError:
        subprocess.run(["wmctrl", "-a", "₿ANKON Launcher"], check=False)
        print("₿ANKON Launcher is already running — brought it to the front; this copy exits.")
        sys.exit(0)


if __name__ == "__main__":
    _LOCK = _single_launcher()
    Launcher()
    Gtk.main()
