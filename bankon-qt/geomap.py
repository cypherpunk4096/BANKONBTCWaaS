"""geomap — the ₿ANKON world node explorer as ONE module: the 3D globe, flat map, flat-earth
(azimuthal) and 🔬 advanced views, the 🏠 node card and the 🪙 price card, packet comets.

Include / remove: the ₿ANKON toolbar's 🌍 toggle builds GeoMapTab on enable and destroys it on
disable (every timer stops). Drop it into another project: copy geomap.py + pricecard.py +
services/{geoip_service,geodesy,world_cities,world_borders,network_view,rpc_service,price_service}.py
(+ geoip/*.mmdb) and give it a node to read peers from. What flows through here is PUBLIC
network data (peer addresses, GeoLite2 places, the public price) — nothing private, never a key.

HOST CONTRACT — a shell can hand in its own versions with bind(**names); without bind() the
fallbacks below make the module self-sufficient:
    DISPLAY          {"mode": "human"|"scientific"}  the number-format switch
    spawn / spawn_fn off-UI-thread RPC / function runners
    anim_timer / anim_on   animation governor (thermal) — fallback: plain QTimer, always on
    fmt_bytes / fmt_rate / fmt_secs / link_quality / is_ip_literal / _now / _flow_frac / IDL_DENSE
"""
import math, re, statistics, time
from datetime import datetime, timezone
from decimal import Decimal

from PySide6 import QtWidgets, QtCore, QtGui

from services.rpc_service import rpc_cached, fetch_json, flag
from services.geoip_service import geolocate, asn as asn_lookup, WORLD, HAVE_GEOIP
from services.geodesy import (great_circle_points, azimuthal_equidistant, nearest_city, densify_latlon)
from services.world_cities import nearest_city_entry, ensure_full as cities_ensure_full
try:
    from services.world_borders import BORDERS as WORLD_BORDERS   # political overlay (NE 110m admin_0)
except Exception:                                                 # pragma: no cover
    WORLD_BORDERS = []
from services.network_view import known_nodes, network_asof, network_census
from services.precision import dec18, pct18, sci_int
from pricecard import DragCard, PriceCard

# ── host-contract FALLBACKS (bind() replaces any of these with the shell's own) ───────────────
DISPLAY = {"mode": "human"}

class _FnWorker(QtCore.QThread):
    done = QtCore.Signal(object); fail = QtCore.Signal(str)
    def __init__(self, fn): super().__init__(); self.fn = fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as e: self.fail.emit(str(e))
_ACTIVE = set()
def spawn_fn(fn, on_done=None, on_fail=None):
    w = _FnWorker(fn); _ACTIVE.add(w)
    if on_done: w.done.connect(on_done)
    if on_fail: w.fail.connect(on_fail)
    def _fin(): _ACTIVE.discard(w); w.deleteLater()
    w.finished.connect(_fin); w.start(); return w
def spawn(method, on_done=None, on_fail=None, params=None, timeout=15):
    """RPC off the UI thread: on_done(value, stale)."""
    return spawn_fn(lambda: rpc_cached(method, params, timeout),
                    (lambda r: on_done(*r)) if on_done else None, on_fail)
def anim_timer(owner, slot, base_ms):
    t = QtCore.QTimer(owner); t.timeout.connect(slot); t.start(int(base_ms)); return t
def anim_on(w):
    try: return w.isVisible() and not (w.window().windowState() & QtCore.Qt.WindowMinimized)
    except Exception: return False
def _now(): return datetime.now(timezone.utc).timestamp()
def fmt_bytes(n):
    if n is None: return "—"
    n = int(n)
    for unit, div in (("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if n >= div: return f"{n / div:.2f} {unit}"
    return f"{n} B"
def fmt_rate(bps):
    if bps is None: return "—"
    bps = int(bps)
    for unit, div in (("MiB/s", 1 << 20), ("KiB/s", 1 << 10)):
        if bps >= div: return f"{bps / div:.1f} {unit}"
    return f"{bps} B/s"
def fmt_secs(sec):
    if sec is None: return "—"
    s = max(0, int(sec))
    if s < 60: return f"{s}s"
    if s < 3600: return f"{s//60}m {s%60}s"
    if s < 86400: return f"{s//3600}h {(s%3600)//60}m"
    return f"{s//86400}d {(s%86400)//3600}h"
def link_quality(p):
    pt = p.get("pingtime") if isinstance(p, dict) else None
    if not pt: return 0.6
    return max(0.25, min(1.0, 1.0 - (pt * 1000 - 60) / 720))
_IP_RE = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$|^[0-9a-fA-F:]+$")
def is_ip_literal(s):
    return bool(s) and bool(_IP_RE.match(s)) and (":" in s or s.count(".") == 3)
def _flow_frac(bps):
    """ABSOLUTE flow scale (log): 0 at idle → 1 at ~1 MB/s."""
    return 0.0 if bps <= 0 else min(1.0, math.log10(1.0 + bps) / 6.0)
IDL = [(90, 180), (75, 180), (68.98, 191.03), (65.5, 191.03), (64, 180), (53, 180),
       (52.7, 170), (48, 180), (5, 180), (5, 210), (-11.5, 210), (-11.5, 180),
       (-43, 180), (-43, 187.5), (-51.5, 187.5), (-51.5, 180), (-90, 180)]
def _idl_dense(step=2.0):
    pts = []
    for (la1, lo1), (la2, lo2) in zip(IDL, IDL[1:]):
        n = max(1, int((abs(la2 - la1) + abs(lo2 - lo1)) / step))
        pts.extend((la1 + (la2 - la1) * i / n, lo1 + (lo2 - lo1) * i / n) for i in range(n))
    pts.append(IDL[-1])
    return pts
IDL_DENSE = _idl_dense()

def subsolar(ts=None):
    """(lat, lon) of the point under the sun at `ts` (UTC epoch) — declination from the day of year,
    longitude from UTC hour + the equation of time. Good to about half a degree: the terminator the
    globe and flat map draw is the real one for right now."""
    ts = time.time() if ts is None else ts
    t = time.gmtime(ts); n = t.tm_yday
    decl = 23.44 * math.sin(math.radians(360.0 / 365.0 * (284 + n)))
    b = math.radians(360.0 / 364.0 * (n - 81))
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)          # minutes
    hours = t.tm_hour + t.tm_min / 60.0 + t.tm_sec / 3600.0 + eot / 60.0
    lon = -15.0 * (hours - 12.0)
    lon = (lon + 180.0) % 360.0 - 180.0
    return decl, lon


def bind(**host):
    """The shell hands in its own helpers so every surface shares one governor, one format switch."""
    globals().update({k: v for k, v in host.items() if v is not None})


NETC = {"onion": "#e5c07b", "i2p": "#1abc9c", "cjdns": "#e06c75"}      # network RING of a no-position peer (fill = direction)
# CONNECTION direction (who dialled) — its own two colours, never shared with the traffic law:
DIR_OUT, DIR_IN = "#00BFFF", "#C678DD"      # blue = ₿ANKON dialled out · violet = the peer dialled in
# TRAFFIC direction (bytes this second) — the comets, as everywhere in ₿ANKON: orange = data IN · green = data OUT
def dir_color(inbound, alpha=255):
    c = QtGui.QColor(DIR_IN if inbound else DIR_OUT); c.setAlpha(alpha); return c


def peer_net(p):
    """The network of a peer that has no map position: Core's own field, else what the address says."""
    n = p.get("network")
    if n in ("onion", "i2p", "cjdns"): return n
    host = (p.get("addr") or "").rsplit(":", 1)[0].strip("[]")
    if host.startswith("127.") or host == "::1": return "onion"       # inbound through the local Tor proxy
    return "dns" if host and not is_ip_literal(host) else (n or "unmapped")


def unlocated_tip(p):
    via = " (inbound through the local Tor proxy)" if (p.get("addr") or "").startswith("127.") else ""
    return (f"{p.get('addr')} · {peer_net(p)}{via} — connected, no map position · "
            f"{fmt_bytes(p.get('bytessent', 0) + p.get('bytesrecv', 0))} · {'in' if p.get('inbound') else 'out'}")


class GlobeWidget(QtWidgets.QWidget):
    """Spinning orthographic globe drawn with pure QPainter (raster on CPU — works under
    QT_OPENGL=software, no GPU). WGS84 unit-sphere positions, rotated about the polar axis
    each frame; only the front hemisphere is drawn. Shows the known-node cloud, connected
    peers, and great-circle arcs to our node."""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 360)
        self.setStyleSheet("background:#05080d;border:2px solid #00BFFF;border-radius:8px")
        self.setCursor(QtCore.Qt.OpenHandCursor)
        self.spin = 0.0
        self.base_tilt = math.radians(20)
        self.view_tilt = self.base_tilt        # vertical drag changes this (view latitude)
        self.auto = 0.0                        # auto-spin deg/frame — DEFAULT NEUTRAL (not spinning)
        self._centered = False                 # default view centres on the LOCAL NODE once known
        self._touched = False                  # True once the hand has rotated the globe
        self.zoom = 1.0
        self._cities = []                      # [(name, lat, lon)] — revealed by zoom (LOD)
        self.show_sun = True                   # ☀ the REAL sun: day/night from the UTC clock
        self._arcs_n = 36                      # great-circle samples per arc (finer when zoomed in)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)   # keyboard motion (arrows · + − · Home)
        self.grabGesture(QtCore.Qt.PinchGesture)     # motion mapping: pinch = zoom · twist = spin
        self._drag = None; self._vel = 0.0     # hand-drag state + fling inertia (deg/frame)
        self._press = None; self._moved = False        # press-and-HOLD = inflate (grow into the world)
        self._inflate = None                           # (px, py) while held, zoom grows toward that point
        self._deflate = False                          # double-click = deflate back to the whole world
        self._hold_t = QtCore.QTimer(self); self._hold_t.setSingleShot(True); self._hold_t.setInterval(420)
        self._hold_t.timeout.connect(self._hold_fire)
        self.on_peer_menu = None                       # host hook: (kind, peer dict) — "logs" · "netlog" · "centre"
        self._nodes, self._peers, self._arcs, self._my = [], [], [], None
        self._fphase = 0.0                     # packet-flow phase (comets riding the arcs)
        self._hits = []                        # hover targets: (x, y, r, peer dict) per frame
        self._hover_pk = None                  # the dict under the cursor (gold-ringed)
        self.my_tip = ""                       # our node's hover card (set by GeoMapTab)
        self.setMouseTracking(True)            # hover cards without a button held
        _st = QtCore.QSettings("BANKON", "bankon-qt")
        self.show_borders = _st.value("geomap/borders", "true") == "true"
        self.show_acc = _st.value("geomap/accuracy", "true") == "true"
        self.show_utc = _st.value("geomap/utc", "false") == "true"   # 🕛 off by default
        from services.earth import earth_texture
        self._tex = earth_texture()            # real Blue Marble (numpy HxWx3) or None → vector fallback
        self._th, self._tw = (self._tex.shape[0], self._tex.shape[1]) if self._tex is not None else (0, 0)
        self._mkey = None                      # cache key for the spin-independent projection map
        self._t = anim_timer(self, self._tick, 80)  # ~12 fps base (was 25); governor may stretch it
    def _tick(self):
        if not anim_on(self): return           # THERMAL: no spin repaint while hidden/minimized
        moving = False
        if self._drag is None:                 # auto-spin + inertia only when not hand-dragging
            if self.auto or self._vel:
                # the deeper you look in, the slower the world turns under you (°/frame ÷ zoom^0.7)
                self.spin = (self.spin + 2 * (self.auto + self._vel) / max(1.0, self.zoom ** 0.7)) % 360
                self._vel *= self.MOTION["fling_decay"]
                if abs(self._vel) < 0.01: self._vel = 0.0
                moving = True
        if self._inflate is not None and self.zoom < self.ZOOM_MAX:        # held: grow INTO the world
            self.zoom_at(self.MOTION["hold_inflate_step"], *self._inflate); moving = True
        elif self._deflate:                                                 # double-clicked: breathe out
            if self.zoom > 1.0:
                self.zoom = max(1.0, self.zoom / self.MOTION["deflate_step"]); moving = True
            else: self._deflate = False
        # packet comets only exist when a peer arc carries measured bytes — a still globe with
        # idle peers is NOT repainted (a full textured-sphere paint per frame is the heat)
        if any((p.get("pin", 0.0) > 0 or p.get("pout", 0.0) > 0) for p in self._peers):
            self._fphase += 0.06; moving = True
        if moving: self.update()
    # --- interaction (learned from QGlobe / Qt_Globe_Engine / Marble): grab to rotate,
    #     wheel to zoom, inertial fling on release; pure-QPainter so it works software-rendered ---
    # ── MOTION MAPPING — every input (mouse, wheel, keys, and later touch / gyro / gamepad)
    #    lands on ONE method. Map a device by calling motion() with its deltas; the table below
    #    is the mouse/keyboard mapping and the place a new device's gains go.
    ZOOM_MIN, ZOOM_MAX = 0.6, 8.0
    MOTION = {"drag_spin_deg_per_px": 0.45, "drag_tilt_rad_per_px": 0.005, "wheel_zoom_step": 1.12,
              "key_spin_deg": 6.0, "key_tilt_deg": 4.0, "key_zoom_step": 1.25, "fling_decay": 0.85,
              "hold_inflate_step": 1.06, "deflate_step": 1.18, "hold_ms": 420}
    def motion(self, spin_deg=0.0, tilt_deg=0.0, zoom_factor=1.0, fling=None, hand=True):
        """Apply a view motion: spin (° about the axis), tilt (° of view latitude), zoom (×),
        optional fling velocity (°/frame). `hand` = a human touched it (stops auto-centring)."""
        if hand: self._centered = True; self._touched = True
        if spin_deg: self.spin = (self.spin + spin_deg) % 360
        if tilt_deg:
            lim = math.radians(85)
            self.view_tilt = max(-lim, min(lim, self.view_tilt + math.radians(tilt_deg)))
        if zoom_factor != 1.0:
            self.zoom = max(self.ZOOM_MIN, min(self.ZOOM_MAX, self.zoom * zoom_factor))
        if fling is not None: self._vel = fling
        self.update()
    def event(self, e):
        if e.type() == QtCore.QEvent.Gesture:                   # touch: pinch = zoom · rotation = spin
            g = e.gesture(QtCore.Qt.PinchGesture)
            if g is not None:
                ch = g.changeFlags()
                self.motion(zoom_factor=g.scaleFactor() if ch & QtWidgets.QPinchGesture.ScaleFactorChanged else 1.0,
                            spin_deg=-g.rotationAngle() + g.lastRotationAngle() if ch & QtWidgets.QPinchGesture.RotationAngleChanged else 0.0)
                return True
        return super().event(e)
    def _unproject(self, px, py):
        """Screen point → (lat, lon_view) on the front hemisphere, or None off the disc.
        lon_view is in the drawing frame (centre = 90°): geographic lon = lon_view − spin."""
        w, h = self.width(), self.height(); cx, cy = w / 2, h / 2; R = (min(w, h) / 2 - 16) * self.zoom
        nx, ny = (px - cx) / R, -(py - cy) / R
        r2 = nx * nx + ny * ny
        if r2 > 1.0: return None
        z2 = math.sqrt(1 - r2); ct, st = math.cos(self.view_tilt), math.sin(self.view_tilt)
        y = ny * ct + z2 * st; z = -ny * st + z2 * ct; x = nx
        return math.degrees(math.asin(max(-1.0, min(1.0, y)))), math.degrees(math.atan2(z, x))
    def zoom_at(self, factor, px, py):
        """Zoom with the point under the cursor held where it is: the centre moves toward that point
        by the share the zoom grew — so wheeling over a country dives INTO that country."""
        f = max(self.ZOOM_MIN, min(self.ZOOM_MAX, self.zoom * factor)) / self.zoom
        if f == 1.0: return
        pt = self._unproject(px, py)
        if pt is not None:
            lat, lonv = pt
            d_lon = ((lonv - 90.0) + 180.0) % 360.0 - 180.0          # offset from the view centre (east +)
            d_lat = lat - math.degrees(self.view_tilt)
            k = 1.0 - 1.0 / f                                         # zoom in → move toward the point
            self.spin = (self.spin - d_lon * k) % 360
            lim = math.radians(85)
            self.view_tilt = max(-lim, min(lim, self.view_tilt + math.radians(d_lat * k)))
            self._centered = True; self._touched = True
        self.motion(zoom_factor=f)
    def mouseDoubleClickEvent(self, e):
        """Double-click: DEFLATE — the world breathes out to its whole size (animated), the view stays
        where you were looking. (Press-and-hold inflates toward the point under the hand.)"""
        self._hold_t.stop(); self._inflate = None; self._press = None
        self._deflate = True; self.update()
    def keyPressEvent(self, e):
        k, M = e.key(), self.MOTION
        if k == QtCore.Qt.Key_Left: self.motion(spin_deg=-M["key_spin_deg"])
        elif k == QtCore.Qt.Key_Right: self.motion(spin_deg=M["key_spin_deg"])
        elif k == QtCore.Qt.Key_Up: self.motion(tilt_deg=M["key_tilt_deg"])
        elif k == QtCore.Qt.Key_Down: self.motion(tilt_deg=-M["key_tilt_deg"])
        elif k in (QtCore.Qt.Key_Plus, QtCore.Qt.Key_Equal): self.motion(zoom_factor=M["key_zoom_step"])
        elif k in (QtCore.Qt.Key_Minus, QtCore.Qt.Key_Underscore): self.motion(zoom_factor=1 / M["key_zoom_step"])
        elif k == QtCore.Qt.Key_Home: self.reset_view()
        else: super().keyPressEvent(e)
    def mousePressEvent(self, e):
        self.setFocus()
        self._centered = True                  # the hand takes over — stop auto-centering
        self._touched = True                   # …and tab re-opens respect the hand's view
        self._drag = e.position(); self._vel = 0.0; self.setCursor(QtCore.Qt.ClosedHandCursor)
        self._press = e.position(); self._moved = False; self._deflate = False
        if e.button() == QtCore.Qt.LeftButton: self._hold_t.start(self.MOTION["hold_ms"])   # hold → inflate
    def contextMenuEvent(self, e):
        """Right-click a peer: straight into its evidence — the Logs (debug.log lines for this peer)
        and the Net Log (its connection events) — or centre the world on it."""
        p = e.pos(); hit = None
        for (hx, hy, hr, pk) in self._hits:
            if (p.x() - hx) ** 2 + (p.y() - hy) ** 2 <= (hr + 6) ** 2 and pk.get("addr"): hit = pk; break
        if hit is None: return
        m = QtWidgets.QMenu(self)
        hd = m.addAction(f"{hit.get('addr')}" + (f"  ·  peer #{hit['id']}" if hit.get("id") is not None else "")); hd.setEnabled(False)
        m.addSeparator()
        a_logs = m.addAction("📜 Logs — this peer's debug.log lines")
        a_net = m.addAction("📡 Net Log — this peer's connection events")
        a_ctr = m.addAction("🎯 centre the world here")
        pick = m.exec(e.globalPos())
        if pick is None: return
        kind = "logs" if pick is a_logs else "netlog" if pick is a_net else "centre"
        if kind == "centre": self.center_on(hit["lat"], hit["lon"]); self._touched = True
        elif self.on_peer_menu: self.on_peer_menu(kind, hit)
    def _hold_fire(self):
        if self._press is not None and not self._moved:
            self._inflate = (self._press.x(), self._press.y()); self.setCursor(QtCore.Qt.SizeAllCursor)
    def mouseMoveEvent(self, e):
        if self._drag is None:
            # HOVER: the fixed points answer with their ACTUAL data — ip · location ·
            # accuracy · speed (ping + live ▼/▲ B/s) · traffic · direction
            p = e.position(); hit = None
            for (hx, hy, hr, pk) in self._hits:
                if (p.x() - hx) ** 2 + (p.y() - hy) ** 2 <= (hr + 5) ** 2:
                    hit = pk; break
            if hit is not self._hover_pk:          # still globe: repaint only when the hover ring moves
                self._hover_pk = hit; self.update()
            if hit and hit.get("tip"):
                QtWidgets.QToolTip.showText(e.globalPosition().toPoint(), hit["tip"], self)
            elif not hit:
                QtWidgets.QToolTip.hideText()
            self.setCursor(QtCore.Qt.PointingHandCursor if hit else QtCore.Qt.OpenHandCursor)
            return
        p = e.position(); dx = p.x() - self._drag.x(); dy = p.y() - self._drag.y(); self._drag = p
        if self._press is not None and (p - self._press).manhattanLength() > QtWidgets.QApplication.startDragDistance():
            self._moved = True; self._hold_t.stop()
            if self._inflate is not None: self._inflate = None; self.setCursor(QtCore.Qt.ClosedHandCursor)
        M = self.MOTION                                                    # drag right → globe follows the hand
        self.motion(spin_deg=-dx * M["drag_spin_deg_per_px"] / max(1.0, self.zoom ** 0.5),
                    tilt_deg=math.degrees(dy * M["drag_tilt_rad_per_px"]) / max(1.0, self.zoom ** 0.5),
                    fling=-dx * M["drag_spin_deg_per_px"] / max(1.0, self.zoom ** 0.5))
    def mouseReleaseEvent(self, e):
        self._hold_t.stop(); was_inflating = self._inflate is not None
        self._inflate = None; self._drag = None; self.setCursor(QtCore.Qt.OpenHandCursor)
        if self._press is not None and not self._moved and not was_inflating:   # a plain CLICK on a node: centre on it
            p = e.position()
            for (hx, hy, hr, pk) in self._hits:
                if (p.x() - hx) ** 2 + (p.y() - hy) ** 2 <= (hr + 6) ** 2 and "lat" in pk:
                    self.center_on(pk["lat"], pk["lon"]); self._touched = True; break
        self._press = None
    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d: self.zoom_at(self.MOTION["wheel_zoom_step"] if d > 0 else 1 / self.MOTION["wheel_zoom_step"], e.position().x(), e.position().y())
    def set_auto_speed(self, dpf): self.auto = dpf          # signed deg/frame from the spin slider
    def center_on(self, lat, lon):
        """Rotate the globe so (lat, lon) faces the viewer dead-centre: spin puts the
        longitude at the disc centre (L = 90°), tilt matches the latitude."""
        self.spin = (90.0 - lon) % 360
        lim = math.radians(85)
        self.view_tilt = max(-lim, min(lim, math.radians(lat)))
        self._vel = 0.0; self._centered = True; self.update()
    def reset_view(self):
        # ⟲ returns to the DEFAULT state: centred on the local node (when known), still
        if self._my:
            self.center_on(self._my[0], self._my[1])
        else:
            self.view_tilt = self.base_tilt
        self.zoom = 1.0; self._vel = 0.0; self.update()
    def set_data(self, nodes, peers, my):
        self._nodes_total = len(nodes)         # full count, so captions can be honest about the cut
        self._nodes = nodes[:700]              # subsample the cloud for smooth spin
        self._peers = peers                    # list of dicts — see GeoMapTab._redraw for the keys
        self._my = my
        self._arcs = [great_circle_points(my[0], my[1], p["lat"], p["lon"], self._arcs_n) for p in peers] if my else []
        if my and not self._centered:          # DEFAULT view: our node front and centre, no spin
            self.center_on(my[0], my[1])
        self.update()
    def set_cities(self, cities):
        self._cities = list(cities or [])[:80]; self.update()
    def _proj(self, lat, lon, cx, cy, R):
        p = math.radians(lat); l = math.radians(lon + self.spin)
        x = math.cos(p) * math.cos(l); y = math.sin(p); z = math.cos(p) * math.sin(l)
        ct, st = math.cos(self.view_tilt), math.sin(self.view_tilt)
        y2 = y * ct - z * st; z2 = y * st + z * ct        # tilt about X (drag-controlled)
        return cx + R * x, cy - R * y2, z2 > 0             # visible if facing viewer
    def _polyline(self, qp, pts):
        prev = None
        for cur in pts:
            if prev is not None and prev[2] and cur[2]:
                qp.drawLine(QtCore.QPointF(prev[0], prev[1]), QtCore.QPointF(cur[0], cur[1]))
            prev = cur
    def _flow_arc(self, qp, pts, pin, pout, q, k):
        """Packet COMETS riding a projected great-circle arc: the head follows the arc, the
        fading tail is drawn from the arc's own trailing samples — so both bend WITH the
        sphere and always point along the true direction of travel. orange = data IN
        (peer→node), green = OUT; link QUALITY (measured ping) sets brightness — a crisp
        bright comet is a fast link, a dim one a slow link. Arcs run node→peer."""
        n = len(pts)
        if n < 2 or (pin <= 0 and pout <= 0):
            return
        for frac, col, inbound in ((pin, QtGui.QColor("#F7931A"), True),
                                   (pout, QtGui.QColor("#16C784"), False)):
            if frac <= 0: continue
            burst = self._peers[k].get("burst", 0.0) if k < len(self._peers) else 0.0
            npk = 1 + int(round(2 * frac)); spd = (0.4 + 1.6 * frac) * (0.45 + 0.55 * q)   # pace = bytes × link speed (ping)
            rad = (1.5 + 2.3 * frac) * (1.0 + 0.8 * burst)                                  # a real burst swells the head
            alpha = int(min(255, (110 + 145 * q) * (1.0 + 0.3 * burst)))
            tail = 2 + int(3 * frac)
            for j in range(npk):
                t = (self._fphase * spd + j / npk + k * (0.13 if inbound else 0.17)) % 1.0
                if inbound: t = 1.0 - t                       # IN travels peer→node (param ↓)
                fpos = t * (n - 1); i0 = int(fpos); fr = fpos - i0
                a, b = pts[i0], pts[min(i0 + 1, n - 1)]
                if not (a[2] and b[2]): continue              # front hemisphere only
                hx, hy = a[0] + (b[0] - a[0]) * fr, a[1] + (b[1] - a[1]) * fr
                step = 1 if inbound else -1                   # tail = BEHIND the direction of travel
                px, py = hx, hy
                for s in range(1, tail + 1):
                    ii = i0 + step * s
                    if not (0 <= ii < n) or not pts[ii][2]: break
                    fade = 1 - s / (tail + 1.0)
                    qp.setPen(QtGui.QPen(QtGui.QColor(col.red(), col.green(), col.blue(),
                                                      int(alpha * fade * 0.55)), max(0.8, rad * fade)))
                    qp.drawLine(QtCore.QPointF(px, py), QtCore.QPointF(pts[ii][0], pts[ii][1]))
                    px, py = pts[ii][0], pts[ii][1]
                qp.setPen(QtCore.Qt.NoPen)
                qp.setBrush(QtGui.QBrush(QtGui.QColor(col.red(), col.green(), col.blue(), alpha)))
                qp.drawEllipse(QtCore.QPointF(hx, hy), rad, rad)
    def _ensure_map(self, R, cx, cy, w, h):
        """Spin-independent per-pixel map of the VISIBLE part of the disc (lat row, base-lon column,
        view-light Lambert, disc mask) at up to one sample per screen pixel, capped at ~1 M samples.
        Rebuilt only when size / tilt / zoom / window change; spin is a cheap column shift each frame."""
        import numpy as np
        x0, x1 = max(cx - R, 0.0), min(cx + R, float(w)); y0, y1 = max(cy - R, 0.0), min(cy + R, float(h))
        if x1 <= x0 or y1 <= y0: x0, x1, y0, y1 = cx - R, cx + R, cy - R, cy + R
        vw, vh = x1 - x0, y1 - y0
        cap = 1_000_000 if self.zoom > 1.05 else 640 * 640
        sc = min(1.0, math.sqrt(cap / max(1.0, vw * vh)))
        Wm, Hm = max(2, int(vw * sc)), max(2, int(vh * sc))
        key = (Wm, Hm, round(x0, 1), round(y0, 1), round(R, 1), round(self.view_tilt, 4))
        if self._mkey == key:
            return
        xs = (x0 + (np.arange(Wm) + 0.5) * vw / Wm - cx) / R          # normalised disc coords of each sample
        ys = -((y0 + (np.arange(Hm) + 0.5) * vh / Hm) - cy) / R
        nx = np.broadcast_to(xs, (Hm, Wm)); ny = np.broadcast_to(ys[:, None], (Hm, Wm))
        r2 = nx * nx + ny * ny
        mask = r2 <= 1.0
        z2 = np.sqrt(np.clip(1 - r2, 0, 1))              # front-hemisphere depth
        ct, st = math.cos(self.view_tilt), math.sin(self.view_tilt)
        y = ny * ct + z2 * st                            # un-tilt about X
        z = -ny * st + z2 * ct
        x = nx
        lat = np.degrees(np.arcsin(np.clip(y, -1, 1)))
        lon = np.degrees(np.arctan2(z, x))               # base longitude at spin=0
        self._mrow = np.clip(((90 - lat) / 180 * self._th).astype(np.int32), 0, self._th - 1)
        self._mcol0 = (lon + 180) / 360 * self._tw       # float texel column (per frame: −spin shift)
        self._mlon = lon.astype(np.float32); self._msin = np.sin(np.radians(lat)).astype(np.float32)
        self._mcos = np.cos(np.radians(lat)).astype(np.float32)
        lx, ly, lz = -0.5, 0.55, 0.78                    # fixed view light (the 3D ball look)
        ln = (lx * lx + ly * ly + lz * lz) ** 0.5
        lam = np.clip((nx * lx + ny * ly + z2 * lz) / ln, 0, 1)
        self._mshade = (0.32 + 0.68 * lam).astype(np.float32)
        self._mmask = mask
        self._mrect = QtCore.QRectF(x0, y0, vw, vh); self._mW, self._mH = Wm, Hm
        self._mkey = key; self._sunkey = None
    def _sun_shade(self):
        """Day/night factor per sample for the REAL sun at this UTC minute and this spin: cos of the
        solar zenith with a ±6° twilight ramp. Cached per (spin, minute) — a still globe costs nothing."""
        import numpy as np
        decl, slon = subsolar()
        key = (round(self.spin, 2), int(time.time() // 60))
        if self._sunkey == key: return self._msun
        geo_lon = np.radians(self._mlon - np.float32(self.spin))                 # texel longitude under this sample
        cosz = self._msin * np.float32(math.sin(math.radians(decl))) + \
               self._mcos * np.float32(math.cos(math.radians(decl))) * np.cos(geo_lon - np.float32(math.radians(slon)))
        self._msun = np.clip((cosz + 0.105) / 0.21, 0.0, 1.0).astype(np.float32)   # −6° … +6° twilight
        self._sunkey = key
        return self._msun
    def _globe_image(self):
        """Render the visible window of the spinning Blue Marble sphere (spin = texture column shift)."""
        import numpy as np
        shift = self.spin / 360.0 * self._tw
        col = ((self._mcol0 - shift) % self._tw).astype(np.int32)
        rgb = self._tex[self._mrow, col]                                  # (H,W,3) gathered imagery
        shade = self._mshade
        if self.show_sun:                                                 # night = 22 % of day, soft terminator
            shade = (0.22 + 0.78 * self._sun_shade()) * (0.55 + 0.45 * self._mshade)
        out = np.zeros((self._mH, self._mW, 4), dtype=np.uint8)
        out[..., :3] = np.clip(rgb * shade[..., None], 0, 255).astype(np.uint8)
        out[..., 3] = self._mmask * 255
        self._imgbuf = out                                               # keep alive for the QImage
        return QtGui.QImage(out.data, self._mW, self._mH, 4 * self._mW, QtGui.QImage.Format_RGBA8888)
    def paintEvent(self, e):
        qp = QtGui.QPainter(self); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        qp.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height(); cx, cy = w / 2, h / 2; R = (min(w, h) / 2 - 16) * self.zoom
        # atmosphere halo around the limb (drawn first; the sphere covers its interior)
        atm = QtGui.QRadialGradient(cx, cy, R * 1.16); inner = R / (R * 1.16)
        atm.setColorAt(max(0.0, inner - 0.03), QtGui.QColor(70, 175, 240, 0))
        atm.setColorAt(inner, QtGui.QColor(72, 178, 242, 95))
        atm.setColorAt(1.0, QtGui.QColor(72, 178, 242, 0))
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(atm))
        qp.drawEllipse(QtCore.QPointF(cx, cy), R * 1.16, R * 1.16)
        want = 120 if self.zoom >= 2.5 else 36
        if want != self._arcs_n and self._my and self._peers:            # finer great circles when close
            self._arcs_n = want
            self._arcs = [great_circle_points(self._my[0], self._my[1], p["lat"], p["lon"], want) for p in self._peers]
        if self._tex is not None:
            # hyperreal: real NASA Blue Marble wrapped on the WGS84 sphere, Lambert-shaded
            self._ensure_map(R, cx, cy, w, h)
            qp.drawImage(self._mrect, self._globe_image(), QtCore.QRectF(0, 0, self._mW, self._mH))
            qp.setPen(QtGui.QPen(QtGui.QColor("#0e3d57"), 2)); qp.setBrush(QtCore.Qt.NoBrush)
            qp.drawEllipse(QtCore.QPointF(cx, cy), R, R)
        else:
            # vector fallback: shaded ocean + continent polygons
            g = QtGui.QRadialGradient(cx - R * 0.35, cy - R * 0.35, R * 1.5)
            g.setColorAt(0, QtGui.QColor("#0d2e44")); g.setColorAt(1, QtGui.QColor("#04101a"))
            qp.setPen(QtGui.QPen(QtGui.QColor("#0e3d57"), 2)); qp.setBrush(QtGui.QBrush(g))
            qp.drawEllipse(QtCore.QPointF(cx, cy), R, R)
            qp.setPen(QtGui.QPen(QtGui.QColor("#1c4a63"), 1)); qp.setBrush(QtGui.QBrush(QtGui.QColor(18, 60, 84, 210)))
            for poly in WORLD:
                front = [QtCore.QPointF(x, y) for (x, y, v) in (self._proj(la, lo, cx, cy, R) for lo, la in poly) if v]
                if len(front) >= 3: qp.drawPolygon(QtGui.QPolygonF(front))
        # overlays clipped to the globe disc
        qp.setClipRegion(QtGui.QRegion(QtCore.QRect(int(cx - R), int(cy - R), int(2 * R), int(2 * R)), QtGui.QRegion.Ellipse))
        if getattr(self, "show_borders", True) and WORLD_BORDERS:
            # POLITICAL overlay — front-hemisphere-clipped boundary polylines (same law as arcs)
            qp.setBrush(QtCore.Qt.NoBrush)
            qp.setPen(QtGui.QPen(QtGui.QColor(138, 160, 180, 120), 1.0))
            for line in WORLD_BORDERS:
                self._polyline(qp, [self._proj(la, lo, cx, cy, R) for lo, la in line])
        if getattr(self, "show_utc", False):
            # 🕛 UTC hour meridians (prime highlighted) + the International Date Line zigzag
            qp.setBrush(QtCore.Qt.NoBrush)
            z = self.zoom
            for hh in range(-11, 13):
                if z < 1.3 and hh % 2: continue                       # global view: every 30°, no clutter
                qp.setPen(QtGui.QPen(QtGui.QColor(0, 191, 255, 95 if hh == 0 else 40), 1))
                self._polyline(qp, [self._proj(la, hh * 15, cx, cy, R) for la in range(-84, 87, 6)])
                if z >= 2.0:                                           # zoomed in: name the hour at the equator
                    ex, ey, ev = self._proj(0, hh * 15, cx, cy, R)
                    if ev:
                        f = qp.font(); f.setPointSize(7); qp.setFont(f)
                        qp.setPen(QtGui.QColor(0, 191, 255, 150 if hh == 0 else 110))
                        qp.drawText(QtCore.QPointF(ex + 2, ey - 2), f"UTC{hh:+d}" if hh else "UTC")
            qp.setPen(QtGui.QPen(QtGui.QColor(255, 94, 58, 185), 1.5, QtCore.Qt.DashLine))
            self._polyline(qp, [self._proj(la, lo, cx, cy, R) for (la, lo) in IDL_DENSE])
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(QtGui.QColor(255, 255, 255, 130)))
        zs = min(2.2, self.zoom ** 0.5)                                 # LOD: marks grow gently with zoom
        for (la, lo) in self._nodes:                                    # known-node cloud
            x, y, v = self._proj(la, lo, cx, cy, R)
            if v: qp.drawEllipse(QtCore.QPointF(x, y), 1.4 * zs, 1.4 * zs)
        if self._cities and self.zoom >= 2.2:                           # 🏙 cities surface as you get close
            f = qp.font(); f.setPointSize(7); f.setBold(False); qp.setFont(f)
            for (name, la, lo) in self._cities:
                x, y, v = self._proj(la, lo, cx, cy, R)
                if not v: continue
                qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(QtGui.QColor("#9F6BFF")))
                qp.drawEllipse(QtCore.QPointF(x, y), 1.8, 1.8)
                qp.setPen(QtGui.QColor(196, 162, 255, 200)); qp.drawText(QtCore.QPointF(x + 4, y - 2), name)
        # great-circle arcs — projected once per frame, then REUSED by the packet flow so the
        # comets ride the exact same curve the eye sees (heading adapts to the sphere's angle)
        proj_arcs = [[self._proj(la, lo, cx, cy, R) for (la, lo) in arc] for arc in self._arcs]
        for i, pa in enumerate(proj_arcs):                             # arc = the CONNECTION, coloured by who dialled
            pk = self._peers[i] if i < len(self._peers) else {}
            qp.setPen(QtGui.QPen(dir_color(pk.get("inbound", False), 170), 1.2))
            self._polyline(qp, pa)
        for i, p in enumerate(self._peers):
            if i >= len(proj_arcs): break
            self._flow_arc(qp, proj_arcs[i], p.get("pin", 0.0), p.get("pout", 0.0), p.get("q", 0.6), i)
        self._hits = []                                                # rebuilt every frame (globe spins)
        self._hover_xy = None
        for pk in self._peers:                                         # connected peers
            la, lo, col, r, acc = pk["lat"], pk["lon"], pk["col"], pk["r"] * zs, pk.get("acc", 0)
            x, y, v = self._proj(la, lo, cx, cy, R)
            if not v: continue
            self._hits.append((x, y, r, pk))
            if pk is self._hover_pk:                                   # hovered = gold ring
                self._hover_xy = (x, y)
                qp.setBrush(QtCore.Qt.NoBrush)
                qp.setPen(QtGui.QPen(QtGui.QColor("#FFD37A"), 2))
                qp.drawEllipse(QtCore.QPointF(x, y), r + 4, r + 4)
            if acc and self.show_acc:
                # GeoIP accuracy ring — angular radius acc/RE on the sphere; the dot is a
                # centroid, the address is somewhere inside this circle
                ar = R * math.sin(min(1.2, acc / 6371.0))
                if ar > r + 2:
                    qp.setBrush(QtCore.Qt.NoBrush)
                    qp.setPen(QtGui.QPen(QtGui.QColor(col.red(), col.green(), col.blue(), 80), 1, QtCore.Qt.DashLine))
                    qp.drawEllipse(QtCore.QPointF(x, y), ar, ar)
            qp.setPen(QtGui.QPen(QtGui.QColor("#0b0f15"), 1)); qp.setBrush(QtGui.QBrush(col))
            qp.drawEllipse(QtCore.QPointF(x, y), r, r)
            if pk.get("fav"):                                          # ★ promoted = gold ring
                qp.setBrush(QtCore.Qt.NoBrush)
                qp.setPen(QtGui.QPen(QtGui.QColor("#FFD37A"), 2))
                qp.drawEllipse(QtCore.QPointF(x, y), r + 3, r + 3)
            if pk.get("medal"):                                        # 🥇 measured fastest
                qp.drawText(QtCore.QPointF(x - r - 14, y + 4), pk["medal"])
            # every node point states its DATA right on the sphere — address, geographic
            # city + country, and the LIVE rate when data is flowing (front hemisphere only)
            # LEVEL OF DETAIL — the global view names only what matters (hovered, ★, medals, live
            # flow); zoom past 1.6× for every address, past 2.6× for the place line as well.
            z = self.zoom
            talk = pk is self._hover_pk or pk.get("fav") or pk.get("medal") or bool(pk.get("rate_s"))
            if pk.get("label") and (z >= 1.6 or talk):
                f = qp.font(); f.setPointSize(8 if z < 3 else 9); f.setBold(False); qp.setFont(f)
                qp.setPen(QtGui.QColor(230, 237, 243, 225))
                qp.drawText(QtCore.QPointF(x + r + 3, y - 1), pk["label"][0])
                ly = y + 10
                if z >= 2.6 or pk is self._hover_pk:
                    qp.setPen(QtGui.QColor(138, 190, 220, 205))
                    qp.drawText(QtCore.QPointF(x + r + 3, ly), pk["label"][1]); ly += 11
                if pk.get("rate_s"):
                    qp.setPen(QtGui.QColor("#16C784"))
                    qp.drawText(QtCore.QPointF(x + r + 3, ly), pk["rate_s"])
        if self._my:                                                    # our node
            x, y, v = self._proj(self._my[0], self._my[1], cx, cy, R)
            if v:
                qp.setPen(QtGui.QPen(QtGui.QColor("#F7931A"), 2)); qp.setBrush(QtGui.QBrush(QtGui.QColor("#1a1200")))
                qp.drawEllipse(QtCore.QPointF(x, y), 6, 6)
                if self.my_tip:
                    mypk = getattr(self, "_my_pk", None)
                    if mypk is None or mypk.get("tip") != self.my_tip:
                        mypk = self._my_pk = {"tip": self.my_tip}
                    self._hits.append((x, y, 8, mypk))
                    if mypk is self._hover_pk:
                        self._hover_xy = (x, y)
        # in-canvas HOVER CARD — the point's ACTUAL data drawn by us, so it can never be
        # lost to a window manager that swallows tooltips
        qp.setClipping(False)
        if self._hover_pk is not None and self._hover_xy is not None and self._hover_pk.get("tip"):
            lines = self._hover_pk["tip"].split("\n")
            f = qp.font(); f.setPointSize(8); f.setBold(False); qp.setFont(f)
            fm = QtGui.QFontMetricsF(f)
            tw = max(fm.horizontalAdvance(t) for t in lines) + 16
            th = 8 + 14 * len(lines)
            hx, hy = self._hover_xy
            bx = min(max(6.0, hx + 14), max(6.0, w - tw - 6))
            by = min(max(6.0, hy - th - 10), max(6.0, h - th - 6))
            qp.setPen(QtGui.QPen(QtGui.QColor("#F7931A"), 1))
            qp.setBrush(QtGui.QBrush(QtGui.QColor(4, 7, 12, 235)))
            qp.drawRoundedRect(QtCore.QRectF(bx, by, tw, th), 6, 6)
            for i, t in enumerate(lines):
                qp.setPen(QtGui.QColor("#F7931A") if i == 0 else QtGui.QColor("#d6e3ef"))
                qp.drawText(QtCore.QPointF(bx + 8, by + 14 + 14 * i), t)
        self._paint_unlocated(qp, w, h)
        far = len(self._peers) - sum(1 for (_x, _y, _r, pk) in self._hits if pk in self._peers)
        if far > 0:
            f = qp.font(); f.setPointSize(8); qp.setFont(f); qp.setPen(QtGui.QColor("#8aa0b4"))
            qp.drawText(QtCore.QPointF(10, 18), f"↻ {far} connected peer{'s' if far > 1 else ''} on the far side — drag to turn the globe")
        qp.end()
    def _paint_unlocated(self, qp, w, h):
        """Peers with no map position (Tor · I2P · CJDNS · unmapped) cannot sit on the sphere — they get a band along
        the bottom, every one of them, hoverable like the dots on the globe."""
        un = getattr(self, "unlocated", None) or []
        if not un: return
        from collections import Counter
        f = qp.font(); f.setPointSize(8); f.setBold(False); qp.setFont(f)
        byn = Counter(peer_net(p) for p in un)
        nin = sum(1 for p in un if p.get("inbound"))
        lab = (f"⚫ connected without a map position ({len(un)}: ↗ {len(un) - nin} out · ↙ {nin} in): "
               + " · ".join(f"{k} {v}" for k, v in byn.most_common()) + "   fill = direction · ring = network")
        per = max(1, int((w - 24) // 13)); rows = (len(un) + per - 1) // per
        y0 = h - 10 - rows * 13 - 16
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(4, 7, 12, 170))
        qp.drawRoundedRect(QtCore.QRectF(6, y0 - 4, min(w - 12, max(QtGui.QFontMetricsF(f).horizontalAdvance(lab) + 16, per * 13 + 16)), rows * 13 + 24), 6, 6)
        qp.setPen(QtGui.QColor("#8aa0b4")); qp.drawText(QtCore.QPointF(12, y0 + 9), lab)
        for i, p in enumerate(un):
            x = 14 + (i % per) * 13; y = y0 + 16 + (i // per) * 13
            qp.setPen(QtGui.QPen(QtGui.QColor(NETC.get(peer_net(p), "#5a6b7b")), 1.8)); qp.setBrush(dir_color(p.get("inbound")))
            qp.drawEllipse(QtCore.QRectF(x, y, 9, 9))
            self._hits.append((x + 4.5, y + 4.5, 4.5, {"addr": p.get("addr"), "tip": unlocated_tip(p),
                                                      "label": ((p.get("addr") or "")[:28], f"{peer_net(p)} · {'in' if p.get('inbound') else 'out'} · no map position")}))


class AdvancedGeoWidget(QtWidgets.QWidget):
    """🔬 Advanced — ₿ANKON network science, computed ONLY from this node's live data
    (no external service, ever). Two instruments that actually matter for enhancing a
    running Bitcoin Core:

    🩺 NETWORK HEALTH — peer-diversity / eclipse-risk indicators: country & ASN
       concentration (Herfindahl–Hirschman index), inbound/outbound mix, transport mix,
       ping distribution, addrman depth. A concentrated peer set is how eclipse attacks
       start — this page says so plainly.
    📏 LATENCY vs DISTANCE — per peer: geodesic distance (from GeoIP), the physical
       light-in-fiber lower bound for that round trip, the MEASURED ping, and the link's
       efficiency (bound ÷ measured). Finds slow links that geography cannot excuse."""
    def __init__(self, node_latlon_fn=None, peers_fn=None):
        super().__init__()
        self._node_latlon = node_latlon_fn or (lambda: None)
        self._peers_fn = peers_fn or (lambda: [])
        lay = QtWidgets.QVBoxLayout(self)
        priv = QtWidgets.QLabel("🔒 Computed locally from this node's RPC + bundled GeoLite2 — "
                                "no external service is contacted. Geo is approximate (see 🎯 accuracy).")
        priv.setStyleSheet("color:#16C784;font-weight:600"); priv.setWordWrap(True)
        lay.addWidget(priv)
        tabs = QtWidgets.QTabWidget(); lay.addWidget(tabs, 1)
        # 🩺 health
        hw = QtWidgets.QWidget(); hv = QtWidgets.QVBoxLayout(hw)
        self.health = QtWidgets.QLabel("open with connected peers to compute…")
        self.health.setWordWrap(True); self.health.setTextFormat(QtCore.Qt.RichText)
        self.health.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.health.setAlignment(QtCore.Qt.AlignTop)
        hs = QtWidgets.QScrollArea(); hs.setWidgetResizable(True); hs.setWidget(self.health)
        hv.addWidget(hs)
        tabs.addTab(hw, "🩺 network health")
        # 📏 latency vs distance
        lw = QtWidgets.QWidget(); lv = QtWidgets.QVBoxLayout(lw)
        self.lat_note = QtWidgets.QLabel(
            "distance = great circle from THIS node (GeoIP, approximate) · bound = physical best-case "
            "RTT at light-in-fiber (~200,000 km/s) · efficiency = bound ÷ measured ping (100% = at the "
            "physical limit; low % = routing/queueing overhead the geography cannot excuse)")
        self.lat_note.setWordWrap(True); self.lat_note.setStyleSheet("color:#8aa0b4")
        lv.addWidget(self.lat_note)
        self.lat_tbl = QtWidgets.QTableWidget(0, 6)
        self.lat_tbl.setHorizontalHeaderLabels(["peer", "location", "distance", "light bound", "ping", "efficiency"])
        self.lat_tbl.verticalHeader().setVisible(False)
        self.lat_tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        # HD3000 rule: Interactive header + ONE resize per render, never ResizeToContents mode
        self.lat_tbl.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        lv.addWidget(self.lat_tbl, 1)
        tabs.addTab(lw, "📏 latency vs distance")
        # 🧊 ICE · LAN — the wire the node sits on (fed by IceLanForensics via ice_fn; Main wires it)
        iw = QtWidgets.QWidget(); iv = QtWidgets.QVBoxLayout(iw)
        self.ice_fn = None
        self.ice_lbl = QtWidgets.QLabel("open the 🧊 I.C.E. tab once (LAN forensics) — posture appears here")
        self.ice_lbl.setWordWrap(True); self.ice_lbl.setTextFormat(QtCore.Qt.RichText)
        self.ice_lbl.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); self.ice_lbl.setAlignment(QtCore.Qt.AlignTop)
        isc = QtWidgets.QScrollArea(); isc.setWidgetResizable(True); isc.setWidget(self.ice_lbl); iv.addWidget(isc)
        tabs.addTab(iw, "🧊 ICE · LAN")

    @staticmethod
    def _hav_km(la1, lo1, la2, lo2):
        p1, p2 = math.radians(la1), math.radians(la2)
        dl, dp = math.radians(lo2 - lo1), p2 - p1
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))

    @staticmethod
    def _hhi(counter):
        n = sum(counter.values())
        return sum((v / n) ** 2 for v in counter.values()) if n else 0.0

    def refresh_data(self):
        from collections import Counter
        peers = self._peers_fn() or []
        my = self._node_latlon()
        cc, asns, nets = Counter(), Counter(), Counter()
        pings, located, rows = [], 0, []
        inn = sum(1 for p in peers if p.get("inbound"))
        for p in peers:
            host = (p.get("addr") or "").rsplit(":", 1)[0].strip("[]")
            g = geolocate(host) if is_ip_literal(host) else None
            nets[p.get("network") or ("ip" if is_ip_literal(host) else "tor/other")] += 1
            if p.get("pingtime"): pings.append(p["pingtime"] * 1000)
            if not g: continue
            located += 1; cc[g["iso"]] += 1
            an = asn_lookup(host) or {}
            if an.get("org"): asns[an["org"][:24]] += 1
            if my and p.get("pingtime"):
                d = self._hav_km(my[0], my[1], g["lat"], g["lon"])
                bound = max(0.1, d / 100.0)               # RTT ms at ~200,000 km/s in fiber
                ping = p["pingtime"] * 1000
                rows.append((p.get("addr"), f"{g.get('city') or ''} {flag(g['iso'])}".strip(),
                             d, bound, ping, bound / ping if ping else 0.0))      # raw: >1 means geo is wrong
        # ── 🩺 health verdicts ──
        med = statistics.median(pings) if pings else None          # true median (mean of the middle pair when even)
        sci = DISPLAY["mode"] == "scientific"
        med_s = None if med is None else (f"{med:.3f}" if sci else f"{med:.1f}")
        hhi_c, hhi_a = self._hhi(cc), self._hhi(asns)
        def _hhi_s(c):                               # Σ(vᵢ/n)² is an exact rational of integer counts
            n = sum(c.values()); num = sum(v * v for v in c.values())
            if not n: return "—"
            return dec18(num, n * n) if sci else f"{num / (n * n):.3f}"
        def risk(h):
            return ("<span style='color:#16C784'>diverse</span>" if h < 0.2 else
                    "<span style='color:#F7931A'>concentrated</span>" if h < 0.4 else
                    "<span style='color:#f85149'>ECLIPSE-RISK</span>")
        top_c = "  ".join(f"{flag(i)} {i} {n}" for i, n in cc.most_common(5)) or "—"
        top_a = " · ".join(f"{o} {n}" for o, n in asns.most_common(3)) or "—"
        net_mix = " · ".join(f"{k} {n}" for k, n in nets.most_common()) or "—"
        self.health.setText(
            f"<b style='color:#F7931A'>peers</b> {len(peers)} ({len(peers) - inn} out · {inn} in) · "
            f"{located} located · median ping {med_s} ms<br>" if med is not None else
            f"<b style='color:#F7931A'>peers</b> {len(peers)} ({len(peers) - inn} out · {inn} in) · "
            f"{located} located<br>")
        self.health.setText(self.health.text() +
            f"<b>countries</b> {len(cc)} — {top_c}<br>"
            f"<b>country concentration</b> HHI {_hhi_s(cc)} → {risk(hhi_c)}<br>"
            f"<b>ASNs</b> {len(asns)} — {top_a}<br>"
            f"<b>ASN concentration</b> HHI {_hhi_s(asns)} → {risk(hhi_a)}<br>"
            f"<b>transports</b> {net_mix}<br><br>"
            "<span style='color:#8aa0b4'>Eclipse attacks begin with a homogeneous peer set: "
            "if one country or one network operator carries most of your connections, that party "
            "can isolate this node's view of the chain. Diversify with addnode / onion peers when "
            "a line above turns orange or red. (Computation: Herfindahl–Hirschman index over the "
            "located peers; inbound mix and transports from getpeerinfo.)</span>")
        # ── 📏 table: one resize after fill (HD3000 rule) ──
        rows.sort(key=lambda r: r[5])                     # worst efficiency first — the news
        self.lat_tbl.setRowCount(len(rows))
        for i, (addr, loc, d, bound, ping, eff) in enumerate(rows):
            eff_s = (pct18(Decimal(str(bound)), Decimal(str(ping))) if sci else f"{eff * 100:.1f}%") + \
                    (" ⚠ faster than light (geo?)" if eff > 1.0 else "")
            vals = [addr, loc, f"{d:,.0f} km", f"{bound:,.1f} ms", (f"{ping:.3f} ms" if sci else f"{ping:,.1f} ms"), eff_s]
            for j, s in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(s)
                if j == 5:
                    it.setForeground(QtGui.QColor("#16C784" if eff > 0.5 else
                                                  "#F7931A" if eff > 0.2 else "#f85149"))
                self.lat_tbl.setItem(i, j, it)
        self.lat_tbl.resizeColumnsToContents()
        if self.ice_fn:
            try: self.ice_lbl.setText(self.ice_fn())
            except Exception as e: self.ice_lbl.setText(f"ICE · LAN unavailable: {e}")



class PriceOverlay(PriceCard):
    """The 🪙 card as the Geo Map shows it — pricecard.PriceCard with the map's timezone choice and the
    shell's number format. It is one SUBSCRIBER of the shared PriceFeed (attach_price), never a fetcher."""
    def __init__(self, parent, tzfmt):
        super().__init__(parent, tzfmt=tzfmt, sci=lambda: DISPLAY["mode"] == "scientific", removable=False, compact_key="geomap/priceovl_compact")
        self.setToolTip("🪙 drag anywhere to move this card (corners snap-dock) · drag ⇲ to resize · remembered")
        self.hide()


class NodeInfoOverlay(DragCard):
    """🏠 LOCAL NODE overlay — this machine's node, PROMINENT, from actual data: NODE
    (height · sync · agent) · NET (peers + live ▼/▲ totals + our address) · BLOCKS (tip ·
    age · headers) — each line its own toggle — with the time (chosen timezone) riding the
    header. Drawn completely in-house with QPainter; floats top-left over the geo display,
    opposite the 🪙 price overlay. Transparent to the mouse so globe drags pass through."""
    LBL = {"node": "NODE", "net": "NET", "blocks": "BLOCKS", "fees": "FEES"}
    def __init__(self, parent, tzfmt):
        super().__init__(parent)                # DragCard: drag to move · ⇲ to resize
        self._tzfmt = tzfmt
        self._d = {}
        self._flags = ("node", "net", "blocks")
        self.setToolTip("🏠 double-click the title = one line · double-click the line = into the top menu bar · click the line = "
                        "full card · drag anywhere to move (corners snap-dock) · drag ⇲ to resize · all remembered")
        self.on_compact = None
        self.compact = QtCore.QSettings("BANKON", "bankon-qt").value("geomap/nodeovl_compact", "false") == "true"
        self.hide()
    def _resize_h(self, h):
        return self.wanted_height()             # height follows the enabled lines, always
    def compact_width(self):
        f = QtGui.QFont(self.font()); f.setPointSize(9); f.setBold(True)
        return int(QtGui.QFontMetricsF(f).horizontalAdvance(self._line() ) + 24)
    def _line(self):
        node = (self._d.get("node") or "").split(" · ")[0]; net = (self._d.get("net") or "").split(" (")[0]
        return "🏠 ₿ANKON  " + "  ·  ".join(x for x in (self._d.get("clock", ""), node, net) if x)
    def mouseDoubleClickEvent(self, e):
        """ACCORDION: double-click the title → ONE line; double-click the line → the top menu bar; click the line → open."""
        self.accordion_dblclick(e, 26)
    def set_compact(self, on):
        if on == self.compact: return
        self.compact = on
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/nodeovl_compact", "true" if on else "false")
        if self.on_compact: self.on_compact(on)
        self.update()
    def set_flags(self, flags):
        self._flags = tuple(flags); self.update()
    def set_data(self, d):
        self._d.update(d or {}); self.update()
    def wanted_height(self):
        return 28 if self.compact else 36 + 16 * len(self._flags)
    def paintEvent(self, e):
        qp = QtGui.QPainter(self); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        qp.setPen(QtGui.QPen(QtGui.QColor("#00BFFF"), 1))
        qp.setBrush(QtGui.QBrush(QtGui.QColor(4, 7, 12, 215)))
        qp.drawRoundedRect(0, 0, w - 1, h - 1, 8, 8)
        f = qp.font()
        if self.compact:                                          # ONE line: clock · height · peers
            f.setPointSize(9); f.setBold(True); qp.setFont(f); qp.setPen(QtGui.QColor("#F7931A"))
            qp.drawText(QtCore.QRectF(10, 0, w - 16, h), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, self._line()); qp.end(); return
        f.setPointSize(11); f.setBold(True); qp.setFont(f)
        qp.setPen(QtGui.QColor("#F7931A"))                        # the local node is PROMINENT
        qp.drawText(10, 20, "🏠 ₿ANKON node")
        qp.setPen(QtGui.QColor("#00BFFF"))                        # …with the time beside it
        qp.drawText(QtCore.QRectF(0, 4, w - 10, 20), QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                    self._d.get("clock", ""))
        f.setPointSize(8); f.setBold(False); qp.setFont(f)
        y = 26
        for k in self._flags:
            y += 16
            qp.setPen(QtGui.QColor("#5a7891")); qp.drawText(10, y, self.LBL.get(k, k.upper()))
            qp.setPen(QtGui.QColor("#d6e3ef")); qp.drawText(62, y, (self._d.get(k) or "…")[:170])
        qp.setPen(QtGui.QColor("#3a4b5c"))      # ⇲ resize grip, bottom-right
        qp.drawText(w - 14, h - 5, "⇲")
        qp.end()


class GeoMapTab(QtWidgets.QWidget):
    """Geo map (EPSG:4326 plate carrée). The WHOLE known network from this node's addrman
    (getnodeaddresses — ₿itnodes-style, self-sourced, no external API) as a density layer,
    plus the CONNECTED peers with great-circle arcs to our node, coloured & geolocated by
    GeoLite2. Edges are inferred (Core exposes none) and IP geolocation is approximate."""
    W, H = 1440, 720
    def __init__(self):
        super().__init__(); v = QtWidgets.QVBoxLayout(self)
        self.globe = GlobeWidget()                                  # spinning orthographic globe (default view)
        top = QtWidgets.QHBoxLayout()
        self.info = QtWidgets.QLabel("Geo map — GeoLite2" if HAVE_GEOIP else "Geo map — GeoIP DB not found")
        self.info.setStyleSheet("color:#8aa0b4"); top.addWidget(self.info, 1)
        # spin speed + direction: left = west, centre = stop, right = east
        top.addWidget(QtWidgets.QLabel("◀ spin ▶"))
        self.spin_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.spin_slider.setFixedWidth(130)
        self.spin_slider.setRange(-100, 100); self.spin_slider.setToolTip("Auto-spin — left=west · centre=stop · right=east")
        self.spin_slider.valueChanged.connect(lambda val: self.globe.set_auto_speed(val / 100 * 1.5))
        self.spin_slider.setValue(0)                               # DEFAULT NEUTRAL — not spinning
        top.addWidget(self.spin_slider)
        reset = QtWidgets.QPushButton("⟲"); reset.setFixedWidth(34); reset.setToolTip("Reset view (tilt + zoom)")
        reset.clicked.connect(self.globe.reset_view); top.addWidget(reset)
        self.connected = QtWidgets.QCheckBox("connected"); self.connected.setChecked(True)   # ON by default
        self.connected.setToolTip("Plot every CONNECTED peer at its actual location (arcs + live packet flow); "
                                  "peers with no geo data (Tor/unmapped) are listed honestly, never dropped")
        self.connected.toggled.connect(lambda _: self._redraw()); top.addWidget(self.connected)
        self.allnodes = QtWidgets.QCheckBox("🌐 allnodes"); self.allnodes.setToolTip(
            "allnodes — the Bitnodes idea from this node's own data: every node your node KNOWS (addrman via\n"
            "getnodeaddresses, up to 5,000), de-duplicated by address-port and counted by network (IPv4 · IPv6 · onion ·\n"
            "i2p · cjdns) the way Bitnodes counts reachable nodes. Known ≠ connected ≠ verified-reachable: Bitnodes crawls\n"
            "and handshakes every node; ₿ANKON only reads what its node has heard. The nodes CONNECTED to ₿ANKON keep\n"
            "their circles on the map and their ringed dots on the sphere, drawn above the cloud. OFF by default — remembered.")
        self.allnodes.setChecked(QtCore.QSettings("BANKON", "bankon-qt").value("geomap/world", "false") == "true")
        self.allnodes.toggled.connect(self._world_toggled); top.addWidget(self.allnodes)
        # POLITICAL overlay (Natural Earth 110m admin_0 boundary lines) + optional nearest-major-city
        # labels — both persisted across sessions. Borders default ON, cities opt-in.
        _st = QtCore.QSettings("BANKON", "bankon-qt")
        self.borders_chk = QtWidgets.QCheckBox("🗺 borders")
        self.borders_chk.setChecked(_st.value("geomap/borders", "true") == "true")
        self.borders_chk.setToolTip("Political overlay — international boundary lines (Natural Earth 110m, public domain)")
        self.borders_chk.toggled.connect(self._overlay_changed); top.addWidget(self.borders_chk)
        self.cities_chk = QtWidgets.QCheckBox("🏙 cities")
        self.cities_chk.setChecked(_st.value("geomap/cities", "false") == "true")
        self.cities_chk.setToolTip("Label the nearest major city for each located peer (bundled ~800-city table)")
        self.cities_chk.toggled.connect(self._overlay_changed); top.addWidget(self.cities_chk)
        self.utc_chk = QtWidgets.QCheckBox("🕛 UTC lines")
        self.utc_chk.setChecked(_st.value("geomap/utc", "false") == "true")   # OFF by default
        self.utc_chk.setToolTip("UTC hour meridians (every 15°, prime meridian highlighted) + the "
                                "INTERNATIONAL DATE LINE's official zigzag — off by default")
        self.utc_chk.toggled.connect(self._overlay_changed); top.addWidget(self.utc_chk)
        self.sun_chk = QtWidgets.QCheckBox("☀ sun")
        self.sun_chk.setChecked(_st.value("geomap/sun", "true") == "true")       # ON by default: the real clock
        self.sun_chk.setToolTip("The REAL sun: day and night from the UTC clock (declination + equation of time, ≈ ½°).\n"
                                "Globe: the lit hemisphere and a soft twilight terminator. Flat map: the night shade and the ☀ subsolar point.")
        self.sun_chk.toggled.connect(self._overlay_changed); top.addWidget(self.sun_chk)
        self.toggle = QtWidgets.QPushButton("🗺 Flat map"); self.toggle.setToolTip("Switch spinning globe / flat map")
        self.toggle.clicked.connect(self._toggle); top.addWidget(self.toggle)
        # Flat-map projection: plate carrée (EPSG:4326) or the accurate flat-earth
        # azimuthal-equidistant disc (exact distance/azimuth from the North Pole).
        self.projbox = QtWidgets.QComboBox()
        self.projbox.addItems(["Plate Carrée", "flatearth (azimuthal equidistant)"])
        self.projbox.setToolTip("Flat-map projection · flatearth = North-Pole azimuthal-equidistant (accurate 2D)")
        self.projbox.currentIndexChanged.connect(self._on_proj); top.addWidget(self.projbox)
        self.scroll_chk = QtWidgets.QCheckBox("📜 scroll")
        self.scroll_chk.setToolTip("flatearth drawn as an old chart unrolled from a scroll — parchment, ink coasts, rolled ends, "
                                   "compass rose, degree rim · off = the dark chart")
        self.scroll_chk.setChecked(QtCore.QSettings("BANKON", "bankon-qt").value("geomap/scroll", "true") == "true")
        self.scroll_chk.toggled.connect(self._on_scroll); top.addWidget(self.scroll_chk)
        self._scroll_pm = None; self._scroll_key = None
        self.projmode = "plate"
        self.advbtn = QtWidgets.QPushButton("🔬 Advanced")
        self.advbtn.setToolTip("₿ANKON network science from THIS node's live data: 🩺 peer-diversity / "
                               "eclipse-risk health + 📏 latency-vs-distance efficiency. No external calls.")
        self.advbtn.clicked.connect(self._show_advanced); top.addWidget(self.advbtn)
        v.addLayout(top)
        # second control row: GeoIP truth + opt-in price overlay + timezone choice
        row2 = QtWidgets.QHBoxLayout()
        self.acc_chk = QtWidgets.QCheckBox("🎯 accuracy")
        self.acc_chk.setChecked(_st.value("geomap/accuracy", "true") == "true")
        self.acc_chk.setToolTip("GeoIP truth per node ADDRESS: draw GeoLite2's accuracy_radius as a circle — "
                                "the address is somewhere INSIDE it, the dot is only the centroid. "
                                "Tooltips state ±km and the precision tier.")
        self.acc_chk.toggled.connect(self._overlay_changed); row2.addWidget(self.acc_chk)
        self.price_chk = QtWidgets.QCheckBox("🪙 ₿ price")
        self.price_chk.setChecked(_st.value("geomap/price", "false") == "true")
        self.price_chk.setToolTip("OPT-IN external call: poll CoinGecko (free tier, no key) for ₿TC/USD at a casual "
                                  "hourly cadence and overlay the chart on the display — each price marked ON THE HOUR. "
                                  "Off (default) = zero network contact. Drawn completely in-house.")
        self.price_chk.toggled.connect(self._price_toggled); row2.addWidget(self.price_chk)
        self.feed_chk = QtWidgets.QCheckBox("📡 feed")
        self.feed_chk.setChecked(_st.value("geomap/feed", "true") == "true")
        self.feed_chk.setToolTip("Side column beside the globe: live node activity (connections, from this "
                                 "node's log) + transactions (mempool Δ and connected blocks)")
        self.feed_chk.toggled.connect(self._feed_toggled); row2.addWidget(self.feed_chk)
        # 🏆 marks — the Network / Net Map tabs' knowledge overlaid HERE: ★ promoted peers
        # (gold ring), 🏆 measured-fastest medals, 🚫 banned addresses geolocated
        self.marks_chk = QtWidgets.QCheckBox("🏆 marks")
        self.marks_chk.setChecked(_st.value("geomap/marks", "true") == "true")
        self.marks_chk.setToolTip("Overlay what Network / Net Map already know: ★ promoted (addnode) = gold ring · "
                                  "🥇🥈🥉 measured-fastest medals (score/ping) · 🚫 banned addresses as red ✖ "
                                  "at their geolocation")
        self.marks_chk.toggled.connect(self._marks_toggled); row2.addWidget(self.marks_chk)
        self.maxbtn = QtWidgets.QPushButton("⛶ max")
        self.maxbtn.setToolTip("Maximize the geo display to the whole screen — ⤢ retract (or Esc) puts it "
                               "back exactly where it was")
        self.maxbtn.clicked.connect(self._toggle_max); row2.addWidget(self.maxbtn)
        ngb = QtWidgets.QPushButton("🌐 +globe")
        ngb.setToolTip("Create a NEW globe instance in its own window to watch — fed the same live data; "
                       "drag it to any display, close it when done")
        ngb.clicked.connect(self._new_globe); row2.addWidget(ngb)
        # 🏠 local-node overlay toggles — the participant's own node, prominent, actual data
        self.ovl_node = QtWidgets.QCheckBox("🏠 node")
        self.ovl_node.setToolTip("Overlay line: this node's height · sync % · agent (actual getblockchaininfo)")
        self.ovl_net = QtWidgets.QCheckBox("🌐 net")
        self.ovl_net.setToolTip("Overlay line: peers (out/in) · live ▼/▲ B/s totals · our address")
        self.ovl_blocks = QtWidgets.QCheckBox("⛓ blocks")
        self.ovl_blocks.setToolTip("Overlay line: chain tip · tip age · headers")
        self.ovl_fees = QtWidgets.QCheckBox("⛽ fees")
        self.ovl_fees.setToolTip("Overlay line: the fee LOG kept by the Console (sampled every 5 min from "
                                 "this node) — next-block now + trend · 24h median · range · economical")
        for key, c in (("ovl_node", self.ovl_node), ("ovl_net", self.ovl_net),
                       ("ovl_blocks", self.ovl_blocks), ("ovl_fees", self.ovl_fees)):
            c.setChecked(_st.value("geomap/" + key, "true") == "true")
            c.toggled.connect(self._nodeinfo_changed); row2.addWidget(c)
        row2.addWidget(QtWidgets.QLabel("🕐 tz"))
        self.tz_box = QtWidgets.QComboBox()
        self.tz_box.addItems(["UTC", "local"] + [f"UTC{h:+d}" for h in range(-12, 15) if h])
        self.tz_box.setCurrentText(_st.value("geomap/tz", "UTC"))
        self.tz_box.setToolTip("Timezone for every timestamp on this map (hour marks, updated-at, addrman as-of) — "
                               "UTC by default, or local / a fixed UTC offset")
        self.tz_box.currentTextChanged.connect(self._tz_changed); row2.addWidget(self.tz_box)
        row2.addStretch(1)
        v.addLayout(row2)
        self.scene = QtWidgets.QGraphicsScene(); self.view = QtWidgets.QGraphicsView(self.scene)
        self.view.setRenderHint(QtGui.QPainter.Antialiasing)
        self.view.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        self.view.setDragMode(QtWidgets.QGraphicsView.NoDrag)            # our own drag: pan with WRAP (see eventFilter)
        self.view.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); self.view.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.view.viewport().installEventFilter(self)                     # wheel = zoom (LOD follows) · drag = pan
        self.view.viewport().setCursor(QtCore.Qt.OpenHandCursor)
        self._vscale = 1.0; self._lod = {"utc": [], "cities": []}
        self._pan = None; self._pan_press = None; self._panning = False; self._tiles = []; self._disc_rect = QtCore.QRectF(0, 0, 1, 1)
        self.view.setStyleSheet("background:#05080d;border:2px solid #00BFFF;border-radius:8px")
        self.advanced = AdvancedGeoWidget(self._my_latlon, lambda: self._peers)
        self.stack = QtWidgets.QStackedWidget(); self.stack.addWidget(self.globe); self.stack.addWidget(self.view); self.stack.addWidget(self.advanced)
        # RIGHT data column — the empty flank beside the globe becomes OUTPUT from the local
        # node's perspective: live connection activity (top) + transactions/blocks (bottom).
        # The LEFT flank stays clear for the 🛠 admin popup's geo-map dock.
        self.feed = QtWidgets.QWidget(); fv = QtWidgets.QVBoxLayout(self.feed)
        fv.setContentsMargins(6, 0, 0, 0); fv.setSpacing(4)
        self.feed.setFixedWidth(285)
        _t1 = QtWidgets.QLabel("📡 node activity — this node's log")
        _t1.setStyleSheet("color:#00BFFF;font-weight:700"); fv.addWidget(_t1)
        self.act_list = QtWidgets.QListWidget()
        self.act_list.setStyleSheet("font-size:11px"); self.act_list.setWordWrap(False)
        self.act_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        fv.addWidget(self.act_list, 3)
        _t2 = QtWidgets.QLabel("🧾 transactions — mempool & blocks")
        _t2.setStyleSheet("color:#F7931A;font-weight:700"); fv.addWidget(_t2)
        self.tx_list = QtWidgets.QListWidget()
        self.tx_list.setStyleSheet("font-size:11px"); self.tx_list.setWordWrap(False)
        self.tx_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        fv.addWidget(self.tx_list, 2)
        self.feed.setVisible(_st.value("geomap/feed", "true") == "true")
        mid = QtWidgets.QHBoxLayout(); mid.setSpacing(0)
        mid.addWidget(self.stack, 1); mid.addWidget(self.feed)
        v.addLayout(mid, 1)
        self._mid = mid                         # ⛶ max lifts the stack out and retracts it here
        self._max_win = None
        self._watchers = []                     # 🌐 +globe: (window, GlobeWidget) mirrors
        self.stack.installEventFilter(self)     # any stack resize (tab OR fullscreen) → re-place overlays
        self._mp_prev = None                    # (txcount, t) for the mempool Δ line
        self._fast, self._favs, self._banned = {}, set(), []   # 🏆 Net Map knowledge
        # 🪙 price OVERLAY floats over whichever view is showing (globe / flat / flatearth / advanced)
        self.price_overlay = PriceOverlay(self.stack, self._tzfmt)
        self.price_feed = None                  # the host's shared PriceFeed (attach_price) — one poll for every card
        # 🏠 local-node OVERLAY (top-left counterpart) + its data + a 1 s clock in the chosen tz
        self.node_overlay = NodeInfoOverlay(self.stack, self._tzfmt)
        self.node_overlay.on_layout = lambda: self._card_dropped(self.node_overlay, "nodeovl")
        self.node_overlay.on_compact = lambda _c: self._place_overlays()        # vertical optimise: re-stack on shrink/grow
        self.price_overlay.on_layout = lambda: self._card_dropped(self.price_overlay, "priceovl")
        self.price_overlay.compact_changed.connect(self._price_compacted)   # the node card slides up under a one-line price
        self._bci = {}
        self._clock_t = QtCore.QTimer(self); self._clock_t.timeout.connect(self._clock_tick)
        self._clock_t.start(1000)
        # legend is a TOGGLE — open it for the tallies, close it to give the globe the room
        self.legend_btn = QtWidgets.QToolButton(); self.legend_btn.setCheckable(True)
        self.legend_btn.setChecked(_st.value("geomap/legend", "true") == "true")
        self.legend_btn.setStyleSheet("QToolButton{border:0;color:#8aa0b4;font-weight:700;font-size:11px}")
        self.legend_btn.setToolTip("Open/close the tallies: peers by country · top ASNs · by speed · by uptime")
        self.legend_btn.toggled.connect(self._legend_toggled)
        v.addWidget(self.legend_btn)
        self.legend = QtWidgets.QLabel(""); self.legend.setStyleSheet("color:#d6e3ef"); self.legend.setWordWrap(True); v.addWidget(self.legend)
        self._legend_toggled(self.legend_btn.isChecked())
        self._peers, self._ni, self._net, self._act = [], {}, [], []
        self._bg = None; self._bg_n = -1     # cached background pixmap + the node count it was built for
        # PACKET FLOW state — same colour law as the Net Map: orange = actual bytes INTO this
        # node (peer → us along the arc), green = actual bytes OUT (us → peer). Rates are real
        # per-peer B/s deltas between polls, on the same absolute log scale.
        self._prev = {}          # addr -> (bytesrecv, bytessent, t)
        self._rates = {}         # addr -> (in B/s, out B/s)
        self._flows = []         # [(arc points [(x,y)…] node→peer, pin, pout)]
        self._fanim = []         # overlay dot items, rebuilt each pulse
        self._fphase = 0.0
        self._ftimer = anim_timer(self, self._flow_pulse, 160)   # was 80 ms; increment doubled
        self._live_t = anim_timer(self, self._live_tick, 5000)   # live flow: 5 s peer poll while visible
        self.open_logs_for = None; self.open_netlog_for = None      # host hooks: (addr, peer id) → the Logs / Net Log tabs
        self.globe.on_peer_menu = self._peer_menu
        self._night_items = []; self._sun_t = anim_timer(self, self._sun_tick, 60000)   # the terminator moves ¼° a minute
        cities_ensure_full()      # complete GeoNames city list loads in the background (lazy, ~1s)
        # DNS-named peers (addnode'd seed hostnames ride getpeerinfo.addr verbatim) resolve
        # here once per session so they can be plotted — labeled approximate, never implied exact
        self._dns = {}
        if self.price_chk.isChecked() and self.price_feed is None:   # standalone (no host feed yet): show the card
            self.price_overlay.setVisible(True)
        self._update_nodeinfo()                 # 🏠 overlay up from the start (per its toggles)
    def _peer_ip(self, p):
        """Peer's plottable IP: literal addr, or the session-resolved IP of a DNS-named peer."""
        host = (p.get("addr") or "").rsplit(":", 1)[0].strip("[]")
        return (host if is_ip_literal(host) else self._dns.get(host)), host
    def _resolve_hostnames(self, peers):
        todo = []
        for p in peers or []:
            host = (p.get("addr") or "").rsplit(":", 1)[0].strip("[]")
            if host and not is_ip_literal(host) and host not in self._dns:
                todo.append(host)
        if not todo:
            return
        def work(hs=sorted(set(todo))):
            import socket as _s
            out = {}
            for h in hs:
                try:
                    out[h] = _s.getaddrinfo(h, 8333, _s.AF_INET)[0][4][0]
                except Exception:
                    out[h] = None                    # cache the miss — no repeat lookups
            return out
        spawn_fn(work, lambda d: (self._dns.update(d or {}), self._redraw()))
    def _toggle(self):
        # Globe (0) ⇄ Flat (1); from Advanced (2) go back to Globe.
        i = 1 if self.stack.currentIndex() == 0 else 0
        self.stack.setCurrentIndex(i)
        self.toggle.setText("🗺 Flat map" if i == 0 else "🌐 Globe")
    def _show_advanced(self):
        self.advanced.refresh_data()           # compute from the CURRENT peers, every open
        self.stack.setCurrentIndex(2)
    def _on_scroll(self, on):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/scroll", "true" if on else "false")
        self._bg = None; self._scroll_pm = None; self._redraw()
    @property
    def _scroll(self):
        return self.projmode == "flatearth" and getattr(self, "scroll_chk", None) is not None and self.scroll_chk.isChecked()
    # parchment palette (ink on aged paper)
    INK = {"paper": "#e3cd9a", "paper_edge": "#b98f52", "sea": "#cfc39a", "sea_rim": "#b7a774", "land": "#d8b273",
           "coast": "#5e3f17", "border": "#8a6a3a", "grat": "#7a5a30", "label": "#4e3414", "rim": "#3e2810", "roll": "#9c7440"}
    def _scroll_sheet(self, rect, band_y):
        """The scroll itself (cached): parchment sheet with a vignette and fibres, rolled ends top and bottom,
        a title cartouche and a compass rose in the corners the disc leaves free."""
        key = (int(rect.width()), int(rect.height()), int(band_y))
        if self._scroll_pm is not None and self._scroll_key == key: return self._scroll_pm
        import random
        W, H = int(rect.width()), int(rect.height()); pm = QtGui.QPixmap(W, H); pm.fill(QtCore.Qt.transparent)
        qp = QtGui.QPainter(pm); qp.setRenderHint(QtGui.QPainter.Antialiasing); I = self.INK
        roll = 26; sx0, sx1 = 14, W - 14; sy0, sy1 = roll / 2, H - roll / 2
        g = QtGui.QRadialGradient(W / 2, H / 2, max(W, H) * 0.62)                       # paper: lighter centre, aged edges
        g.setColorAt(0.0, QtGui.QColor("#efdcad")); g.setColorAt(0.7, QtGui.QColor(I["paper"])); g.setColorAt(1.0, QtGui.QColor(I["paper_edge"]))
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(g)); qp.drawRect(QtCore.QRectF(sx0, sy0, sx1 - sx0, sy1 - sy0))
        rnd = random.Random(2048)                                                       # fibres + foxing, deterministic
        for _ in range(int(W * H / 260)):
            x, y = rnd.uniform(sx0, sx1), rnd.uniform(sy0, sy1); a = rnd.randint(8, 26)
            qp.setPen(QtGui.QPen(QtGui.QColor(110, 78, 34, a), 0.6)); qp.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + rnd.uniform(-3, 3), y + rnd.uniform(-1, 1)))
        for _ in range(14):
            x, y, r = rnd.uniform(sx0, sx1), rnd.uniform(sy0, sy1), rnd.uniform(4, 16)
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(140, 96, 40, rnd.randint(10, 24))); qp.drawEllipse(QtCore.QPointF(x, y), r, r * 0.8)
        for xe, d in ((sx0, 1), (sx1, -1)):                                              # side shading where the paper curls
            lg = QtGui.QLinearGradient(xe, 0, xe + d * 18, 0); lg.setColorAt(0, QtGui.QColor(90, 60, 25, 90)); lg.setColorAt(1, QtGui.QColor(90, 60, 25, 0))
            qp.setBrush(QtGui.QBrush(lg)); qp.drawRect(QtCore.QRectF(min(xe, xe + d * 18), sy0, 18, sy1 - sy0))
        for yc in (sy0, sy1):                                                            # the two ROLLS
            lg = QtGui.QLinearGradient(0, yc - roll / 2, 0, yc + roll / 2)
            for t, c in ((0, "#4a3214"), (0.25, I["roll"]), (0.45, "#e9d29c"), (0.7, I["roll"]), (1, "#3a270f")): lg.setColorAt(t, QtGui.QColor(c))
            qp.setBrush(QtGui.QBrush(lg)); qp.setPen(QtGui.QPen(QtGui.QColor("#2e1e0a"), 1))
            qp.drawRoundedRect(QtCore.QRectF(2, yc - roll / 2, W - 4, roll), roll / 2, roll / 2)
            for xe in (2, W - 2):                                                        # wooden end knobs
                qp.setBrush(QtGui.QColor("#3b2208")); qp.drawEllipse(QtCore.QPointF(xe, yc), 5, roll / 2 + 2)
            qp.setPen(QtGui.QPen(QtGui.QColor(255, 240, 200, 70), 1)); qp.drawLine(QtCore.QPointF(roll, yc - roll * 0.22), QtCore.QPointF(W - roll, yc - roll * 0.22))
        cx, cy = W / 2, (band_y - rect.top()) / 2 + roll / 2                           # disc centre in sheet coordinates
        f = QtGui.QFont("serif"); f.setItalic(True); f.setBold(True); f.setPointSize(15); qp.setFont(f); qp.setPen(QtGui.QColor(I["label"]))
        qp.drawText(QtCore.QPointF(sx0 + 18, sy0 + roll / 2 + 26), "₿ANKON")
        f.setPointSize(8); f.setBold(False); qp.setFont(f)
        qp.drawText(QtCore.QPointF(sx0 + 18, sy0 + roll / 2 + 42), "terra plana · azimuthal equidistant")
        qp.drawText(QtCore.QPointF(sx0 + 18, sy0 + roll / 2 + 55), "true distance & bearing from the Pole")
        rx, ry, rr = sx1 - 62, sy0 + roll / 2 + 58, 36                                   # compass rose
        qp.setPen(QtGui.QPen(QtGui.QColor(I["rim"]), 0.8)); qp.setBrush(QtCore.Qt.NoBrush)
        qp.drawEllipse(QtCore.QPointF(rx, ry), rr * 0.62, rr * 0.62); qp.drawEllipse(QtCore.QPointF(rx, ry), rr * 0.7, rr * 0.7)
        for k in range(8):
            a = math.radians(k * 45); L = rr if k % 2 == 0 else rr * 0.55; wdt = 6 if k % 2 == 0 else 4
            tip = QtCore.QPointF(rx + L * math.sin(a), ry - L * math.cos(a))
            l = QtCore.QPointF(rx + wdt * math.sin(a - math.pi / 2), ry - wdt * math.cos(a - math.pi / 2))
            r_ = QtCore.QPointF(rx + wdt * math.sin(a + math.pi / 2), ry - wdt * math.cos(a + math.pi / 2))
            qp.setBrush(QtGui.QColor(I["rim"])); qp.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(rx, ry), l, tip]))
            qp.setBrush(QtGui.QColor("#e8d3a0")); qp.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(rx, ry), r_, tip]))
        f.setItalic(False); f.setBold(True); f.setPointSize(8); qp.setFont(f); qp.setPen(QtGui.QColor(I["label"]))
        qp.drawText(QtCore.QRectF(rx - 10, ry - rr - 15, 20, 12), QtCore.Qt.AlignCenter, "N")
        qp.end(); self._scroll_pm, self._scroll_key = pm, key
        return pm
    def _on_proj(self, i):
        self.projmode = "flatearth" if i == 1 else "plate"
        self._bg = None                        # projection changed → rebuild background
        self._pan = None; self._vscale = 1.0
        self.stack.setCurrentIndex(1)          # show the flat map so the change is visible
        self.toggle.setText("🌐 Globe")
        self._redraw()
    def _overlay_changed(self, _on):
        st = QtCore.QSettings("BANKON", "bankon-qt")
        st.setValue("geomap/borders", "true" if self.borders_chk.isChecked() else "false")
        st.setValue("geomap/cities", "true" if self.cities_chk.isChecked() else "false")
        st.setValue("geomap/accuracy", "true" if self.acc_chk.isChecked() else "false")
        st.setValue("geomap/utc", "true" if self.utc_chk.isChecked() else "false")
        self.globe.show_borders = self.borders_chk.isChecked()
        self.globe.show_acc = self.acc_chk.isChecked()
        self.globe.show_utc = self.utc_chk.isChecked()
        st.setValue("geomap/sun", "true" if self.sun_chk.isChecked() else "false")
        self.globe.show_sun = self.sun_chk.isChecked(); self.globe.update()
        for _w, g in self._watchers: g.show_sun = self.globe.show_sun; g.update()
        self._bg = None                        # borders/UTC lines live in the cached background pixmap
        self._redraw(); self.globe.update()
    # ── timezone choice (UTC default · local · fixed UTC offset) — every stamp on this map ──
    def _tzfmt(self, epoch, fmt="%H:%M"):
        try:
            choice = self.tz_box.currentText()
        except Exception:
            choice = "UTC"
        if choice == "local":
            return time.strftime(fmt, time.localtime(epoch))
        off = int(choice[3:]) * 3600 if len(choice) > 3 else 0
        return time.strftime(fmt, time.gmtime(epoch + off))
    def _tz_changed(self, txt):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/tz", txt)
        self.price_overlay.update(); self._redraw()
    # ── 🪙 ₿ price (CoinGecko free tier) — OPT-IN, casual hourly, marked on the hour ──
    def attach_price(self, feed):
        """Subscribe this map's 🪙 card (and its checkbox) to the host's ONE PriceFeed."""
        self.price_feed = feed
        feed.updated.connect(self.price_overlay.set_data); feed.failed.connect(self.price_overlay.set_error)
        feed.toggled.connect(self._feed_toggled)
        if feed.series or feed.spot: self.price_overlay.set_data(feed.series, feed.spot)
        self._feed_toggled(feed.enabled)
    def _feed_toggled(self, on):
        self.price_chk.blockSignals(True); self.price_chk.setChecked(on); self.price_chk.blockSignals(False)
        self.price_overlay.setVisible(on)
        if on: self._place_overlays()
    def _price_toggled(self, on):
        if self.price_feed is not None: self.price_feed.set_enabled(on)   # the feed persists the choice
        else: QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/price", "true" if on else "false")
        self.price_overlay.setVisible(on)
        if on: self._place_overlays()
    def _place_overlays(self):
        # both cards: remembered dock corner (TL/TR/BL/BR) or the remembered free spot +
        # size. DEFAULT = TOP-RIGHT for both — off the globe's face — with the 🏠 card
        # sliding in just below the 🪙 price card when they share that corner.
        self._place_card(self.price_overlay, "priceovl",
                         min(360, max(240, self.stack.width() - 24)), 150)
        ty = (self.price_overlay.geometry().bottom() + 8
              if self.price_overlay.isVisible() else 10)
        self._place_card(self.node_overlay, "nodeovl", int(self.stack.width() * 0.4),
                         self.node_overlay.wanted_height(), ty_tr=ty)
    def _price_compacted(self, on):
        """VERTICAL OPTIMISE: a card sitting directly under the price card follows its bottom edge up (shrink) or down (grow)."""
        po, no = self.price_overlay, self.node_overlay
        old_bottom = po.y() + (getattr(po, "_full_h", 150) if on else po.COMPACT_H)
        overlap = no.x() < po.x() + max(po.width(), getattr(po, "_full_w", po.width())) and po.x() < no.x() + no.width()
        if overlap and abs(no.y() - (old_bottom + 8)) <= 24:
            no.move(no.x(), po.y() + po.height() + 8)
            st = QtCore.QSettings("BANKON", "bankon-qt")              # remember the spot as FREE — no corner snap here
            try: old = [int(t) for t in (st.value("geomap/nodeovl_geom") or "").split(",")]; ow, oh = old[2], old[3]
            except Exception: ow, oh = no.width(), no.height()
            if not getattr(no, "compact", False): ow, oh = no.width(), no.height()
            st.setValue("geomap/nodeovl", "free"); st.setValue("geomap/nodeovl_geom", f"{no.x()},{no.y()},{ow},{oh}")
        else:
            self._place_overlays()
    def _place_card(self, card, key, def_w, def_h, ty_tr=10):
        if card._drag is not None or card._resz is not None:
            return                               # never yank a card while the hand is on it
        st = QtCore.QSettings("BANKON", "bankon-qt")
        dock = st.value(f"geomap/{key}", "TR")
        try:
            parts = [int(t) for t in (st.value(f"geomap/{key}_geom") or "").split(",")]
            gx, gy, gw = parts[0], parts[1], parts[2]
            gh = parts[3] if len(parts) > 3 else 0
        except Exception:
            gx, gy, gw, gh = 10, 10, 0, 0
        sw, sh = self.stack.width(), self.stack.height()
        nw = max(240, min(gw or def_w, max(240, sw - 20)))
        if getattr(card, "compact", False) and hasattr(card, "compact_width"): nw = min(card.compact_width(), sw - 20)   # horizontal optimise
        nh = card._resize_h(gh or def_h)
        pos = {"TL": (10, 10), "TR": (sw - nw - 10, ty_tr),
               "BL": (10, sh - nh - 10), "BR": (sw - nw - 10, sh - nh - 10)}.get(dock)
        if pos is None:                          # free — clamp the remembered spot into view
            pos = (max(0, min(gx, sw - nw)), max(0, min(gy, sh - nh)))
        card.setGeometry(pos[0], pos[1], nw, nh)
        card.raise_()
    def eventFilter(self, obj, ev):
        if obj is getattr(self, "stack", None) and ev.type() == QtCore.QEvent.Resize:
            self._place_overlays()
        elif obj is self.view.viewport() and ev.type() == QtCore.QEvent.MouseButtonPress and ev.button() == QtCore.Qt.LeftButton:
            self._pan_press = (ev.position(), self.view.mapToScene(self.view.viewport().rect().center())); self._panning = False
            return False                                                  # items still get their clicks
        elif obj is self.view.viewport() and ev.type() == QtCore.QEvent.MouseMove and self._pan_press is not None:
            p0, c0 = self._pan_press
            if not self._panning and (ev.position() - p0).manhattanLength() < 4: return False
            self._panning = True; self.view.viewport().setCursor(QtCore.Qt.ClosedHandCursor)
            t = self.view.transform(); sx, sy = t.m11() or 1.0, t.m22() or 1.0
            c = QtCore.QPointF(c0.x() - (ev.position().x() - p0.x()) / sx, c0.y() - (ev.position().y() - p0.y()) / sy)
            w = self._wrap_center(c)
            if w != c:                                                    # crossed an edge: re-anchor the drag on the real map
                self._pan_press = (ev.position(), w); c = w
            self._pan = c; self.view.centerOn(c)
            return True
        elif obj is self.view.viewport() and ev.type() == QtCore.QEvent.MouseButtonRelease and self._pan_press is not None:
            was = self._panning; self._pan_press = None; self._panning = False
            self.view.viewport().setCursor(QtCore.Qt.OpenHandCursor)
            return was
        elif obj is self.view.viewport() and ev.type() == QtCore.QEvent.MouseButtonDblClick:
            self._pan = None; self._vscale = 1.0; self._fit_keep()         # double-click = the whole world, centred
            return True
        elif obj is self.view.viewport() and ev.type() == QtCore.QEvent.Wheel:
            d = ev.angleDelta().y()
            if d:
                ns = max(1.0, min(8.0, self._vscale * (1.15 if d > 0 else 1 / 1.15)))
                if ns != self._vscale:
                    self.view.scale(ns / self._vscale, ns / self._vscale); self._vscale = ns
                    c = self._wrap_center(self.view.mapToScene(self.view.viewport().rect().center()))
                    self._pan = c; self.view.centerOn(c)
                    self._apply_lod()
            return True
        return super().eventFilter(obj, ev)
    def _apply_lod(self):
        """Flat-map LEVEL OF DETAIL: the global view keeps every third UTC hour and a dozen city
        names; zoom in (wheel) and the rest surface — nothing overlaps at the scale you are at."""
        vs = self._vscale
        for t in self._lod["utc"]:
            hh = t.data(0); t.setVisible(hh % 3 == 0 or vs >= 1.6)
        for i, t in enumerate(self._lod["cities"]):
            t.setVisible(i < 12 or vs >= 1.8)
    # ── ⛶ maximize the geo display to the screen · ⤢ retract to its original position ──
    def _toggle_max(self):
        if self._max_win is None:
            w = self._max_win = QtWidgets.QWidget(None)
            w.setWindowTitle("🌍 ₿ANKON Geo Map — fullscreen (Esc or ⤢ to retract)")
            lay = QtWidgets.QVBoxLayout(w); lay.setContentsMargins(4, 4, 4, 4)
            bar = QtWidgets.QHBoxLayout()
            back = QtWidgets.QPushButton("⤢ retract")
            back.setToolTip("Return the geo display to its place in the tab (Esc works too)")
            back.clicked.connect(self._toggle_max); bar.addWidget(back); bar.addStretch(1)
            lay.addLayout(bar)
            self.stack.setParent(None); lay.addWidget(self.stack, 1)   # overlays ride along
            w.keyPressEvent = lambda e: self._toggle_max() if e.key() == QtCore.Qt.Key_Escape else None
            def _closed(e):
                if self._max_win is not None: self._toggle_max()       # WM close = retract, never lose the stack
                e.accept()
            w.closeEvent = _closed
            w.showFullScreen()
            self.maxbtn.setText("⤢ retract")
        else:
            w, self._max_win = self._max_win, None
            self.stack.setParent(None)
            self._mid.insertWidget(0, self.stack, 1)                   # back to the original position
            w.deleteLater()
            self.maxbtn.setText("⛶ max")
        QtCore.QTimer.singleShot(150, self._place_overlays)
    # ── 🌐 +globe: an extra watcher globe in its own window, fed the same live data ──
    def _new_globe(self):
        """🌐 EXTRACT the world as a ball in its own window: grab to spin, wheel / + − to zoom (0.6–8×),
        arrows to turn, Home to re-centre, resize the window to resize the ball. It is fed the same
        live data (5 s flow poll included) and the same level-of-detail rules as the tab's globe."""
        gw = GlobeWidget()
        win = QtWidgets.QWidget(None)
        win.setWindowTitle("🌐 ₿ANKON world — drag to spin · wheel / + − zoom · arrows · Home")
        lay = QtWidgets.QVBoxLayout(win); lay.setContentsMargins(2, 2, 2, 2); lay.addWidget(gw)
        hint = QtWidgets.QLabel("drag = spin · wheel or + − = zoom in to the cities · arrows = turn · Home = your node · resize the window = resize the world")
        hint.setStyleSheet("color:#5a6b7b;font-size:10px"); hint.setAlignment(QtCore.Qt.AlignCenter); lay.addWidget(hint)
        win.resize(640, 680)
        gw.show_utc = self.globe.show_utc; gw.show_sun = self.globe.show_sun; gw.set_cities(self.globe._cities)
        gw.on_peer_menu = self._peer_menu                      # the extracted world has the same right-click
        gw.show_borders = self.globe.show_borders; gw.show_acc = self.globe.show_acc
        gw.my_tip = self.globe.my_tip
        gw.set_data(list(self.globe._nodes), self.globe._peers, self.globe._my)
        self._watchers.append((win, gw))
        def _closed(e, w=win):
            self._watchers = [(a, b) for (a, b) in self._watchers if a is not w]
            e.accept()
        win.closeEvent = _closed
        win.show()
    def close_aux_windows(self):
        for w, _g in list(self._watchers): w.close()
        if self._max_win is not None: self._toggle_max()
    def _card_dropped(self, card, key):
        # drop → snap-dock to the nearest stack corner (≤40 px) or keep the free spot; remember
        st = QtCore.QSettings("BANKON", "bankon-qt")
        g = card.geometry()
        sw, sh = self.stack.width(), self.stack.height()
        dock = "free"
        for k, (dx, dy) in {"TL": (g.left() - 10, g.top() - 10),
                            "TR": (sw - 10 - g.right(), g.top() - 10),
                            "BL": (g.left() - 10, sh - 10 - g.bottom()),
                            "BR": (sw - 10 - g.right(), sh - 10 - g.bottom())}.items():
            if abs(dx) < 40 and abs(dy) < 40:
                dock = k; break
        st.setValue(f"geomap/{key}", dock)
        if getattr(card, "compact", False):                      # a one-line card saves its POSITION, never its tiny size
            try: old = [int(t) for t in (st.value(f"geomap/{key}_geom") or "").split(",")]; ow, oh = old[2], old[3]
            except Exception: ow, oh = 0, 0
            st.setValue(f"geomap/{key}_geom", f"{g.x()},{g.y()},{ow},{oh}")
        else:
            st.setValue(f"geomap/{key}_geom", f"{g.x()},{g.y()},{g.width()},{g.height()}")
        self._place_overlays()
    # ── 🏠 local-node overlay: prominent, actual data — node/net/blocks toggles + time ──
    def _nodeinfo_changed(self, _on):
        st = QtCore.QSettings("BANKON", "bankon-qt")
        for key, c in (("ovl_node", self.ovl_node), ("ovl_net", self.ovl_net),
                       ("ovl_blocks", self.ovl_blocks), ("ovl_fees", self.ovl_fees)):
            st.setValue("geomap/" + key, "true" if c.isChecked() else "false")
        self._update_nodeinfo()
    def _on_fees(self, d):
        d = d or {}
        now, st, tr = d.get("now") or {}, d.get("stats") or {}, d.get("trend")
        e1 = now.get("e1"); s1 = st.get("e1") or {}
        if not d.get("samples"):
            line = "collecting — the Console logs a sample every 5 min; first stats shortly"
        else:
            line = (f"next ~{e1} sat/vB" + (f" ({tr})" if tr else "") if e1 is not None else "next ?")
            if s1:
                line += f" · 24h p50 {s1.get('p50')} · range {s1.get('min')}–{s1.get('max')}"
            if now.get("e144") is not None:
                line += f" · economical {now['e144']}"
            line += f" · {d.get('samples')} samples"
            if now.get("t"):
                age = time.time() - now["t"]
                line += f" · sampled {fmt_secs(age)} ago"
                if age > 900: line = "STALE " + line
        self.node_overlay.set_data({"fees": line})
    def _on_bci(self, bci, stale):
        self._bci = bci or {}
        self._update_nodeinfo()
    def _clock_tick(self):
        if self.node_overlay.isVisible() and anim_on(self):
            self.node_overlay.set_data({"clock": self._tzfmt(time.time(), "%H:%M:%S")
                                        + " " + self.tz_box.currentText()})
    def _update_nodeinfo(self):
        flags = [k for k, c in (("node", self.ovl_node), ("net", self.ovl_net),
                                ("blocks", self.ovl_blocks), ("fees", self.ovl_fees)) if c.isChecked()]
        self.node_overlay.set_flags(flags)
        self.node_overlay.setVisible(bool(flags))
        if not flags:
            return
        d = {"clock": self._tzfmt(time.time(), "%H:%M:%S") + " " + self.tz_box.currentText()}
        bci = self._bci or {}
        if bci:
            vp = bci.get("verificationprogress") or 0.0
            state = (" (IBD)" if bci.get("initialblockdownload") else
                     " (FULL NODE)" if vp >= 0.9999 else "")
            agent = ((self._ni or {}).get("subversion") or "").replace("/", "")
            _pct = min(Decimal(100), Decimal(str(vp)) * 100)
            _sync = f"{_pct}%" if DISPLAY["mode"] == "scientific" else f"{_pct:.2f}%"
            d["node"] = (f"height {bci.get('blocks', 0):,} · sync {_sync}{state}"
                         + (f" · {agent}" if agent else ""))
            if bci.get("time"):
                d["blocks"] = (f"tip {bci.get('blocks', 0):,} · age {fmt_secs(time.time() - bci['time'])}"
                               + (f" · headers {bci.get('headers', 0):,}" if bci.get("headers") else ""))
        peers = self._peers or []
        if peers or self._ni:
            ni = self._ni or {}
            # AUTHORITATIVE counts: the SAME getnetworkinfo.connections law as the Overview,
            # Network and Control tabs — the peer list only fills gaps, so no display disagrees
            n = ni.get("connections")
            inn = ni.get("connections_in"); out = ni.get("connections_out")
            if n is None:
                n = len(peers); inn = sum(1 for p in peers if p.get("inbound")); out = n - inn
            else:
                if inn is None: inn = sum(1 for p in peers if p.get("inbound"))
                if out is None: out = n - inn
            tin = sum(r[0] for r in self._rates.values()); tout = sum(r[1] for r in self._rates.values())
            la = ni.get("localaddresses") or []
            myip, approx = (la[0].get("address") if la else None), ""
            if not myip:
                from collections import Counter
                seen = Counter((p.get("addrlocal") or "").rsplit(":", 1)[0].strip("[]")
                               for p in peers if p.get("addrlocal"))
                myip = seen.most_common(1)[0][0] if seen else None
                approx = " (approx)" if myip else ""
            rate_txt = (f"live ▼ {fmt_rate(tin)} ▲ {fmt_rate(tout)}" if self._rates
                        else "live ▼ — ▲ — (first sample)")
            d["net"] = (f"{n} peers ({out} out · {inn} in) · {rate_txt}"
                        + (f" · via {myip}{approx}" if myip else ""))
        self.node_overlay.set_data(d)
        self._place_overlays()
    # ── GeoIP accuracy: radius (km) → on-map ellipse for the ACTIVE projection ──
    def _acc_px(self, lat, km):
        if self.projmode == "flatearth":
            # AE from the pole: radial scale is exact (20015 km pole→rim); tangential scale
            # stretches by colat/sin(colat) — return (radial, tangential) for a rotated ellipse
            rr = km * self._AE_R / 20015.0
            colat = math.radians(90 - lat)
            stretch = colat / math.sin(colat) if 0.01 < colat < math.pi - 0.01 else 1.0
            return rr, rr * min(4.0, stretch)
        rx = km / (111.32 * max(0.2, math.cos(math.radians(lat)))) / 360 * self.W
        ry = km / 111.32 / 180 * self.H
        return rx, ry
    def _draw_acc(self, x, y, lat, km, col):
        """Dashed GeoIP-accuracy circle under a located dot — flatearth gets the properly
        ROTATED ellipse (radial axis toward the pole), plate carrée an axis-aligned one."""
        rx, ry = self._acc_px(lat, km)
        if max(rx, ry) < 2.5:
            return
        pen = QtGui.QPen(QtGui.QColor(col.red(), col.green(), col.blue(), 80), 1, QtCore.Qt.DashLine)
        brush = QtGui.QBrush(QtGui.QColor(col.red(), col.green(), col.blue(), 14))
        it = self.scene.addEllipse(-rx, -ry, 2 * rx, 2 * ry, pen, brush)
        it.setPos(x, y)
        if self.projmode == "flatearth":
            cx, cy = self.W / 2, self.H / 2
            it.setRotation(math.degrees(math.atan2(y - cy, x - cx)))   # radial axis outward
    @staticmethod
    def _acc_tier(km):
        return ("precise" if km <= 20 else "city-level" if km <= 100
                else "region-level" if km <= 500 else "country-level")
    # Flat-map point projection → scene (x, y). Dispatches on the selected mode.
    _AE_R = 350.0
    def proj(self, lon, lat):
        if self.projmode == "flatearth":
            return azimuthal_equidistant(lat, lon, self.W / 2, self.H / 2, self._AE_R)
        return ((lon + 180) / 360 * self.W, (90 - lat) / 180 * self.H)
    def refresh(self):
        spawn("getpeerinfo", self._on_peers, timeout=10)
        spawn("getnetworkinfo", self._on_ni, timeout=8)
        spawn("getblockchaininfo", self._on_bci, timeout=10)   # 🏠 overlay: height/sync/tip age
        if self.ovl_fees.isChecked():                          # ⛽ overlay: the Console's fee log
            spawn_fn(lambda: fetch_json("/api/fees?hours=24"), self._on_fees)
        if self.feed_chk.isChecked():                          # 🧾 feed: mempool Δ + blocks
            spawn("getmempoolinfo", self._on_mpi, timeout=8)
            spawn_fn(lambda: fetch_json("/api/recentblocks?n=6").get("blocks", []), self._on_feed_blocks)
        if self.marks_chk.isChecked():                         # 🏆 the Net Map's knowledge
            spawn_fn(lambda: fetch_json("/api/node/fastnodes"), self._on_fast)
            spawn_fn(lambda: fetch_json("/api/node/favourites"), self._on_favs)
            spawn("listbanned", self._on_banned, timeout=10)
        if self.allnodes.isChecked():                        # off = peers only; on = whole addrman
            spawn_fn(lambda: known_nodes(5000), self._on_net)
        else:
            self._net = []; self._redraw()
        spawn_fn(lambda: fetch_json("/api/netactivity?n=60"), self._on_act)   # log-based geo fallback (works during choke)
    def _update_rates(self, peers):
        """Per-peer live B/s from getpeerinfo byte counters — monotonic deltas (a clock jump can't
        fake a burst). A sample whose counters did not move within 10 s is the console's cache,
        not new truth: it is skipped so the comets never flicker to zero between refreshes."""
        import time as _t
        now = _t.monotonic()
        for p in (peers or []):
            a = p.get("addr"); br, bs = p.get("bytesrecv", 0), p.get("bytessent", 0)
            prev = self._prev.get(a)
            if prev:
                dt = now - prev[2]
                if br == prev[0] and bs == prev[1] and dt < 10: continue
                dt = max(0.001, dt)
                rin, rout = max(0, br - prev[0]) / dt, max(0, bs - prev[1]) / dt
                oin, oout = self._rates.get(a, (rin, rout))
                self._rates[a] = (0.6 * rin + 0.4 * oin, 0.6 * rout + 0.4 * oout)   # light EMA: variance kept, jitter damped
            self._prev[a] = (br, bs, now)
        live = {p.get("addr") for p in peers or []}   # departed peers must not haunt the totals
        self._rates = {a: r for a, r in self._rates.items() if a in live}
        self._prev = {a: s for a, s in self._prev.items() if a in live}
    def _peer_menu(self, kind, pk):
        addr, pid = pk.get("addr"), pk.get("id")
        if kind == "logs" and self.open_logs_for: self.open_logs_for(addr, pid)
        elif kind == "netlog" and self.open_netlog_for: self.open_netlog_for(addr, pid)
    def _sun_tick(self):
        if anim_on(self.globe): self.globe.update()
        if anim_on(self.view): self._draw_night()
    def _draw_night(self):
        """Flat map: shade the night hemisphere for the real sun right now and mark the subsolar point."""
        for it in self._night_items:
            try: self.scene.removeItem(it)
            except Exception: pass
        self._night_items = []
        if not self.sun_chk.isChecked() or self.projmode != "plate": return
        decl, slon = subsolar(); d = math.radians(decl)
        pts = []
        for lon in range(-180, 181, 3):                     # the terminator: cos(zenith) = 0
            lat = math.degrees(math.atan2(-math.cos(math.radians(lon - slon)), math.tan(d))) if abs(d) > 1e-6 else 0.0
            pts.append(QtCore.QPointF(*self.proj(lon, max(-89.9, min(89.9, lat)))))
        pole = -90 if decl > 0 else 90                      # the pole in darkness
        poly = QtGui.QPolygonF(pts + [QtCore.QPointF(*self.proj(180, pole)), QtCore.QPointF(*self.proj(-180, pole))])
        it = self.scene.addPolygon(poly, QtGui.QPen(QtGui.QColor(72, 178, 242, 60), 0.8), QtGui.QBrush(QtGui.QColor(2, 6, 14, 110)))
        it.setZValue(0.5); self._night_items.append(it)
        sx, sy = self.proj(slon, decl)
        sun = self.scene.addEllipse(sx - 4, sy - 4, 8, 8, QtGui.QPen(QtGui.QColor("#FFD37A"), 1), QtGui.QBrush(QtGui.QColor(255, 211, 122, 160)))
        sun.setZValue(0.6); sun.setToolTip(f"☀ subsolar point {decl:+.1f}°, {slon:+.1f}° · {time.strftime('%H:%M UTC', time.gmtime())}")
        self._night_items.append(sun)
    def _live_tick(self):
        # the image follows the ACTUAL activity: a 5 s peer poll while the map (or an extracted
        # world) is on screen; comets are re-driven in place — no scene rebuild, no texture work
        if not (anim_on(self.stack) or any(anim_on(g) for _w, g in self._watchers)): return
        spawn("getpeerinfo", self._on_live, timeout=8)
    def _on_live(self, peers, stale):
        if stale and not peers: return
        before = dict(self._rates)
        self._update_rates(peers)
        bursts = {}                                   # a REAL burst: the rate more than doubled and is >2 KiB/s
        for a, (ri, ro) in self._rates.items():
            oi, oo = before.get(a, (0.0, 0.0)); new = ri + ro
            bursts[a] = 1.0 if (new > 2048 and new > 2.0 * max(1.0, oi + oo)) else 0.0
        for pk in self.globe._peers:                  # the watcher globes share these very dicts
            ri, ro = self._rates.get(pk.get("addr"), (0.0, 0.0))
            pk["pin"], pk["pout"] = _flow_frac(ri), _flow_frac(ro)
            pk["rate_s"] = f"▼ {fmt_rate(ri)} ▲ {fmt_rate(ro)}" if (ri >= 256 or ro >= 256) else ""
            pk["burst"] = max(bursts.get(pk.get("addr"), 0.0), pk.get("burst", 0.0) * 0.5)   # flashes, then decays
        for fl in self._flows:                        # flat map lanes: [pts, pin, pout, q, addr, burst]
            ri, ro = self._rates.get(fl[4], (0.0, 0.0))
            fl[1], fl[2] = _flow_frac(ri), _flow_frac(ro)
            if len(fl) > 5: fl[5] = max(bursts.get(fl[4], 0.0), fl[5] * 0.5)
    def _on_peers(self, peers, stale):
        self._update_rates(peers)
        self._peers = peers or []
        self._resolve_hostnames(self._peers)     # DNS-named peers → plottable (async, once/session)
        self._redraw()
    def _on_ni(self, ni, stale): self._ni = ni or {}; self._redraw()
    def _on_net(self, nodes): self._net = nodes or []; self._redraw()
    def _on_act(self, d):
        self._act = (d or {}).get("events", [])
        self._fill_act_feed()
        self._redraw()
    def _census_txt(self, net_when, kn):
        c = network_census(); bn = c.get("by_net") or {}
        order = ("ipv4", "ipv6", "onion", "i2p", "cjdns")
        parts = " · ".join(f"{k} {bn[k]:,}" for k in order if bn.get(k)) + "".join(f" · {k} {v:,}" for k, v in bn.items() if k not in order)
        return (f"🌐 allnodes {c.get('total', kn):,} known ({parts}) · {kn:,} on the map, {c.get('unlocated', 0):,} without a position"
                + (f" · globe draws {min(700, kn)}" if kn > 700 else "") + f" @ {net_when}")
    def _world_toggled(self, on):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/world", "true" if on else "false")
        self.refresh()
    def showEvent(self, e):
        # DEFAULT open = the GLOBE, centred on the local node; flat/advanced are one click
        # away. A hand-rotated view is respected — only an untouched globe re-centres.
        if self.stack.currentIndex() != 0:
            self.stack.setCurrentIndex(0)
            self.toggle.setText("🗺 Flat map")
        if not self.globe._touched and self.globe._my:
            self.globe.center_on(self.globe._my[0], self.globe._my[1])
        super().showEvent(e)
    def _legend_toggled(self, on):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/legend", "true" if on else "false")
        self.legend.setVisible(on)
        self.legend_btn.setText(("▾" if on else "▸") + " peers by country · ASNs · speed · uptime"
                                + ("" if on else "   (click to open)"))
    # ── 🏆 marks: Network / Net Map knowledge reused on the geo display ──
    def _marks_toggled(self, on):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/marks", "true" if on else "false")
        if on: self.refresh()
        else: self._fast, self._favs, self._banned = {}, set(), []; self._redraw()
    def _on_fast(self, d):
        idx = (d or {}).get("nodes") or {}
        rows = sorted((v for v in (idx.values() if isinstance(idx, dict) else idx) if isinstance(v, dict)),
                      key=lambda x: (-(x.get("score") or 0), x.get("pingMs") or 9e9))[:12]
        self._fast = {r.get("addr"): (i, r.get("pingMs"), r.get("score") or 0) for i, r in enumerate(rows)}
        self._redraw()
    def _on_favs(self, d):
        self._favs = {v.get("addr") for v in ((d or {}).get("nodes") or []) if v.get("addr")}
        self._redraw()
    def _on_banned(self, rows, stale):
        self._banned = [(b.get("address", "").split("/")[0], b.get("banned_until", 0))
                        for b in (rows or [])][:50]
        self._redraw()
    # ── 📡/🧾 side feeds: OUTPUT from the local node's perspective ──
    def _feed_toggled(self, on):
        QtCore.QSettings("BANKON", "bankon-qt").setValue("geomap/feed", "true" if on else "false")
        self.feed.setVisible(on)
        if on: self.refresh()
    _ACT_ICO = {"connected": ("✚", "#16C784"), "inbound": ("◂", "#00BFFF"),
                "failed": ("✖", "#f85149"), "disconnect": ("−", "#F7931A"), "local": ("🏠", "#F7931A")}
    def _fill_act_feed(self):
        self.act_list.clear()
        for e in reversed((self._act or [])[-40:]):            # newest first
            ico, colr = self._ACT_ICO.get(e.get("kind"), ("·", "#8aa0b4"))
            when = (e.get("time") or "")[-8:]
            addr = (e.get("addr") or e.get("text") or "")[:26]
            ip = addr.rsplit(":", 1)[0].strip("[]")
            g = geolocate(ip) if is_ip_literal(ip) else None
            it = QtWidgets.QListWidgetItem(f"{when} {ico} {addr}" + (f" {flag(g['iso'])}" if g else ""))
            it.setForeground(QtGui.QColor(colr))
            it.setToolTip(f"{e.get('kind')} · {e.get('addr') or ''} · {e.get('subver') or ''}"
                          + (f" · {g['country']}" if g else ""))
            self.act_list.addItem(it)
    def _on_mpi(self, mp, stale):
        mp = mp or {}
        now = time.time()
        n = mp.get("size")
        if n is None: return
        vb = int(mp.get("bytes", 0))
        line = f"mempool {n:,} tx · " + (f"{sci_int(vb, 4)} vB" if DISPLAY["mode"] == "scientific"
                                         else f"{vb / 1e6:,.2f} MvB")
        if self._mp_prev and now > self._mp_prev[1]:
            dn = n - self._mp_prev[0]
            line += f" · Δ {dn:+,} in {fmt_secs(now - self._mp_prev[1])}"
        self._mp_prev = (n, now)
        self._mp_line = line
        self._fill_tx_feed()
    def _on_feed_blocks(self, blocks):
        self._feed_blocks = blocks or []
        self._fill_tx_feed()
    def _fill_tx_feed(self):
        self.tx_list.clear()
        if getattr(self, "_mp_line", None):
            it = QtWidgets.QListWidgetItem("🧾 " + self._mp_line)
            it.setForeground(QtGui.QColor("#F7931A")); self.tx_list.addItem(it)
        for b in reversed(getattr(self, "_feed_blocks", [])):  # newest block first
            when = self._tzfmt(b.get("time") or 0) if b.get("time") else "—"
            ntx = b.get("nTx")
            it = QtWidgets.QListWidgetItem(f"⛏ {b.get('height', 0):,} · "
                                           + (f"{ntx:,} tx · " if ntx else "") + when)
            it.setForeground(QtGui.QColor("#16C784"))
            it.setToolTip(b.get("hash", ""))
            self.tx_list.addItem(it)
    def _flow_pulse(self):
        # animated packets along the REAL great-circle arcs, scaled by ACTUAL per-peer B/s.
        # Same colour law as everywhere in ₿ANKON: orange = data IN (peer→node),
        # green = data OUT (node→peer). Gated by anim_on — zero cost when hidden.
        if not anim_on(self):
            return
        for it in self._fanim:
            try: self.scene.removeItem(it)
            except Exception: pass
        self._fanim = []
        if not self._flows:
            return
        self._fphase += 0.08
        # COMETS, not plain dots: the head rides the arc, a fading tail is laid along the
        # arc's own trailing samples — so the trail bends with the great circle and always
        # points against the direction of travel. Link QUALITY (ping) sets brightness.
        for k, fl in enumerate(self._flows):
            pts, pin, pout, q, _addr = fl[:5]; burst = fl[5] if len(fl) > 5 else 0.0
            if len(pts) < 2 or (pin <= 0 and pout <= 0): continue
            self._comet(pts, pin, QtGui.QColor("#F7931A"), True, k, q, burst)    # IN: peer → node
            self._comet(pts, pout, QtGui.QColor("#16C784"), False, k, q, burst)  # OUT: node → peer
    def _comet(self, pts, frac, col, inbound, k, q, burst=0.0):
        """One direction's comets along a (possibly seam-broken) node→peer polyline."""
        if frac <= 0:
            return
        n = len(pts)
        npk = 1 + int(round(2 * frac)); spd = (0.4 + 1.6 * frac) * (0.45 + 0.55 * q)   # pace = bytes × link speed
        rad = (1.6 + 2.4 * frac) * (1.0 + 0.8 * burst)
        alpha = int(min(255, (110 + 145 * q) * (1.0 + 0.3 * burst)))
        tail = 2 + int(3 * frac)
        for j in range(npk):
            t = (self._fphase * spd + j / npk + k * (0.11 if inbound else 0.17)) % 1.0
            if inbound: t = 1.0 - t                       # IN runs the arc backwards
            f = t * (n - 1); i0 = int(f); fr = f - i0
            a, b = pts[i0], pts[min(i0 + 1, n - 1)]
            if a is None or b is None: continue           # antimeridian seam break
            hx, hy = a[0] + (b[0] - a[0]) * fr, a[1] + (b[1] - a[1]) * fr
            step = 1 if inbound else -1                   # tail trails BEHIND the travel direction
            px, py = hx, hy
            for s in range(1, tail + 1):
                ii = i0 + step * s
                if not (0 <= ii < n) or pts[ii] is None: break
                fade = 1 - s / (tail + 1.0)
                pen = QtGui.QPen(QtGui.QColor(col.red(), col.green(), col.blue(),
                                              int(alpha * fade * 0.55)), max(0.8, rad * fade))
                self._fanim.append(self.scene.addLine(px, py, pts[ii][0], pts[ii][1], pen))
                px, py = pts[ii][0], pts[ii][1]
            self._fanim.append(self.scene.addEllipse(hx - rad, hy - rad, 2 * rad, 2 * rad,
                                                     QtGui.QPen(QtCore.Qt.NoPen),
                                                     QtGui.QBrush(QtGui.QColor(col.red(), col.green(), col.blue(), alpha))))
    def _my_latlon(self):
        la = (self._ni or {}).get("localaddresses") or []
        for a in la:
            g = geolocate(a.get("address", ""))
            if g:
                self._my_src = "localaddress"; self._my_acc = g.get("acc")
                return g["lat"], g["lon"]
        # not publicly reachable → locate by the address our peers report they see us as
        from collections import Counter
        seen = Counter((p.get("addrlocal") or "").rsplit(":", 1)[0].strip("[]")
                       for p in (self._peers or []) if p.get("addrlocal"))
        for ip, _n in seen.most_common(3):
            g = geolocate(ip)
            if g:
                self._my_src = "addrlocal"    # NAT'd — this is the ISP egress, mark it approx
                self._my_acc = g.get("acc")
                return g["lat"], g["lon"]
        self._my_src = ""; self._my_acc = None
        return None
    def _build_bg(self):
        """World + graticule + the whole known network as a dim density layer (one pixmap)."""
        pm = QtGui.QPixmap(self.W, self.H); pm.fill(QtCore.Qt.transparent if self._scroll else QtGui.QColor("#071019"))
        qp = QtGui.QPainter(pm); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        if self._scroll:
            self._build_bg_scroll(qp); qp.end(); self._bg = pm; self._bg_n = len(self._net); return
        if self.projmode == "flatearth":
            # ocean disc first, so the flat-earth reads as a distinct body on the scene
            qp.setPen(QtGui.QPen(QtGui.QColor("#16324a"), 1.4)); qp.setBrush(QtGui.QBrush(QtGui.QColor("#0a1723")))
            qp.drawEllipse(QtCore.QPointF(self.W / 2, self.H / 2), self._AE_R, self._AE_R)
        qp.setPen(QtGui.QPen(QtGui.QColor("#16324a"))); qp.setBrush(QtGui.QBrush(QtGui.QColor("#0c2236")))
        for poly in WORLD:
            # Flat-earth (AE): great-circle-densify edges so continents curve correctly.
            ring = densify_latlon(poly) if self.projmode == "flatearth" else poly
            if self.projmode == "flatearth" and any(la <= -89 for _lo, la in poly):
                # north-pole AE: the Antarctica ring closes ACROSS the south pole — filled,
                # it would paint the whole disc as land and hide every continent. Draw its
                # coastline (points short of the pole seam) as a rim polyline instead.
                pts = [QtCore.QPointF(*self.proj(lo, la)) for lo, la in ring if la > -85]
                if len(pts) >= 2:
                    qp.drawPolyline(QtGui.QPolygonF(pts))
                continue
            qp.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*self.proj(lo, la)) for lo, la in ring]))
        # POLITICAL overlay — international boundary polylines on top of the land fill,
        # antimeridian-safe (segment break on wrap), densified in AE mode like the coasts.
        if getattr(self, "borders_chk", None) and self.borders_chk.isChecked() and WORLD_BORDERS:
            qp.setBrush(QtCore.Qt.NoBrush)
            qp.setPen(QtGui.QPen(QtGui.QColor(90, 107, 123, 150), 1.0))     # #5a6b7b corporate grey
            for line in WORLD_BORDERS:
                seg = densify_latlon(line) if self.projmode == "flatearth" else line
                px = None; path = QtGui.QPainterPath(); started = False
                for lo, la in seg:
                    x, y = self.proj(lo, la)
                    if px is not None and abs(x - px) > self.W / 2:
                        started = False                                     # break at the seam
                    if not started: path.moveTo(x, y); started = True
                    else: path.lineTo(x, y)
                    px = x
                qp.drawPath(path)
        qp.setPen(QtGui.QPen(QtGui.QColor("#0e2a3d")))
        qp.setBrush(QtCore.Qt.NoBrush)     # graticule is LINES — a filled boundary circle would repaint the disc over the land
        if self.projmode == "flatearth":
            cx, cy = self.W / 2, self.H / 2
            for la in range(-60, 91, 30):                     # concentric parallels
                rho = self._AE_R * (90 - la) / 180.0
                qp.drawEllipse(QtCore.QPointF(cx, cy), rho, rho)
            for lo in range(-180, 180, 30):                    # radial meridians
                x, y = self.proj(lo, -90)
                qp.drawLine(int(cx), int(cy), int(x), int(y))
            qp.setPen(QtGui.QPen(QtGui.QColor("#16324a")))     # equator + boundary
            qp.drawEllipse(QtCore.QPointF(cx, cy), self._AE_R / 2, self._AE_R / 2)
            qp.drawEllipse(QtCore.QPointF(cx, cy), self._AE_R, self._AE_R)
            # labeled graticule — the AE disc reads as a chart, not just rings: parallels
            # tagged along the NE diagonal, cardinal meridians tagged inside the rim
            f = qp.font(); f.setPointSize(8); qp.setFont(f)
            qp.setPen(QtGui.QColor("#3d5a70"))
            for la in (60, 30, 0, -30, -60):
                rho = self._AE_R * (90 - la) / 180.0
                qp.drawText(int(cx + rho * 0.7071) + 3, int(cy - rho * 0.7071) - 2, f"{la}°")
            for lo, tag in ((0, "0°"), (90, "90°E"), (180, "180°"), (-90, "90°W")):
                x, y = self.proj(lo, -78)
                qp.drawText(int(x) - 12, int(y) + 4, tag)
        else:
            for lo in range(-150, 181, 30):
                x, _ = self.proj(lo, 0); qp.drawLine(int(x), 0, int(x), self.H)
            for la in range(-60, 91, 30):
                _, y = self.proj(0, la); qp.drawLine(0, int(y), self.W, int(y))
        # 🕛 UTC hour meridians + the International Date Line (toggle, off by default)
        if self.utc_chk.isChecked():
            qp.setBrush(QtCore.Qt.NoBrush)
            f = qp.font(); f.setPointSize(8); qp.setFont(f)
            for hh in range(-11, 13):
                lon = hh * 15
                qp.setPen(QtGui.QPen(QtGui.QColor(0, 191, 255, 95 if hh == 0 else 40), 1))
                if self.projmode == "flatearth":
                    x, y = self.proj(lon, -90)
                    qp.drawLine(int(self.W / 2), int(self.H / 2), int(x), int(y))
                else:
                    x, _ = self.proj(lon, 0)
                    qp.drawLine(int(x), 0, int(x), self.H)          # hour NAMES are LOD scene items (_redraw)
            qp.setPen(QtGui.QPen(QtGui.QColor(255, 94, 58, 190), 1.4, QtCore.Qt.DashLine))
            if self.projmode == "flatearth":
                path = QtGui.QPainterPath(); started = False
                for la, lo in IDL_DENSE:
                    x, y = self.proj(lo, la)
                    (path.lineTo if started else path.moveTo)(x, y); started = True
                qp.drawPath(path)
            else:
                for xoff in (0.0, -self.W):    # the zigzag hugs 180° — draw both seam copies
                    path = QtGui.QPainterPath(); started = False
                    for la, lo in IDL_DENSE:
                        x = (lo + 180) / 360 * self.W + xoff
                        (path.lineTo if started else path.moveTo)(x, (90 - la) / 180 * self.H)
                        started = True
                    qp.drawPath(path)
                qp.setPen(QtGui.QColor(255, 94, 58, 200))
                qp.drawText(int(self.W) - 30, int(self.H * 0.5), "IDL")
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(QtGui.QColor(90, 160, 190, 70)))  # dim density
        for nd in self._net:
            x, y = self.proj(nd["lon"], nd["lat"]); qp.drawEllipse(QtCore.QPointF(x, y), 1.7, 1.7)
        qp.end()
        self._bg = pm; self._bg_n = len(self._net)
    def _build_bg_scroll(self, qp):
        """The flatearth disc in INK on the parchment: sea wash, land, coasts, borders, graticule, a degree-ruled rim."""
        I = self.INK; cx, cy, R = self.W / 2, self.H / 2, self._AE_R
        g = QtGui.QRadialGradient(cx, cy, R); g.setColorAt(0, QtGui.QColor(I["sea"])); g.setColorAt(1, QtGui.QColor(I["sea_rim"]))
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(g)); qp.drawEllipse(QtCore.QPointF(cx, cy), R, R)
        qp.setPen(QtGui.QPen(QtGui.QColor(I["coast"]), 1.1)); qp.setBrush(QtGui.QColor(I["land"]))
        for poly in WORLD:
            ring = densify_latlon(poly)
            if any(la <= -89 for _lo, la in poly):
                pts = [QtCore.QPointF(*self.proj(lo, la)) for lo, la in ring if la > -85]
                if len(pts) >= 2: qp.drawPolyline(QtGui.QPolygonF(pts))
                continue
            qp.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*self.proj(lo, la)) for lo, la in ring]))
        if getattr(self, "borders_chk", None) and self.borders_chk.isChecked() and WORLD_BORDERS:
            qp.setBrush(QtCore.Qt.NoBrush); qp.setPen(QtGui.QPen(QtGui.QColor(138, 106, 58, 150), 0.8, QtCore.Qt.DashLine))
            for line in WORLD_BORDERS:
                qp.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*self.proj(lo, la)) for lo, la in densify_latlon(line)]))
        qp.setBrush(QtCore.Qt.NoBrush); qp.setPen(QtGui.QPen(QtGui.QColor(122, 90, 48, 110), 0.7))
        for la in range(-60, 91, 30):
            rho = R * (90 - la) / 180.0; qp.drawEllipse(QtCore.QPointF(cx, cy), rho, rho)
        for lo in range(-180, 180, 30):
            x, y = self.proj(lo, -90); qp.drawLine(QtCore.QPointF(cx, cy), QtCore.QPointF(x, y))
        qp.setPen(QtGui.QPen(QtGui.QColor(122, 90, 48, 170), 1.0, QtCore.Qt.DashLine)); qp.drawEllipse(QtCore.QPointF(cx, cy), R / 2, R / 2)
        qp.setPen(QtGui.QPen(QtGui.QColor(I["rim"]), 2.2)); qp.drawEllipse(QtCore.QPointF(cx, cy), R, R)        # degree-ruled rim
        qp.setPen(QtGui.QPen(QtGui.QColor(I["rim"]), 0.8)); qp.drawEllipse(QtCore.QPointF(cx, cy), R + 7, R + 7)
        for d in range(0, 360, 5):
            a = math.radians(d); L = 7 if d % 30 == 0 else 4 if d % 10 == 0 else 2.5
            qp.drawLine(QtCore.QPointF(cx + R * math.sin(a), cy - R * math.cos(a)), QtCore.QPointF(cx + (R + L) * math.sin(a), cy - (R + L) * math.cos(a)))
        f = QtGui.QFont("serif"); f.setItalic(True); f.setPointSize(8); qp.setFont(f); qp.setPen(QtGui.QColor(I["label"]))
        for la in (60, 30, 0, -30, -60):
            rho = R * (90 - la) / 180.0; qp.drawText(QtCore.QPointF(cx + rho * 0.7071 + 3, cy - rho * 0.7071 - 2), f"{la}°")
        for lo, tag in ((0, "0°"), (90, "90°E"), (180, "180°"), (-90, "90°W")):
            x, y = self.proj(lo, -78); qp.drawText(QtCore.QPointF(x - 12, y + 4), tag)
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(94, 63, 23, 70))
        for nd in self._net:
            x, y = self.proj(nd["lon"], nd["lat"]); qp.drawEllipse(QtCore.QPointF(x, y), 1.5, 1.5)
    def _redraw(self):
        from collections import Counter
        self.scene.clear(); self._fanim = []; self._flows = []; self._tiles = []
        if self._bg is None or self._bg_n != len(self._net):
            self._build_bg()
        self.scene.addPixmap(self._bg)
        self._night_items = []; self._draw_night()
        self._lod = {"utc": [], "cities": []}
        if self.utc_chk.isChecked() and self.projmode != "flatearth":   # 🕛 hour names — LOD items that
            for hh in range(-11, 13):                                    # never scale with the zoom
                x, _ = self.proj(hh * 15, 0)
                t = self.scene.addSimpleText(f"UTC{hh:+d}" if hh else "UTC")
                t.setBrush(QtGui.QColor(0, 191, 255, 170 if hh == 0 else 110)); t.setPos(x + 2, 2)
                t.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True); t.setData(0, hh)
                self._lod["utc"].append(t)
        my = self._my_latlon()
        show_conn = self.connected.isChecked() if hasattr(self, "connected") else True
        # great-circle arcs from our node to each connected peer (inferred edges)
        if my and show_conn:
            mx, my_y = self.proj(my[1], my[0])
            def arc_pen_for(inb):                                 # arc = the CONNECTION, coloured by who dialled
                c = dir_color(inb, 175 if self._scroll else 140)
                if self._scroll: c = c.darker(150)                 # deeper ink on the parchment
                return QtGui.QPen(c, 1.1)
            self._flows = []
            for p in self._peers:
                ip, _host = self._peer_ip(p)
                g = geolocate(ip) if ip else None
                if not g: continue
                path = QtGui.QPainterPath(); started = False; px = None
                pts = []                                            # node→peer arc for packet flow
                for la, lo in great_circle_points(my[0], my[1], g["lat"], g["lon"], 40):
                    x, y = self.proj(lo, la)
                    if px is not None and abs(x - px) > self.W / 2:   # antimeridian wrap
                        started = False
                        pts.append(None)                              # break the flow at the seam too
                    if not started: path.moveTo(x, y); started = True
                    else: path.lineTo(x, y)
                    px = x; pts.append((x, y))
                self.scene.addPath(path, arc_pen_for(p.get("inbound")))
                ri, ro = self._rates.get(p.get("addr"), (0.0, 0.0))
                self._flows.append([pts, _flow_frac(ri), _flow_frac(ro), link_quality(p), p.get("addr"), 0.0])
            _macc = getattr(self, "_my_acc", None)
            if _macc and self.acc_chk.isChecked():
                self._draw_acc(mx, my_y, my[0], _macc, QtGui.QColor("#F7931A"))
            mk = self.scene.addEllipse(mx - 6, my_y - 6, 12, 12, QtGui.QPen(QtGui.QColor("#F7931A"), 2), QtGui.QBrush(QtGui.QColor("#1a1200")))
            _nc = nearest_city(my[0], my[1])
            # honesty: an addrlocal-derived position is the ISP egress, not this machine
            _src = " · (approx — ISP egress, from addrlocal)" if getattr(self, "_my_src", "") == "addrlocal" else ""
            _accs = f" · ±{_macc:,} km ({self._acc_tier(_macc)})" if _macc else ""
            mk.setToolTip(f"bankon: this node · nearest city: {_nc[0]}, {_nc[1]} (~{_nc[2]:.0f} km){_accs}{_src}")
            self.globe.my_tip = mk.toolTip()             # same truth on the globe's hover
        # connected peers on top, coloured by traffic/direction, ASN in tooltip.
        # EVERY connected peer is accounted for: located ones at their true position, the rest
        # (Tor / I2P / unmapped IPs) in an honest strip — never silently dropped.
        cc, asncc, located, gpeers = Counter(), Counter(), 0, []
        unlocated, accs = [], []
        _citymarks = {}          # (name, iso) -> city entry — deduped nearest-major-city labels
        for p in (self._peers if show_conn else []):
            ip, _host = self._peer_ip(p)
            g = geolocate(ip) if ip else None
            if not g:
                unlocated.append(p)
                continue
            located += 1; cc[g["iso"]] += 1
            an = asn_lookup(ip) or {}
            _dnsnote = "  ·  (DNS-named — location via re-resolve, approximate)" if _host != ip else ""
            if an.get("org"): asncc[an["org"][:22]] += 1
            x, y = self.proj(g["lon"], g["lat"])
            traf = p.get("bytessent", 0) + p.get("bytesrecv", 0); inbound = p.get("inbound")
            col = dir_color(inbound)                         # dot = WHO DIALLED (blue out · violet in); size = traffic
            r = 4 + min(4, traf / (1 << 21))               # smaller dots — the map, not the marker, is the point
            acc = g.get("acc") or 0
            if acc: accs.append(acc)
            if acc and self.acc_chk.isChecked():
                self._draw_acc(x, y, g["lat"], acc, col)     # the ADDRESS is inside this circle
            self.scene.addEllipse(x - r - 3, y - r - 3, 2 * (r + 3), 2 * (r + 3), QtGui.QPen(QtCore.Qt.NoPen), QtGui.QBrush(QtGui.QColor(col.red(), col.green(), col.blue(), 60)))
            if self._net:                                    # allnodes on: CONNECTED to ₿ANKON stands out from the cloud
                self.scene.addEllipse(x - r - 6, y - r - 6, 2 * (r + 6), 2 * (r + 6),
                                      QtGui.QPen(QtGui.QColor("#4e3414" if self._scroll else "#eef3f8"), 1.2), QtGui.QBrush(QtCore.Qt.NoBrush))
            d = self.scene.addEllipse(x - r, y - r, 2 * r, 2 * r, QtGui.QPen(QtGui.QColor("#3b2a14" if self._scroll else "#eef3f8"), 1), QtGui.QBrush(col))
            # city truth ladder: the mmdb's own per-IP city name first, then the nearest city
            # from the complete GeoNames list (population shown when the full dataset is live)
            _ce = nearest_city_entry(g["lat"], g["lon"])
            _pop = f", pop {_ce[5]:,}" if len(_ce) > 5 and _ce[5] else ""
            _city = f"{g['city']} (GeoIP)" if g.get("city") else f"near {_ce[0]} (~{_ce[4]:.0f} km{_pop})"
            _accs = f"±{acc:,} km ({self._acc_tier(acc)})" if acc else "accuracy unknown"
            if p.get("pingtime"):
                _pt = Decimal(str(p["pingtime"])) * 1000
                _ping = f"{_pt:.3f} ms" if DISPLAY["mode"] == "scientific" else f"{_pt:.0f} ms"
            else:
                _ping = "ping ?"
            _up = fmt_secs(time.time() - p["conntime"]) if p.get("conntime") else "?"
            # 🏆 marks — Net Map knowledge on THIS display: ★ promoted ring + fastest medal
            _addr = p.get("addr")
            _fav = self.marks_chk.isChecked() and (_addr in self._favs or p.get("addnode"))
            _fr = self._fast.get(_addr) if self.marks_chk.isChecked() else None
            _medal = "🥇🥈🥉"[_fr[0]] if _fr and _fr[0] < 3 else ""
            if _fav:
                self.scene.addEllipse(x - r - 4, y - r - 4, 2 * (r + 4), 2 * (r + 4),
                                      QtGui.QPen(QtGui.QColor("#FFD37A"), 2), QtGui.QBrush(QtCore.Qt.NoBrush))
            if _medal:
                _mt = self.scene.addSimpleText(_medal); _mt.setPos(x - r - 16, y - 8)
            d.setToolTip(f"{p.get('addr')}  ·  {flag(g['iso'])} {g['country']}  ·  {_city}  ·  {_accs}  ·  "
                         f"AS{an.get('asn','?')} {an.get('org','')}  ·  {fmt_bytes(traf)}  ·  "
                         f"{_ping}  ·  up {_up}  ·  {'in' if inbound else 'out'}{_dnsnote}")
            # globe payload: position/size/colour + accuracy + LIVE flow fractions + link
            # quality + the political-mode label + the FULL hover card (ip · location ·
            # accuracy · speed: ping + live ▼/▲ B/s · traffic · direction)
            _ri, _ro = self._rates.get(p.get("addr"), (0.0, 0.0))
            gpeers.append({"addr": p.get("addr"), "id": p.get("id"), "inbound": bool(inbound), "lat": g["lat"], "lon": g["lon"], "col": col, "r": max(2.2, r * 0.45), "acc": acc,
                           "pin": _flow_frac(_ri), "pout": _flow_frac(_ro),
                           "q": link_quality(p),
                           "label": ((p.get("addr") or "")[:28],
                                     f"{g.get('city') or _ce[0]}, {g['country']} · {_ping}"),
                           "rate_s": (f"▼ {fmt_rate(_ri)} ▲ {fmt_rate(_ro)}"
                                      if (_ri >= 256 or _ro >= 256) else ""),
                           "fav": bool(_fav), "medal": _medal,
                           "tip": (f"{('★ ' if _fav else '')}{_medal}{p.get('addr')}\n"
                                   f"{flag(g['iso'])} {g['country']} · {g.get('city') or _ce[0]}  ·  {_accs}\n"
                                   f"AS{an.get('asn','?')} {an.get('org','')}"
                                   + (f" · {(p.get('subver') or '').strip('/')}" if p.get("subver") else "") + "\n"
                                   f"speed: {_ping} · live ▼ {fmt_rate(_ri)} ▲ {fmt_rate(_ro)}\n"
                                   + (f"🏆 fastest #{_fr[0] + 1} · score {_fr[2]}"
                                      + (f" · measured {_fr[1]:.0f} ms" if _fr[1] is not None else "") + "\n" if _fr else "")
                                   + f"{fmt_bytes(traf)} total · up {_up} · "
                                   f"{'inbound' if inbound else 'outbound'}{_dnsnote.strip()}")})
            if self.cities_chk.isChecked() and _ce:
                _citymarks[(_ce[0], _ce[1])] = _ce
        # 🏙 optional overlay: nearest MAJOR CITY per located peer — drawn at the city's own
        # coordinates (not the peer's), deduped, capped for legibility
        for _ce in list(_citymarks.values())[:40]:
            cx, cy = self.proj(_ce[3], _ce[2])
            self.scene.addEllipse(cx - 1.6, cy - 1.6, 3.2, 3.2,
                                  QtGui.QPen(QtCore.Qt.NoPen), QtGui.QBrush(QtGui.QColor("#9F6BFF")))
            ct = self.scene.addSimpleText(_ce[0])
            ct.setBrush(QtGui.QColor(196, 162, 255, 200)); ct.setScale(0.66)   # sparse polygon purple
            ct.setPos(cx + 3, cy - 5); ct.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True)
            self._lod["cities"].append(ct)
        self._apply_lod()
        self.globe.set_cities([(c[0], c[2], c[3]) for c in list(_citymarks.values())[:80]])
        # 🚫 banned addresses (listbanned — the Net Map's list) at their geolocation
        if self.marks_chk.isChecked():
            for _bip, _until in self._banned:
                gb = geolocate(_bip)
                if not gb: continue
                bx, by = self.proj(gb["lon"], gb["lat"])
                bt = self.scene.addSimpleText("✖")
                bt.setBrush(QtGui.QColor("#f85149")); bt.setPos(bx - 4, by - 7)
                bt.setToolTip(f"🚫 banned {_bip} · {flag(gb['iso'])} {gb['country']} · until "
                              + self._tzfmt(_until, "%m-%d %H:%M") + f" {self.tz_box.currentText()}")
        band = 0
        self.globe.unlocated = list(unlocated)                          # the globe lists them in its own band
        if unlocated and self.projmode == "flatearth":
            # flatearth crops to the disc's square — the strip gets its OWN band under the disc, every peer shown
            m = self._AE_R + 18; x0 = self.W / 2 - m + 14; y0 = self.H / 2 + m + 8; wmax = 2 * m - 28
            byn = Counter(peer_net(p) for p in unlocated)
            lab = self.scene.addSimpleText(f"⚫ connected without a map position ({len(unlocated)}): "
                                           + " · ".join(f"{k} {v}" for k, v in byn.most_common()))
            lab.setBrush(QtGui.QColor(self.INK["label"] if self._scroll else "#8aa0b4")); lab.setPos(x0, y0)
            ux, uy = x0, y0 + 18
            for p in unlocated:
                if ux + 10 > x0 + wmax: ux = x0; uy += 13
                c = QtGui.QColor(NETC.get(peer_net(p), "#5a6b7b"))
                d = self.scene.addEllipse(ux, uy, 9, 9, QtGui.QPen(c, 1.8), QtGui.QBrush(dir_color(p.get("inbound"))))
                d.setToolTip(unlocated_tip(p))
                ux += 13
            band = uy + 13 - (self.H / 2 + m)
        elif unlocated:
            uy = self.H - 16
            _ndns = sum(1 for p in unlocated if not is_ip_literal((p.get("addr") or "").rsplit(":", 1)[0].strip("[]")))
            _kinds = ("DNS-named (resolving…) / " if _ndns else "") + "tor / unmapped"
            lab = self.scene.addSimpleText(f"⚫ no geo data ({len(unlocated)}): {_kinds} —")
            lab.setBrush(QtGui.QColor("#8aa0b4")); lab.setPos(8, uy - 4)
            ux = 8 + lab.boundingRect().width() + 10
            per = max(1, int((self.W - ux - 8) // 13)); rows = (len(unlocated) + per - 1) // per
            if rows > 1: lab.setPos(8, uy - 4 - (rows - 1) * 13)                 # every peer shown — rows grow upward
            for i, p in enumerate(unlocated):
                dx = ux + (i % per) * 13; dy = uy - (rows - 1 - i // per) * 13
                d = self.scene.addEllipse(dx, dy, 9, 9, QtGui.QPen(QtGui.QColor(NETC.get(peer_net(p), "#5a6b7b")), 1.8),
                                          QtGui.QBrush(dir_color(p.get("inbound"))))
                d.setToolTip(unlocated_tip(p))
        # Log-based connection ACTIVITY — geolocate recent connect/fail events when the peer RPC is
        # choked, so the geo map / globe isn't empty during IBD. connected=green · failed=red · inbound=blue.
        act_plotted = 0
        if located == 0 and self._act:
            AC = {"connected": QtGui.QColor("#16C784"), "failed": QtGui.QColor("#f85149"), "inbound": QtGui.QColor("#00BFFF")}
            for e in self._act:
                ip = (e.get("addr") or "").rsplit(":", 1)[0].strip("[]")
                if not ip: continue
                g = geolocate(ip)
                if not g: continue
                col = AC.get(e.get("kind"), QtGui.QColor("#8aa0b4"))
                x, y = self.proj(g["lon"], g["lat"])
                self.scene.addEllipse(x - 6, y - 6, 12, 12, QtGui.QPen(QtCore.Qt.NoPen), QtGui.QBrush(QtGui.QColor(col.red(), col.green(), col.blue(), 60)))
                dd = self.scene.addEllipse(x - 4, y - 4, 8, 8, QtGui.QPen(QtGui.QColor("#eef3f8"), 1), QtGui.QBrush(col))
                dd.setToolTip(f"{e.get('kind')} {e.get('addr')} · {flag(g['iso'])} {g['country']}"
                              + (f" · ±{g['acc']:,} km" if g.get("acc") else ""))
                gpeers.append({"lat": g["lat"], "lon": g["lon"], "col": col, "r": 5.0,
                               "acc": g.get("acc") or 0,
                               "label": ((e.get("addr") or "")[:28],
                                         f"{g.get('city') or '?'}, {g['country']}"),
                               "tip": (f"{e.get('kind')} {e.get('addr')}\n"
                                       f"{flag(g['iso'])} {g['country']} · {g.get('city') or '?'}\n"
                                       "log-based connection event (peer RPC busy)")})
                act_plotted += 1
        # AE disc: fit the view to the DISC (square scene rect), not the 2:1 pixmap —
        # otherwise the flat-earth occupies only the centre of a wide letterboxed scene
        if self.projmode == "flatearth":
            cx, cy, m = self.W / 2, self.H / 2, self._AE_R + 18
            band = max(band, 6)
            if self._scroll:                                            # the sheet wraps the disc AND the band, rolls outside
                rect = QtCore.QRectF(cx - m - 28, cy - m - 44, 2 * m + 56, 2 * m + 44 + band + 34)
                sh = self.scene.addPixmap(self._scroll_sheet(rect, cy + m + band))
                sh.setPos(rect.topLeft()); sh.setZValue(-1)
                self.scene.setSceneRect(rect)
            else:
                self.scene.setSceneRect(cx - m, cy - m - 4, 2 * m, 2 * m + band + 8)
        else:
            self.scene.setSceneRect(0, 0, self.W, self.H)
        if self.projmode != "flatearth":
            self._build_wrap_tiles()                                     # 8 copies around the map → endless drag
        self._fit_keep()
        net_age = network_asof()
        net_when = (self._tzfmt(net_age) + f" {self.tz_box.currentText()}") if net_age else "—"
        # honest accuracy statement for the whole picture: median GeoLite2 radius of what's drawn
        _amed = f" · GeoIP median ±{sorted(accs)[len(accs) // 2]:,} km" if accs else ""
        if located == 0 and act_plotted:
            self.info.setText(f"Geo map — peer RPC busy (IBD); plotting {act_plotted} geolocated connection events from the log · "
                              "geo approximate (EPSG:4326)" + ("" if HAVE_GEOIP else "  (GeoIP DB missing)"))
        else:
            _unl = len(unlocated)
            _kn = len(self._net or [])
            self.info.setText(
                (self._census_txt(net_when, _kn) + " · " if self._net else "") +
                (f"↗ out {sum(1 for p in self._peers if not p.get('inbound'))} · ↙ in {sum(1 for p in self._peers if p.get('inbound'))} · ") +
                (f"✓ shown {located + _unl} of {len(self._peers)} connections" if located + _unl == len(self._peers)
                 else f"⚠ shown {located + _unl} of {len(self._peers)} connections") +
                (f" (Core reports {self._ni['connections']})" if (self._ni or {}).get("connections") not in (None, len(self._peers)) else "") +
                f" — {located} on the map + {_unl} without a position (tor/i2p/unmapped) · {len(cc)} countries{_amed} · dots & arcs: blue = ₿ANKON dialled out · violet = peer dialled in (size = traffic) · comets: orange = data IN · green = data OUT · "
                "arcs inferred · geo approximate (EPSG:4326)" + ("" if HAVE_GEOIP else "  (GeoIP DB missing)"))
        top_c = "  ".join(f"{flag(iso)} {iso} {n}" for iso, n in cc.most_common(12))
        top_a = "  ·  ".join(f"{o} {n}" for o, n in asncc.most_common(4))
        # peers by SPEED (measured ping) and by UPTIME (connection age) — ALL connected peers,
        # Tor/unmapped included, so these tallies are complete even when geolocation isn't
        _pings = sorted(p["pingtime"] * 1000 for p in self._peers if p.get("pingtime"))
        _now = time.time()
        _ups = sorted(_now - p["conntime"] for p in self._peers if p.get("conntime"))
        spd = ""
        if _pings:
            b = [sum(1 for v in _pings if lo <= v < hi) for lo, hi in ((0, 100), (100, 300), (300, 1e9))]
            spd = (f"     by speed (ping): ⚡<100ms {b[0]} · 100–300ms {b[1]} · 🐢≥300ms {b[2]}"
                   f" · median {_pings[len(_pings) // 2]:.0f} ms")
        upt = ""
        if _ups:
            u = [sum(1 for v in _ups if lo <= v < hi) for lo, hi in ((0, 3600), (3600, 86400), (86400, 1e12))]
            upt = (f"     by uptime: <1h {u[0]} · 1–24h {u[1]} · >24h {u[2]}"
                   f" · median {fmt_secs(_ups[len(_ups) // 2])}")
        self.legend.setText(f"peers by country (located only): {top_c or '—'}"
                            + (f"     top ASNs: {top_a}" if top_a else "") + spd + upt)
        # feed the spinning globe (same data, projected onto the sphere) — and every watcher
        self.globe.set_data([(n["lat"], n["lon"]) for n in self._net], gpeers, my)
        for _w, _gw in self._watchers:
            _gw.my_tip = self.globe.my_tip
            _gw.set_data(list(self.globe._nodes), gpeers, my)
        self._update_nodeinfo()                 # 🏠 overlay rides the same truth
    def _content_rect(self):
        return QtCore.QRectF(0, 0, self.W, self.H) if self.projmode != "flatearth" else self._disc_rect
    def _fit_keep(self):
        """Fit the map to the view, then RE-APPLY the user's zoom and centre — a data refresh never throws them away."""
        if self.projmode == "flatearth": self._disc_rect = self.scene.sceneRect()
        self.view.resetTransform()
        self.view.fitInView(self._content_rect(), QtCore.Qt.KeepAspectRatio)
        if self._vscale != 1.0: self.view.scale(self._vscale, self._vscale)
        self.view.centerOn(self._pan if self._pan is not None else self._content_rect().center())
        self._apply_lod()
    def _build_wrap_tiles(self):
        """WRAP: the map (with every peer, arc and label as drawn now) is rendered once and placed in the 8 tiles around
        it. East–west is geographically true (longitude repeats). North–south is a straight REPEAT — over a real pole
        you come down the opposite meridian — so the seams are marked and labelled."""
        W, H = int(self.W), int(self.H)
        pm = QtGui.QPixmap(W, H); pm.fill(QtGui.QColor("#071019"))
        qp = QtGui.QPainter(pm); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        self.scene.render(qp, QtCore.QRectF(0, 0, W, H), QtCore.QRectF(0, 0, W, H)); qp.end()
        self._tiles = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0: continue
                it = self.scene.addPixmap(pm); it.setPos(dx * W, dy * H); it.setZValue(-2); self._tiles.append(it)
        pen = QtGui.QPen(QtGui.QColor(0, 191, 255, 90), 1.2, QtCore.Qt.DashLine); pen.setCosmetic(True)
        for y, tag in ((0, "▲ N pole seam — repeat, not geography"), (H, "▼ S pole seam — repeat, not geography")):
            ln = self.scene.addLine(-W, y, 2 * W, y, pen); ln.setZValue(5); self._tiles.append(ln)
            for x in (-W, 0, W):
                t = self.scene.addSimpleText(tag); t.setBrush(QtGui.QColor(0, 191, 255, 150)); t.setPos(x + 8, y + 2); t.setZValue(5)
                t.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True); self._tiles.append(t)
        self.scene.setSceneRect(-W, -H, 3 * W, 3 * H)
    def _wrap_center(self, c):
        if self.projmode == "flatearth":                                  # a disc has no wrap: keep it in view
            r = self._content_rect(); return QtCore.QPointF(min(max(c.x(), r.left()), r.right()), min(max(c.y(), r.top()), r.bottom()))
        return QtCore.QPointF(c.x() % self.W, c.y() % self.H)
    def resizeEvent(self, e):
        if self.scene.sceneRect().width():
            self._fit_keep()
        self._place_overlays()
        super().resizeEvent(e)
