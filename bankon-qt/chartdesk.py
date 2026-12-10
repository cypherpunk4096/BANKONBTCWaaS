"""chartdesk — the interactive chart DESK: one module, TradingView-grade readings, in-house QPainter.

    desk = ChartDesk()                                  # a widget: strip of series + studies above a canvas
    desk.add_page("runway", "💾 runway", some_widget)   # an external page lives in the same desk
    desk.add_series("price", "🪙 ₿ price", chooser=PRICE_CHOOSER)
    desk.request.connect(lambda key, params: ...)       # the host fetches → desk.set_series(key, Series(...))

Studies (each a toggle with THREE sane settings): EMA **ribbon** · **Bollinger** bands · **volume** ·
**MACD** · **RSI** — computed by ta.py on whatever series is showing (price, fees, network use …).
Interaction: hover = crosshair + a readout of every value at that instant · wheel = zoom in time
around the cursor · drag = pan · double-click = the whole span. Software-rendering friendly: it
repaints only on data or input, never on a timer.

Modular: PySide6 + ta.py only. The host may hand in `menu_fn(parent, title, choices, current,
on_pick)` for its own popover style; the fallback is a plain QMenu. Public data in, drawings out.
"""
import time
import math
from PySide6 import QtWidgets, QtCore, QtGui

import ta

ORANGE, BLUE, GREEN, RED, MUTED, INK, SURFACE, GRID = "#F7931A", "#00BFFF", "#16C784", "#f85149", "#8aa0b4", "#d6e3ef", "#070d14", "#0e2738"
RIBBON = ("#FFD37A", "#F7931A", "#e0661a", "#b8441f", "#8a2d2d")

STUDIES = {   # name → (label, [(value, choice label, tip)], default value)
    "ribbon": ("〰 ribbon", [((5, 8, 13, 21, 34), "fast — 5·8·13·21·34", "short EMAs, reacts fast"),
                           ((8, 13, 21, 34, 55), "standard — 8·13·21·34·55 (default)", "the classic Fibonacci ribbon"),
                           ((20, 50, 100, 150, 200), "slow — 20·50·100·150·200", "trend structure")], (8, 13, 21, 34, 55)),
    "bollinger": ("◫ bollinger", [((20, 1.5), "tight — 20 · 1.5σ", "more touches"),
                                  ((20, 2.0), "standard — 20 · 2σ (default)", "John Bollinger's defaults"),
                                  ((20, 2.5), "wide — 20 · 2.5σ", "only the extremes")], (20, 2.0)),
    "volume": ("▮ volume", [("bars", "bars (default)", "24 h rolling volume as bars under the price"),
                            ("bars+sma", "bars + 20-SMA", "with its 20-period average"),
                            ("line", "line", "a thin line instead of bars")], "bars"),
    "macd": ("⫽ MACD", [((8, 17, 9), "fast — 8 · 17 · 9", "short-term"),
                        ((12, 26, 9), "standard — 12 · 26 · 9 (default)", "Gerald Appel's defaults"),
                        ((19, 39, 9), "slow — 19 · 39 · 9", "long-term")], (12, 26, 9)),
    "rsi": ("⟋ RSI", [(7, "7 — fast", "more signals"), (14, "14 (default)", "Wilder's default"), (21, "21 — smooth", "fewer signals")], 14),
}
PRICE_CHOOSER = {"kinds": [("prices", "price"), ("ohlc", "candles (OHLC)"), ("total_volumes", "volume"), ("market_caps", "market cap")],
                 "days": [(1, "24 h"), (7, "7 d"), (14, "14 d"), (30, "30 d"), (90, "90 d"), (180, "180 d"), (365, "1 y"), ("max", "max")],
                 "vs": ["usd", "eur", "gbp", "jpy", "cad", "aud", "chf", "cny", "inr", "brl", "btc", "sats", "eth", "xau", "xag"]}


class Series:
    """points: [(t, v)] (kind 'line') or [(t, o, h, l, c)] (kind 'candles'); volume: [(t, v)] or None."""
    def __init__(self, key, label, points, kind="line", volume=None, unit="", fmt=None, lines=None, axis=None):
        self.key, self.label, self.points, self.kind, self.volume, self.unit = key, label, list(points or []), kind, list(volume or []), unit
        self.fmt = fmt or (lambda v: f"{v:,.2f}")
        self.lines = lines or {}                     # extra named lines on the main pane: name → [(t, v)]
        self.axis = axis                             # (base, mult) when the display unit scales (1024 for KiB…, 1000 for kB…)
    def closes(self):
        return [p[-1] for p in self.points]
    def times(self):
        return [p[0] for p in self.points]


# ── from tradingview/lightweight-charts (Apache-2.0), re-implemented: the techniques that make its charts read well ──
# price-tick-span-calculator.ts · price-tick-mark-builder.ts — the step is a power of ten divided by 2 · 2.5 · 2 in three
# rotations; the finest step that keeps ≥ ceil(fontHeight × 2.5) px between labels wins.
TICK_DENSITY = 2.5
def tick_span(high, low, max_tick_span):
    if high <= low: return 1.0
    best = None
    for dividers in ((2, 2.5, 2), (2, 2, 2.5), (2.5, 2, 2)):
        span = 10 ** math.ceil(math.log10(high - low)); i = 0
        while span / dividers[i % 3] >= max_tick_span - 1e-14: span /= dividers[i % 3]; i += 1
        best = span if best is None else min(best, span)
    return best
def price_ticks(lo, hi, height_px, font_px=11):
    mark_h = math.ceil(font_px * TICK_DENSITY)
    span = tick_span(hi, lo, (hi - lo) * mark_h / max(1.0, height_px))
    v = math.ceil(lo / span) * span; out = []
    while v <= hi + 1e-9: out.append(round(v, 12)); v += span
    return out, span
# time-scale-point-weight-generator.ts — every tick has a WEIGHT (year > month > day > 12h > 6h > 3h > 1h > 30m …);
# labels are placed heaviest first, so a month boundary always beats an hour mark for the space.
_WEIGHTS = ((None, 9, "%Y"), (None, 8, "%b"), (None, 7, "%d %b"), (43200, 6, "%H:%M"), (21600, 5, "%H:%M"),
            (10800, 4, "%H:%M"), (3600, 3, "%H:%M"), (1800, 2, "%H:%M"), (300, 1, "%H:%M"))
def time_weight(t, prev):
    a, b = time.gmtime(t), time.gmtime(prev)
    if a.tm_year != b.tm_year: return 9, "%Y"
    if a.tm_mon != b.tm_mon: return 8, "%b"
    if a.tm_mday != b.tm_mday: return 7, "%d %b"
    for div, w, fmt in _WEIGHTS[3:]:
        if t // div != prev // div: return w, fmt
    return 0, "%H:%M"
# optimal-bar-width.ts — the candle body width for a given bar spacing (special case 2.5–4 px → 3 px; wider spacing
# shrinks by up to 20 % along an arctan curve), and the wick parity rule so wicks centre exactly on the body.
def optimal_candle_width(bar_spacing):
    if 2.5 <= bar_spacing <= 4: return 3
    coeff = 1 - 0.2 * math.atan(max(4, bar_spacing) - 4) / (math.pi * 0.5)
    w = min(math.floor(bar_spacing * coeff), math.floor(bar_spacing))
    w = max(1, w)
    if w >= 2 and (w % 2) != 1: w -= 1                                # wick is 1 px: body width odd → wick centred
    return w
CRISP = lambda v: math.floor(v) + 0.5                                    # a 1 px line on a pixel centre: no blur


def _nice(lo, hi, n=5):
    if hi <= lo: hi = lo + 1.0
    raw = (hi - lo) / n; mag = 10 ** int(f"{raw:e}".split("e")[1]); step = raw / mag
    step = (1 if step < 1.5 else 2 if step < 3.5 else 5 if step < 7.5 else 10) * mag
    start = int(lo / step) * step
    return [start + i * step for i in range(int((hi - start) / step) + 2)]


class DeskCanvas(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(120); self.setMouseTracking(True)
        self.series = None; self.notice = "no data yet"
        self.on = {k: False for k in STUDIES}; self.params = {k: v[2] for k, v in STUDIES.items()}
        self.on["volume"] = True; self.studies_allowed = True
        self._x0 = self._x1 = None; self._hover = None; self._drag = None
        # PEEK ZOOM: press-and-hold or two fingers zoom in around the point; a fraction of a second after release the
        # view springs back (animated) to the default — a look, not a commitment. The mouse wheel still zooms for keeps.
        self._peek = False; self._peek_x = None; self._peek_from = None
        self._hold_t = QtCore.QTimer(self); self._hold_t.setSingleShot(True); self._hold_t.setInterval(380); self._hold_t.timeout.connect(self._hold_start)
        self._grow_t = QtCore.QTimer(self); self._grow_t.setInterval(30); self._grow_t.timeout.connect(lambda: self._zoom_at(0.955, self._peek_x))
        self._back_t = QtCore.QTimer(self); self._back_t.setSingleShot(True); self._back_t.setInterval(260); self._back_t.timeout.connect(self._spring_back)
        self._anim = QtCore.QVariantAnimation(self); self._anim.setDuration(240); self._anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._anim_step); self._anim.finished.connect(self._anim_done)
        self.grabGesture(QtCore.Qt.PinchGesture)
        self._cache_key = None; self._st = {}
    # ── data / view ──
    def set_series(self, s, notice=""):
        self.series = s; self.notice = notice; self._x0 = self._x1 = None; self._cache_key = None; self.update()
    def set_study(self, name, on=None, param=None):
        if on is not None: self.on[name] = on
        if param is not None: self.params[name] = param
        self._cache_key = None; self.update()
    def _enough(self, name):
        """A study pane only exists when its maths has enough points: MACD slow+signal, RSI n+1, ribbon/BB their period."""
        n = len(self.series.points) if self.series else 0
        p = self.params[name]
        need = {"macd": (p[1] + p[2]) if isinstance(p, tuple) else 35, "rsi": (p + 1) if isinstance(p, int) else 15,
                "ribbon": (max(p) if isinstance(p, tuple) else 55), "bollinger": (p[0] if isinstance(p, tuple) else 20)}.get(name, 1)
        return n >= need
    def _active(self, name):
        if name == "volume": return self.on["volume"]
        return self.on[name] and self.studies_allowed and self._enough(name)
    def _studies(self):
        s = self.series
        key = (id(s), len(s.points), self.studies_allowed, tuple(sorted(self.on.items())), tuple(sorted((k, str(v)) for k, v in self.params.items())))
        if self._cache_key == key: return self._st
        xs = s.closes(); st = {}
        if self._active("ribbon"): st["ribbon"] = ta.ribbon(xs, self.params["ribbon"])
        if self._active("bollinger"): st["boll"] = ta.bollinger(xs, *self.params["bollinger"])
        if self._active("macd"): st["macd"] = ta.macd(xs, *self.params["macd"])
        if self._active("rsi"): st["rsi"] = ta.rsi(xs, self.params["rsi"])
        if self.on["volume"] and s.volume and self.params["volume"] == "bars+sma": st["vsma"] = ta.sma([v for _, v in s.volume], 20)
        self._cache_key, self._st = key, st
        return st
    def _span(self):
        ts = self.series.times()
        step = (ts[-1] - ts[0]) / max(1, len(ts) - 1) if len(ts) > 1 else 60
        if self._x0 is None: return ts[0], (ts[-1] + 5 * step) if ts[-1] > ts[0] else ts[0] + 1   # right offset: 5 bars
        return self._x0, self._x1
    # ── interaction: wheel = zoom in time around the cursor · drag = pan · dbl-click = reset ──
    def _zoom_at(self, f, px):
        """Zoom the time span by factor f (< 1 = in) keeping the time under pixel px where it is."""
        if not self.series or len(self.series.points) < 3 or px is None: return
        x0, x1 = self._span(); L, R = self._plot_lr()
        fx = min(1.0, max(0.0, (px - L) / max(1, R - L)))
        span = (x1 - x0) * f; ts = self.series.times(); full = ts[-1] - ts[0]
        span = max(min(full, span), (full / max(2, len(ts))) * 8)
        cx = x0 + (x1 - x0) * fx
        nx0 = max(ts[0], cx - span * fx); nx1 = min(ts[-1], nx0 + span); nx0 = max(ts[0], nx1 - span)
        self._x0, self._x1 = nx0, nx1; self.update()
    def _peek_begin(self, px):
        self._back_t.stop(); self._anim.stop()
        if not self._peek: self._peek = True; self._peek_from = (self._x0, self._x1)
        self._peek_x = px
    def _peek_end(self):
        self._grow_t.stop()
        if self._peek: self._back_t.start()                          # a fraction of a second, then spring back
    def _spring_back(self):
        if not self.series: return
        a = self._span()
        self._x0 = self._x1 = None; b = self._span()                   # the default view: whole span + right offset
        self._x0, self._x1 = a
        self._anim.stop(); self._anim.setStartValue(QtCore.QPointF(*a)); self._anim.setEndValue(QtCore.QPointF(*b)); self._anim.start()
    def _anim_step(self, v):
        self._x0, self._x1 = v.x(), v.y(); self.update()
    def _anim_done(self):
        self._x0 = self._x1 = None; self._peek = False; self.update()
    def _hold_start(self):
        if self._drag is not None and not self._drag_moved:
            self._peek_begin(self._drag[0]); self._drag = None; self._grow_t.start(); self.setCursor(QtCore.Qt.SizeHorCursor)
    def event(self, e):
        if e.type() == QtCore.QEvent.Gesture:                        # PINCH: two fingers spread/close = zoom; lift = spring back
            g = e.gesture(QtCore.Qt.PinchGesture)
            if g is not None:
                if g.state() == QtCore.Qt.GestureStarted: self._peek_begin(self.mapFromGlobal(g.centerPoint().toPoint()).x())
                if g.changeFlags() & QtWidgets.QPinchGesture.ScaleFactorChanged and g.scaleFactor() > 0:
                    self._zoom_at(1.0 / g.scaleFactor(), self._peek_x)
                if g.state() in (QtCore.Qt.GestureFinished, QtCore.Qt.GestureCanceled): self._peek_end()
                return True
        return super().event(e)
    def wheelEvent(self, e):
        if not self.series or len(self.series.points) < 3: return
        if e.phase() != QtCore.Qt.NoScrollPhase:                     # TWO-FINGER touchpad: a peek, springs back on lift
            if e.phase() in (QtCore.Qt.ScrollBegin, QtCore.Qt.ScrollUpdate, QtCore.Qt.ScrollMomentum):
                self._peek_begin(e.position().x())
                dy = e.pixelDelta().y() or e.angleDelta().y() / 8
                if dy: self._zoom_at(max(0.85, min(1.18, 1.0 - dy / 240.0)), e.position().x())
            if e.phase() == QtCore.Qt.ScrollEnd: self._peek_end()
            return
        self._back_t.stop(); self._anim.stop(); self._peek = False      # a MOUSE wheel zooms for keeps (TradingView behaviour)
        self._zoom_at(0.8 if e.angleDelta().y() > 0 else 1.25, e.position().x())
    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self._drag = (e.position().x(), self._span()); self._drag_moved = False; self._hold_t.start()   # hold → peek zoom
    def mouseReleaseEvent(self, e):
        self._hold_t.stop(); self._drag = None; self.setCursor(QtCore.Qt.ArrowCursor)
        self._peek_end()
    def mouseDoubleClickEvent(self, e):
        self._x0 = self._x1 = None; self.update()
    def leaveEvent(self, e):
        self._hover = None; self.update()
    def mouseMoveEvent(self, e):
        if not self.series: return
        if self._drag is not None and abs(e.position().x() - self._drag[0]) > 4:
            self._drag_moved = True; self._hold_t.stop()               # a drag pans; it is not a hold
        if self._drag is not None and self._drag_moved:
            L, R = self._plot_lr(); x0, x1 = self._drag[1]
            dt = -(e.position().x() - self._drag[0]) / max(1, R - L) * (x1 - x0)
            ts = self.series.times(); span = x1 - x0
            nx0 = max(ts[0], min(ts[-1] - span, x0 + dt)); self._x0, self._x1 = nx0, nx0 + span
        self._hover = e.position().x(); self._hover_y = e.position().y(); self.update()
    # ── layout ──
    def _plot_lr(self):
        return 8, self.width() - 64
    def _panes(self):
        h = self.height() - 18; y = 4; panes = {}
        subs = [k for k in ("macd", "rsi") if self._active(k)]
        vol = self.on["volume"] and bool(self.series and self.series.volume)
        n_sub = len(subs) + (1 if vol else 0)
        share = {0: 0.0, 1: 0.24, 2: 0.22, 3: 0.19}[n_sub]                       # each lower pane's share of the height
        sub_h = max(64, int(h * share)) if subs else 0; vol_h = max(56, int(h * share * 0.85)) if vol else 0
        if h - sub_h * len(subs) - vol_h < h * 0.34:                              # never squeeze the price below a third
            k = (h * 0.66) / max(1, sub_h * len(subs) + vol_h); sub_h = int(sub_h * k); vol_h = int(vol_h * k)
        main_h = h - sub_h * len(subs) - vol_h
        panes["main"] = (y, main_h); y += main_h
        if vol: panes["volume"] = (y, vol_h); y += vol_h
        for k in subs: panes[k] = (y, sub_h); y += sub_h
        return panes
    # ── paint ──
    def paintEvent(self, e):
        """Two layers (like lightweight-charts' panes + crosshair layer): the chart is rendered once into a cached pixmap,
        keyed on everything it depends on; mouse moves repaint only the crosshair and legend over it."""
        key = (id(self.series), len(self.series.points) if self.series else 0, self._x0, self._x1, self.width(), self.height(),
               self.studies_allowed, tuple(sorted(self.on.items())), tuple(sorted((k, str(v)) for k, v in self.params.items())), self.notice)
        if getattr(self, "_layer_key", None) != key or getattr(self, "_layer", None) is None:
            dpr = self.devicePixelRatioF(); px = QtGui.QPixmap(int(self.width() * dpr), int(self.height() * dpr)); px.setDevicePixelRatio(dpr)
            px.fill(QtCore.Qt.transparent); hov, self._hover = self._hover, None
            q = QtGui.QPainter(px); self._paint(q, overlay=False); q.end(); self._hover = hov
            self._layer, self._layer_key = px, key
        qp = QtGui.QPainter(self); qp.drawPixmap(0, 0, self._layer)
        if self._hover is not None and self.series and len(self.series.points) >= 2: self._paint(qp, overlay=True)
        qp.end()
    def _paint(self, qp, overlay=False):
        qp.setRenderHint(QtGui.QPainter.Antialiasing)
        if overlay:                                                   # the overlay pass draws only what follows the cursor
            self._overlay(qp); return
        qp.fillRect(self.rect(), QtGui.QColor(SURFACE))
        qp.setPen(QtGui.QPen(QtGui.QColor("#14405c"), 1)); qp.drawRoundedRect(QtCore.QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 4, 4)
        s = self.series
        if not s or len(s.points) < 2:
            qp.setPen(QtGui.QColor(MUTED)); qp.drawText(self.rect(), QtCore.Qt.AlignCenter, self.notice or "no data yet"); return
        L, R = self._plot_lr(); x0, x1 = self._span(); st = self._studies()
        ts = s.times(); i0 = max(0, next((i for i, t in enumerate(ts) if t >= x0), 0) - 1); i1 = min(len(ts), next((i for i, t in enumerate(ts) if t > x1), len(ts)) + 1)
        xof = lambda t: L + (t - x0) / max(1, x1 - x0) * (R - L)
        panes = self._panes(); f = qp.font(); f.setPointSize(7); qp.setFont(f)
        # main pane
        py, ph = panes["main"]
        vals = [v for p in s.points[i0:i1] for v in (p[1:] if s.kind == "candles" else (p[1],)) if v is not None]
        for k in ("ribbon",):
            if k in st: vals += [v for line in st[k] for v in line[i0:i1] if v is not None]
        if "boll" in st: vals += [v for line in st["boll"][1:] for v in line[i0:i1] if v is not None]
        for line in s.lines.values(): vals += [v for t, v in line if x0 <= t <= x1 and v is not None]
        if not vals: vals = [0.0, 1.0]
        lo, hi = min(vals), max(vals); pad = (hi - lo) * 0.06 or 1.0; lo -= pad; hi += pad
        yof = lambda v: py + ph - (v - lo) / (hi - lo) * (ph - 8) - 4
        self._yof_main, self._lohi = yof, (lo, hi, py, ph)
        qp.setRenderHint(QtGui.QPainter.Antialiasing, False)              # grid + axes + candles: crisp, pixel-aligned
        if s.axis:                                    # round ticks in the DISPLAYED unit (KiB/s, kB/s, kb/s), not raw bytes
            base, mult = s.axis; top = max(abs(hi), 1) * mult; div = base ** max(0, int(math.log(top, base)))
            tk, _span = price_ticks(lo * mult / div, hi * mult / div, ph); ticks = [v * div / mult for v in tk]
        else:
            ticks, _span = price_ticks(lo, hi, ph)
        for v in ticks:
            y = CRISP(yof(v)); qp.setPen(QtGui.QPen(QtGui.QColor("#0f2231"), 1)); qp.drawLine(QtCore.QPointF(L, y), QtCore.QPointF(R, y))
            qp.setPen(QtGui.QColor(MUTED)); qp.drawText(QtCore.QRectF(R + 6, y - 6, 58, 12), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, s.fmt(v))
        qp.setPen(QtGui.QPen(QtGui.QColor("#14405c"), 1)); qp.drawLine(QtCore.QPointF(CRISP(R), 4), QtCore.QPointF(CRISP(R), self.height() - 16))   # price-axis border
        self._time_axis(qp, x0, x1, xof, self.height() - 14)
        qp.setRenderHint(QtGui.QPainter.Antialiasing, True)
        if "boll" in st:
            mid, up, lo_ = st["boll"]
            path = QtGui.QPainterPath(); started = False
            for i in range(i0, i1):
                if up[i] is None or lo_[i] is None: continue
                pt = QtCore.QPointF(xof(ts[i]), yof(up[i]))
                if not started: path.moveTo(pt); started = True
                else: path.lineTo(pt)
            for i in range(i1 - 1, i0 - 1, -1):
                if up[i] is None or lo_[i] is None: continue
                path.lineTo(QtCore.QPointF(xof(ts[i]), yof(lo_[i])))
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(0, 191, 255, 28)); qp.drawPath(path)
            for line, w in ((up, 0.8), (lo_, 0.8), (mid, 1.0)):
                self._line(qp, ts, line, i0, i1, xof, yof, QtGui.QColor(0, 191, 255, 170), w)
        if "ribbon" in st:
            for line, col in zip(st["ribbon"], RIBBON):
                self._line(qp, ts, line, i0, i1, xof, yof, QtGui.QColor(col), 1.0)
        if s.kind == "candles":
            step = (ts[-1] - ts[0]) / max(1, len(ts) - 1); bar_spacing = (R - L) * step / max(1, x1 - x0)
            cw = optimal_candle_width(bar_spacing); half = cw // 2
            qp.setRenderHint(QtGui.QPainter.Antialiasing, False)
            for t, o, h, l, c in s.points[i0:i1]:
                x = round(xof(t)); col = QtGui.QColor("#26a69a" if c >= o else "#ef5350")       # TradingView's own up/down
                qp.setPen(QtCore.Qt.NoPen); qp.setBrush(col)
                qp.drawRect(QtCore.QRect(x, round(yof(h)), 1, max(1, round(yof(l)) - round(yof(h)))))   # wick, 1 px, centred
                top, bot = round(min(yof(o), yof(c))), round(max(yof(o), yof(c)))
                qp.drawRect(QtCore.QRect(x - half, top, cw, max(1, bot - top)))
            qp.setRenderHint(QtGui.QPainter.Antialiasing, True)
        else:
            closes = s.closes(); grad = QtGui.QLinearGradient(0, py, 0, py + ph)
            grad.setColorAt(0, QtGui.QColor(247, 147, 26, 70)); grad.setColorAt(1, QtGui.QColor(247, 147, 26, 0))
            pts = self._decimate([QtCore.QPointF(xof(ts[i]), yof(closes[i])) for i in range(i0, min(i1, len(closes))) if closes[i] is not None])
            if len(pts) > 1:
                poly = QtGui.QPolygonF([QtCore.QPointF(pts[0].x(), py + ph)] + pts + [QtCore.QPointF(pts[-1].x(), py + ph)])
                qp.setRenderHint(QtGui.QPainter.Antialiasing, False)
                qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QBrush(grad)); qp.drawPolygon(poly)        # TradingView-style area fill
                qp.setRenderHint(QtGui.QPainter.Antialiasing, True)
            self._line(qp, ts, closes, i0, i1, xof, yof, QtGui.QColor(ORANGE), 2.0)
        # LAST-VALUE line + axis label (series-last-price-animation / price-axis-view): dashed, coloured by direction
        lastc = s.closes()[-1]; prevc = s.closes()[-2] if len(s.points) > 1 else lastc
        if lastc is not None and lo <= lastc <= hi:
            lcol = QtGui.QColor("#26a69a" if (lastc >= (prevc or lastc)) else "#ef5350")
            y = CRISP(yof(lastc)); qp.setRenderHint(QtGui.QPainter.Antialiasing, False)
            qp.setPen(QtGui.QPen(lcol, 1, QtCore.Qt.DashLine)); qp.drawLine(QtCore.QPointF(L, y), QtCore.QPointF(R, y))
            self._axis_label(qp, R, y, s.fmt(lastc), lcol); qp.setRenderHint(QtGui.QPainter.Antialiasing, True)
        for name, line in s.lines.items():
            pts = [(t, v) for t, v in line if v is not None]
            self._line(qp, [t for t, _ in pts], [v for _, v in pts], 0, len(pts), xof, yof, QtGui.QColor(BLUE), 1.0)
        # volume pane
        if "volume" in panes:
            vy, vh = panes["volume"]; vol = [(t, v) for t, v in s.volume if x0 <= t <= x1]
            vmax = max((v for _, v in vol), default=1.0) or 1.0
            top = vy + 18; vyof = lambda v: vy + vh - 2 - v / vmax * (vh - 22)
            # direction of each bar: the price close at that time vs the previous close (green up · red down)
            closes = s.closes(); tsl = ts
            def _dir(t):
                j = min(range(len(tsl)), key=lambda k: abs(tsl[k] - t)) if tsl else 0
                return closes[j] >= closes[j - 1] if j > 0 else True
            avg = sum(v for _, v in vol) / len(vol) if vol else 0
            chips = [(f"{self._short(vol[-1][1])} {s.unit}".rstrip(), GREEN if _dir(vol[-1][0]) else RED)] if vol else []
            if avg: chips.append((f"avg {self._short(avg)} · now {vol[-1][1] / avg:.1f}× avg", MUTED))
            self._pane_label(qp, vy, "VOLUME", chips)
            for frac in (0.5, 1.0):
                yy = vyof(vmax * frac); qp.setPen(QtGui.QPen(QtGui.QColor(GRID), 1, QtCore.Qt.DotLine)); qp.drawLine(QtCore.QPointF(L, yy), QtCore.QPointF(R, yy))
                self._scale(qp, yy, self._short(vmax * frac))
            if self.params["volume"] == "line":
                self._line(qp, [t for t, _ in vol], [v for _, v in vol], 0, len(vol), xof, vyof, QtGui.QColor("#4aa3d8"), 1.4)
            else:
                bw = max(1.0, (R - L) / max(1, len(vol)) * 0.75); qp.setPen(QtCore.Qt.NoPen)
                for t, v in vol:
                    qp.setBrush(QtGui.QColor(22, 199, 132, 170) if _dir(t) else QtGui.QColor(248, 81, 73, 170))
                    qp.drawRect(QtCore.QRectF(xof(t) - bw / 2, vyof(v), bw, vy + vh - 2 - vyof(v)))
                if "vsma" in st:
                    vt = [t for t, _ in s.volume]; self._line(qp, vt, st["vsma"], 0, len(vt), xof, vyof, QtGui.QColor("#FFD37A"), 1.4)
        if "macd" in panes and "macd" in st:
            my, mh = panes["macd"]; line, sig, hist = st["macd"]
            mv = [abs(v) for arr in (line, sig, hist) for v in arr[i0:i1] if v is not None] or [1.0]
            m = max(mv) or 1.0; mid = my + 18 + (mh - 22) / 2; myof = lambda v: mid - v / m * ((mh - 22) / 2)
            last = next((k for k in range(min(i1, len(line)) - 1, i0 - 1, -1) if line[k] is not None and sig[k] is not None), None)
            chips = []
            if last is not None:
                lv, sv, hv = line[last], sig[last], hist[last] or 0.0
                cross = "bullish — MACD above signal" if lv >= sv else "bearish — MACD below signal"
                chips = [(f"MACD {lv:+.2f}", BLUE), (f"signal {sv:+.2f}", ORANGE), (f"hist {hv:+.2f}", GREEN if hv >= 0 else RED),
                         (cross, GREEN if lv >= sv else RED)]
            self._pane_label(qp, my, f"MACD {'·'.join(map(str, self.params['macd']))}", chips)
            for v in (m, 0, -m):
                yy = myof(v); qp.setPen(QtGui.QPen(QtGui.QColor("#2a4a63" if v == 0 else GRID), 1, QtCore.Qt.SolidLine if v == 0 else QtCore.Qt.DotLine))
                qp.drawLine(QtCore.QPointF(L, yy), QtCore.QPointF(R, yy)); self._scale(qp, yy, f"{v:+.1f}" if v else "0")
            bw = max(1.0, (R - L) / max(1, i1 - i0) * 0.6)
            for i in range(i0, i1):
                if hist[i] is None: continue
                qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(22, 199, 132, 150) if hist[i] >= 0 else QtGui.QColor(248, 81, 73, 150))
                qp.drawRect(QtCore.QRectF(xof(ts[i]) - bw / 2, min(myof(0), myof(hist[i])), bw, abs(myof(hist[i]) - myof(0))))
            self._line(qp, ts, line, i0, i1, xof, myof, QtGui.QColor(BLUE), 1.8)
            self._line(qp, ts, sig, i0, i1, xof, myof, QtGui.QColor(ORANGE), 1.5)
        if "rsi" in panes and "rsi" in st:
            ry, rh = panes["rsi"]; r = st["rsi"]; ryof = lambda v: ry + rh - 2 - v / 100 * (rh - 22)
            lastv = next((r[k] for k in range(min(i1, len(r)) - 1, i0 - 1, -1) if r[k] is not None), None)
            zone = (("overbought (≥ 70)", RED) if lastv is not None and lastv >= 70 else ("oversold (≤ 30)", GREEN) if lastv is not None and lastv <= 30
                    else ("neutral (30–70)", MUTED))
            self._pane_label(qp, ry, f"RSI {self.params['rsi']}", ([(f"{lastv:.1f}", "#B794FF"), zone] if lastv is not None else []))
            qp.setPen(QtCore.Qt.NoPen)
            qp.setBrush(QtGui.QColor(248, 81, 73, 28)); qp.drawRect(QtCore.QRectF(L, ryof(100), R - L, ryof(70) - ryof(100)))   # overbought band
            qp.setBrush(QtGui.QColor(22, 199, 132, 28)); qp.drawRect(QtCore.QRectF(L, ryof(30), R - L, ryof(0) - ryof(30)))     # oversold band
            for lvl, col in ((70, RED), (50, "#2a4a63"), (30, GREEN)):
                qp.setPen(QtGui.QPen(QtGui.QColor(col), 1, QtCore.Qt.DashLine if lvl != 50 else QtCore.Qt.SolidLine)); qp.drawLine(QtCore.QPointF(L, ryof(lvl)), QtCore.QPointF(R, ryof(lvl)))
                self._scale(qp, ryof(lvl), str(lvl), col if lvl != 50 else MUTED)
            self._line(qp, ts, r, i0, i1, xof, ryof, QtGui.QColor("#B794FF"), 1.8)
        if True:                                                      # LEGEND at rest (cached layer): the latest values, always visible
            p = s.points[-1]; prev = s.points[-2][-1] if len(s.points) > 1 else None
            f = qp.font(); f.setPointSize(8); qp.setFont(f); fm = QtGui.QFontMetricsF(f); lx = L + 6
            if s.kind == "candles":
                o, h, l, c = p[1:5]; colv = "#26a69a" if c >= o else "#ef5350"
                items = [(s.label, INK), (f"O {s.fmt(o)}", None), (f"H {s.fmt(h)}", None), (f"L {s.fmt(l)}", None), (f"C {s.fmt(c)}", None)]
            else:
                c = p[1]; colv = "#F7931A"
                items = [(f"{s.label} {s.fmt(c)}", None)] + [(f"{name} {s.fmt(line[-1][1])}", BLUE) for name, line in s.lines.items() if line and line[-1][1] is not None]
            if prev and s.kind == "candles": items.append((f"{(c - prev) / prev * 100:+.2f}%", None))
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(7, 13, 20, 200))
            qp.drawRect(QtCore.QRectF(lx - 4, 6, sum(fm.horizontalAdvance(t) + 10 for t, _ in items) + 4, fm.height() + 4))
            for t, col in items:
                qp.setPen(QtGui.QColor(col or colv)); qp.drawText(QtCore.QPointF(lx, 8 + fm.ascent()), t); lx += fm.horizontalAdvance(t) + 10
    def _overlay(self, qp):
        s = self.series; L, R = self._plot_lr(); x0, x1 = self._span(); st = self._studies(); ts = s.times()
        xof = lambda t: L + (t - x0) / max(1, x1 - x0) * (R - L)
        f = qp.font(); f.setPointSize(7); qp.setFont(f)
        if self._hover is not None and L <= self._hover <= R:          # cover the resting legend with the hover legend
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(SURFACE)); qp.drawRect(QtCore.QRectF(L, 4, R - L, 34))
        # CROSSHAIR — lightweight-charts style: dashed vertical + horizontal lines, the price in a box on the price axis,
        # the time in a box on the time axis, and the bar's values in the top-left legend (not a floating card)
        if self._hover is not None and L <= self._hover <= R:
            tx = x0 + (self._hover - L) / max(1, R - L) * (x1 - x0)
            i = min(range(len(ts)), key=lambda k: abs(ts[k] - tx)); x = CRISP(xof(ts[i])); p = s.points[i]
            qp.setRenderHint(QtGui.QPainter.Antialiasing, False)
            pen = QtGui.QPen(QtGui.QColor(149, 152, 161, 150), 1, QtCore.Qt.DashLine)
            qp.setPen(pen); qp.drawLine(QtCore.QPointF(x, 4), QtCore.QPointF(x, self.height() - 16))
            hy = getattr(self, "_hover_y", None)
            if hy is not None and 4 <= hy <= self.height() - 16:
                y = CRISP(hy); qp.drawLine(QtCore.QPointF(L, y), QtCore.QPointF(R, y))
                main_lo, main_hi, mpy, mph = self._lohi
                if mpy <= hy <= mpy + mph:                                # price at the cursor, on the price axis
                    v = main_lo + (mpy + mph - 4 - hy) / max(1, mph - 8) * (main_hi - main_lo)
                    self._axis_label(qp, R, y, s.fmt(v), QtGui.QColor("#363a45"))
            tl = time.strftime("%a %d %b %y  %H:%M", time.gmtime(p[0])); f = qp.font(); fm = QtGui.QFontMetricsF(f)
            tw = fm.horizontalAdvance(tl) + 12; bx = max(L, min(x - tw / 2, R - tw)); by = self.height() - 15
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor("#363a45")); qp.drawRoundedRect(QtCore.QRectF(bx, by, tw, 14), 2, 2)
            qp.setPen(QtGui.QColor("#ffffff")); qp.drawText(QtCore.QRectF(bx, by, tw, 14), QtCore.Qt.AlignCenter, tl)
            qp.setRenderHint(QtGui.QPainter.Antialiasing, True)
            # top-left LEGEND — O H L C and the change of this bar, coloured by direction
            prev = s.points[i - 1][-1] if i > 0 else None
            if s.kind == "candles":
                o, h, l, c = p[1:5]; up = c >= o; ch = (c - prev) / prev * 100 if prev else None
                items = [(s.label, INK), (f"O {s.fmt(o)}", None), (f"H {s.fmt(h)}", None), (f"L {s.fmt(l)}", None), (f"C {s.fmt(c)}", None)]
                if ch is not None: items.append((f"{ch:+.2f}%", None))
                colv = "#26a69a" if up else "#ef5350"
            else:
                c = p[1]; ch = (c - prev) / prev * 100 if prev else None; colv = "#26a69a" if (prev is None or c >= prev) else "#ef5350"
                items = [(s.label, INK), (f"{s.fmt(c)} {s.unit}".strip(), None)] + ([(f"{ch:+.2f}%", None)] if ch is not None else [])
                for name, line in s.lines.items():
                    near = min(line, key=lambda q: abs(q[0] - p[0]), default=None)
                    if near and near[1] is not None: items.append((f"{name} {s.fmt(near[1])}", BLUE))
            lx = L + 6; f.setPointSize(8); qp.setFont(f); fm = QtGui.QFontMetricsF(f)
            qp.setPen(QtCore.Qt.NoPen); qp.setBrush(QtGui.QColor(7, 13, 20, 200))
            qp.drawRect(QtCore.QRectF(lx - 4, 6, sum(fm.horizontalAdvance(t) + 10 for t, _ in items) + 4, fm.height() + 4))
            for t, col in items:
                qp.setPen(QtGui.QColor(col or colv)); qp.drawText(QtCore.QPointF(lx, 8 + fm.ascent()), t); lx += fm.horizontalAdvance(t) + 10
            # study values at this bar, one quiet line under the legend
            extra = []
            if "boll" in st and st["boll"][1][i] is not None: extra.append(f"BB {s.fmt(st['boll'][2][i])} – {s.fmt(st['boll'][1][i])}")
            if "ribbon" in st: extra.append("EMA " + " · ".join(s.fmt(l_[i]) for l_ in st["ribbon"] if l_[i] is not None))
            if "macd" in st and st["macd"][0][i] is not None and st["macd"][1][i] is not None: extra.append(f"MACD {st['macd'][0][i]:+.2f} / {st['macd'][1][i]:+.2f}")
            if "rsi" in st and st["rsi"][i] is not None: extra.append(f"RSI {st['rsi'][i]:.1f}")
            if extra:
                f.setPointSize(7); qp.setFont(f); qp.setPen(QtGui.QColor(MUTED)); qp.drawText(QtCore.QPointF(L + 6, 24 + fm.ascent()), "   ".join(extra))

    def _axis_label(self, qp, R, y, text, bg, fg="#ffffff"):
        f = qp.font(); fm = QtGui.QFontMetricsF(f); w = fm.horizontalAdvance(text) + 10; h = fm.height() + 3
        qp.setPen(QtCore.Qt.NoPen); qp.setBrush(bg); qp.drawRoundedRect(QtCore.QRectF(R + 1, y - h / 2, min(w, self.width() - R - 3), h), 2, 2)
        qp.setPen(QtGui.QColor(fg)); qp.drawText(QtCore.QRectF(R + 6, y - h / 2, w, h), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
    @staticmethod
    def _decimate(pts):
        """≤ 2 points per pixel column — the first, min, max and last of each column, in order — so a 10 000-point line
        costs what the pixels can show (lightweight-charts draws at most what the bitmap can hold, too)."""
        if len(pts) < 600: return pts
        out = []; col = None; bucket = []
        def flush():
            if not bucket: return
            if len(bucket) <= 2: out.extend(bucket); return
            lo = min(bucket, key=lambda q: q.y()); hi = max(bucket, key=lambda q: q.y())
            mid = sorted({id(q): q for q in (lo, hi)}.values(), key=lambda q: q.x())
            out.append(bucket[0]); out.extend(m for m in mid if m is not bucket[0] and m is not bucket[-1]); out.append(bucket[-1])
        for q in pts:
            c = int(q.x())
            if c != col: flush(); bucket = []; col = c
            bucket.append(q)
        flush(); return out
    def _line(self, qp, ts, ys, i0, i1, xof, yof, col, w):
        """Software-rendered speed: a 1 px COSMETIC antialiased pen is ~100× cheaper than a 2 px stroked one (measured:
        1.8 ms vs 164 ms for 720 points). Lines meant to be bolder (w ≥ 1.5) are drawn twice, ½ px apart — a smooth
        ~1.5 px line for ~4 ms."""
        pen = QtGui.QPen(col, 1); pen.setCosmetic(True); qp.setPen(pen); qp.setBrush(QtCore.Qt.NoBrush)
        passes = (0.0, 0.55) if w >= 1.5 else (0.0,)
        seg = []
        def flush():
            if len(seg) > 1:
                poly = self._decimate(seg)
                for dy in passes: qp.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(q.x(), q.y() + dy) for q in poly]) if dy else QtGui.QPolygonF(poly))
        for i in range(i0, min(i1, len(ys))):
            v = ys[i]
            if v is None: flush(); seg = []; continue
            seg.append(QtCore.QPointF(xof(ts[i]), yof(v)))
        flush()
    def _pane_label(self, qp, y, text, chips=()):
        """Pane separator + title + coloured value chips (the latest reading of each line, in that line's colour)."""
        qp.setPen(QtGui.QPen(QtGui.QColor("#14405c"), 1)); qp.drawLine(QtCore.QPointF(8, y), QtCore.QPointF(self.width() - 8, y))
        f = qp.font(); f.setPointSize(8); f.setBold(True); qp.setFont(f)
        qp.setPen(QtGui.QColor(INK)); qp.drawText(QtCore.QPointF(12, y + 12), text)
        x = 12 + QtGui.QFontMetricsF(f).horizontalAdvance(text) + 10
        f.setBold(False); qp.setFont(f)
        for label, col in chips:
            qp.setPen(QtGui.QColor(col)); qp.drawText(QtCore.QPointF(x, y + 12), label)
            x += QtGui.QFontMetricsF(f).horizontalAdvance(label) + 12
        f.setPointSize(7); qp.setFont(f)
    def _scale(self, qp, y, text, col=MUTED):
        qp.setPen(QtGui.QColor(col)); R = self._plot_lr()[1]
        qp.drawText(QtCore.QRectF(R + 3, y - 6, 60, 12), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
    @staticmethod
    def _short(v):
        a = abs(v)
        for d, u in ((1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k")):
            if a >= d: return f"{v / d:.1f}{u}"
        return f"{v:.0f}" if a >= 10 else f"{v:.2f}"
    def _time_axis(self, qp, x0, x1, xof, y):
        """Weighted time marks (lightweight-charts): candidate marks at the finest step that fits, each weighted by the
        boundary it crosses; heaviest first, a mark is kept only if ≥ 8 px clear of the ones already kept. Year and month
        boundaries are bold."""
        L, R = self._plot_lr(); span = max(1, x1 - x0)
        for step in (300, 1800, 3600, 3 * 3600, 6 * 3600, 12 * 3600, 86400, 2 * 86400, 7 * 86400, 30 * 86400, 91 * 86400, 365 * 86400):
            if (R - L) / (span / step) >= 22: break
        cands, t = [], (int(x0 / step) + 1) * step
        while t <= x1:
            w, fmt = time_weight(t, t - step); cands.append((w, t, fmt)); t += step
        f = qp.font(); fm = QtGui.QFontMetricsF(f); kept = []
        for w, t, fmt in sorted(cands, key=lambda c: (-c[0], c[1])):
            lab = time.strftime(fmt, time.gmtime(t)); x = xof(t); half = fm.horizontalAdvance(lab) / 2 + 4
            if x - half < L or x + half > R: continue
            if all(abs(x - kx) >= half + kh + 8 for kx, kh, *_ in kept): kept.append((x, half, lab, w))
        qp.setRenderHint(QtGui.QPainter.Antialiasing, False)
        for x, half, lab, w in kept:
            qp.setPen(QtGui.QPen(QtGui.QColor("#0f2231"), 1)); qp.drawLine(QtCore.QPointF(CRISP(x), 4), QtCore.QPointF(CRISP(x), y - 2))   # vertical grid
            f.setBold(w >= 8); qp.setFont(f); qp.setPen(QtGui.QColor(INK if w >= 8 else MUTED))
            qp.drawText(QtCore.QRectF(x - half, y, 2 * half, 12), QtCore.Qt.AlignHCenter, lab)
        f.setBold(False); qp.setFont(f); qp.setRenderHint(QtGui.QPainter.Antialiasing, True)

class ChartDesk(QtWidgets.QWidget):
    """The desk: a strip (pages · the active page's chooser · studies with ⚙) over a stack of pages.
    Pages are external widgets (add_page) or canvas series (add_series). Settings persist in QSettings."""
    request = QtCore.Signal(str, dict)       # (series key, chooser params) → host fetches, then set_series()
    def __init__(self, settings=None, menu_fn=None):
        super().__init__()
        self._st = settings; self.menu_fn = menu_fn or self._menu
        self.canvas = DeskCanvas(); self.stack = QtWidgets.QStackedWidget(); self.stack.addWidget(self.canvas)
        self.pages, self.series, self.choosers, self._chooser_widgets = {}, {}, {}, {}
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        strip = QtWidgets.QHBoxLayout(); strip.setSpacing(4); self.strip = strip
        self.pagebox = QtWidgets.QComboBox(); self.pagebox.setMinimumWidth(128)
        self.pagebox.setStyleSheet("QComboBox{color:#F7931A;font-weight:700;border:1px solid #F7931A;border-radius:4px;padding:1px 6px}")
        self.pagebox.setToolTip("what the desk draws"); self.pagebox.activated.connect(lambda i: self.show_page(self.pagebox.itemData(i)))
        strip.addWidget(self.pagebox)
        self.chooser_box = QtWidgets.QHBoxLayout(); self.chooser_box.setSpacing(3); strip.addLayout(self.chooser_box)
        strip.addStretch(1)
        self.study_btns = {}
        for name, (label, choices, default) in STUDIES.items():
            b = QtWidgets.QToolButton(); b.setText(label); b.setCheckable(True); b.setObjectName("study")
            b.setStyleSheet("QToolButton{border:1px solid #14405c;border-radius:4px;padding:1px 5px;color:#8aa0b4;font-size:10px}"
                            "QToolButton:checked{color:#F7931A;border-color:#F7931A} QToolButton:hover{background:#14202e}")
            b.setToolTip(f"{label} — click to show/hide · right-click for its three settings")
            b.toggled.connect(lambda on, n=name: self._study_toggled(n, on))
            b.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, n=name, b=b: self._study_menu(n, b))
            strip.addWidget(b); self.study_btns[name] = b
        big = QtWidgets.QToolButton(); big.setText("⤢"); big.setToolTip("open the chart in its own large window (stays in sync)")
        big.setStyleSheet("QToolButton{border:1px solid #14405c;border-radius:4px;padding:1px 6px;color:#00BFFF}")
        big.clicked.connect(self.pop_out); strip.addWidget(big)
        self._bigs = []
        v.addLayout(strip); v.addWidget(self.stack, 1)
        self._restore_studies()
    # ── pages & series ──
    def add_page(self, key, label, widget):
        self.pages[key] = widget; self.stack.addWidget(widget); self._page_button(key, label)
    def add_series(self, key, label, chooser=None, unit="", fmt=None, studies=True):
        """studies=False for series where market studies mean nothing (bandwidth, fees): the study buttons hide."""
        self.series[key] = {"label": label, "unit": unit, "fmt": fmt, "data": None, "studies": studies}
        self.choosers[key] = chooser; self._page_button(key, label)
        if chooser: self._build_chooser(key, chooser)
    def _page_button(self, key, label):
        self.pagebox.addItem(label, key)
        if self._st and self._st.value("desk/page", "") == key: QtCore.QTimer.singleShot(0, lambda: self.show_page(key))
        elif self.pagebox.count() == 1: QtCore.QTimer.singleShot(0, lambda: self.show_page(key))
    def show_page(self, key):
        j = self.pagebox.findData(key)
        if j >= 0 and self.pagebox.currentIndex() != j: self.pagebox.setCurrentIndex(j)
        for k, w in self._chooser_widgets.items(): w.setVisible(k == key)
        allow = key in self.series and self.series[key].get("studies", True)
        for n, b in self.study_btns.items(): b.setVisible(allow)
        self.canvas.studies_allowed = allow
        if key in self.pages: self.stack.setCurrentWidget(self.pages[key])
        else:
            self.stack.setCurrentWidget(self.canvas); self._current = key
            d = self.series[key]["data"]
            if d is None: self.canvas.set_series(None, "loading…"); self.request.emit(key, self.params(key))
            else: self.canvas.set_series(d)
        if self._st: self._st.setValue("desk/page", key)
    def set_series(self, key, s, notice=""):
        if key not in self.series: return
        self.series[key]["data"] = s
        if getattr(self, "_current", None) == key and self.stack.currentWidget() is self.canvas:
            self.canvas.set_series(s, notice)
            for c in self._live_bigs(): c.set_series(s, notice)
    def _live_bigs(self):
        self._bigs = [c for c in self._bigs if c is not None and c.isVisible()]
        return self._bigs
    def pop_out(self):
        """The same chart, large: its own window with every pane, kept in sync with the desk (series + studies)."""
        w = QtWidgets.QWidget(None, QtCore.Qt.Window); w.setWindowTitle("📈 ₿ANKON chart desk — " + (self.series.get(getattr(self, "_current", ""), {}).get("label") or "chart"))
        w.resize(1180, 760); lay = QtWidgets.QVBoxLayout(w); lay.setContentsMargins(4, 4, 4, 4)
        c = DeskCanvas(); c.on = dict(self.canvas.on); c.params = dict(self.canvas.params); c.studies_allowed = self.canvas.studies_allowed
        c.set_series(self.canvas.series, self.canvas.notice); lay.addWidget(c)
        hint = QtWidgets.QLabel("wheel = zoom in time · drag = pan · double-click = whole span · studies follow the desk's buttons")
        hint.setStyleSheet("color:#5a6b7b;font-size:10px"); lay.addWidget(hint)
        w.setAttribute(QtCore.Qt.WA_DeleteOnClose); w.destroyed.connect(lambda *_: self._bigs.remove(c) if c in self._bigs else None)
        self._bigs.append(c); w.show()
    def refresh(self, key=None):
        key = key or getattr(self, "_current", None)
        if key in self.series: self.series[key]["data"] = None; self.request.emit(key, self.params(key))
    # ── choosers (the series' own option space, e.g. the whole CoinGecko free tier) ──
    def _build_chooser(self, key, ch):
        w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(3)
        boxes = {}
        for name in ("kinds", "days", "vs"):
            if name not in ch: continue
            cb = QtWidgets.QComboBox(); cb.setStyleSheet("font-size:10px"); cb.setMaxVisibleItems(16)
            for item in ch[name]:
                val, lab = (item if isinstance(item, tuple) else (item, str(item).upper()))
                cb.addItem(lab, val)
            saved = self._st.value(f"desk/{key}/{name}") if self._st else None
            if saved is not None:
                j = next((i for i in range(cb.count()) if str(cb.itemData(i)) == str(saved)), -1)
                if j >= 0: cb.setCurrentIndex(j)
            cb.currentIndexChanged.connect(lambda _i, k=key: self._chooser_changed(k))
            cb.setToolTip({"kinds": "what to draw", "days": "span (the free tier's granularity follows: 5-min · hourly · daily)", "vs": "quote currency (every one the free tier supports)"}[name])
            h.addWidget(cb); boxes[name] = cb
        r = QtWidgets.QToolButton(); r.setText("↻"); r.setToolTip("fetch again (answers are cached an hour)"); r.clicked.connect(lambda: self.refresh(key)); h.addWidget(r)
        w._boxes = boxes; w.hide(); self.chooser_box.addWidget(w); self._chooser_widgets[key] = w
    def params(self, key):
        w = self._chooser_widgets.get(key)
        return {n: cb.currentData() for n, cb in w._boxes.items()} if w else {}
    def extend_chooser(self, key, name, values):
        """Add options discovered at runtime (e.g. the full supported-currency list)."""
        w = self._chooser_widgets.get(key)
        if not w or name not in w._boxes: return
        cb = w._boxes[name]; have = {str(cb.itemData(i)) for i in range(cb.count())}
        for v in values:
            if str(v) not in have: cb.addItem(str(v).upper(), v)
    def _chooser_changed(self, key):
        if self._st:
            for n, v in self.params(key).items(): self._st.setValue(f"desk/{key}/{n}", v)
        self.refresh(key)
    # ── studies ──
    def _study_toggled(self, name, on):
        self.canvas.set_study(name, on=on)
        for c in self._live_bigs(): c.set_study(name, on=on)
        if self._st: self._st.setValue(f"desk/study/{name}", "true" if on else "false")
    def _study_menu(self, name, btn):
        label, choices, default = STUDIES[name]
        self.menu_fn(self, f"⚙ {label} — three settings", [(v, l, t) for v, l, t in choices], self.canvas.params[name],
                     lambda v: self._study_set(name, v))
    def _study_set(self, name, v):
        self.canvas.set_study(name, on=True, param=v); self.study_btns[name].setChecked(True)
        for c in self._live_bigs(): c.set_study(name, on=True, param=v)
        if self._st: self._st.setValue(f"desk/param/{name}", repr(v))
    def _restore_studies(self):
        for name in STUDIES:
            on = (self._st.value(f"desk/study/{name}", "true" if name == "volume" else "false") == "true") if self._st else (name == "volume")
            self.study_btns[name].setChecked(on); self.canvas.set_study(name, on=on)
            if self._st:
                raw = self._st.value(f"desk/param/{name}")
                if raw:
                    try:
                        import ast; v = ast.literal_eval(raw)
                        if any(v == c[0] for c in STUDIES[name][1]): self.canvas.set_study(name, param=v)
                    except Exception: pass
    @staticmethod
    def _menu(parent, title, choices, current, on_pick):
        m = QtWidgets.QMenu(parent); hd = m.addAction(title); hd.setEnabled(False); m.addSeparator()
        for val, label, tip in choices[:3]:
            a = m.addAction(label); a.setCheckable(True); a.setChecked(val == current); a.setToolTip(tip)
            a.triggered.connect(lambda _c, v=val: on_pick(v))
        m.exec(QtGui.QCursor.pos())


if __name__ == "__main__":                 # demo: python3 chartdesk.py  (synthetic random walk)
    import random, sys
    app = QtWidgets.QApplication(sys.argv); w = QtWidgets.QMainWindow(); w.setWindowTitle("chartdesk demo"); w.resize(900, 520)
    desk = ChartDesk(); w.setCentralWidget(desk)
    desk.add_series("demo", "demo walk", chooser={"days": [(7, "7 d"), (30, "30 d")]})
    def feed(key, params):
        n = 24 * int(params.get("days", 30)); t0 = int(time.time()) - n * 3600; v = 100.0; pts = []; vol = []
        for i in range(n):
            v *= 1 + random.gauss(0, 0.01); pts.append((t0 + i * 3600, v)); vol.append((t0 + i * 3600, abs(random.gauss(50, 20))))
        desk.set_series(key, Series(key, "demo", pts, volume=vol))
    desk.request.connect(feed); w.show(); sys.exit(app.exec())
