"""pricecard — the ₿TC price as a self-contained Qt module you can drop into ANY project.

    from pricecard import PriceFeed, PriceCard, PriceChip, PRICE_MIME

    feed = PriceFeed()                         # opt-in: nothing touches the network until .set_enabled(True)
    chip = PriceChip(feed)                     # toolbar label: click = on/off · DRAG it onto any widget
    card = PriceCard(some_widget); feed.updated.connect(card.set_data)   # floating, draggable, resizable

What it is NOT: a wallet, a signer, a node client. The price is PUBLIC data (CoinGecko's free tier,
one poll an hour, no key) — that is exactly why this module is safe to share and reuse anywhere.
Nothing private ever enters it: no node RPC, no wallet, no descriptor, no key. Never a key.

Dependencies: PySide6 + the standard library (`price_service.py` beside it does the two GETs).
Run `python3 pricecard.py` for a demo window.
"""
import os, sys, time
from decimal import Decimal

from PySide6 import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _price_api():
    """The ONLY path to the network in this module — loaded lazily, inside a fetch, so importing pricecard for its
    drawing (as the Geo Map does for its 🪙 card) never loads a network client. Isolation by construction."""
    try:
        from services.price_service import spot_usd, hourly_usd       # inside bankon-qt
    except ImportError:                                               # dropped into another project
        from price_service import spot_usd, hourly_usd
    return spot_usd, hourly_usd

PRICE_MIME = "application/x-bankon-price"
ORANGE, GREEN, MUTED, GRIP = "#F7931A", "#16C784", "#8aa0b4", "#3a4b5c"


def utc_fmt(ts, fmt="%H:%M"):
    return time.strftime(fmt, time.gmtime(ts)) + ("Z" if fmt == "%H:%M" else "")


class _Fetch(QtCore.QThread):
    done = QtCore.Signal(dict)
    failed = QtCore.Signal(str)
    def __init__(self, backfill):
        super().__init__(); self._backfill = backfill
    def run(self):
        try:
            spot_usd, hourly_usd = _price_api()
            out = {"spot": spot_usd()}
            if self._backfill:
                out["hist"] = hourly_usd(days=1)                  # last 24 h, snapped on the hour
            self.done.emit(out)
        except Exception as e:                                    # network is optional — never raise
            self.failed.emit(str(e)[:120])


class PriceFeed(QtCore.QObject):
    """ONE feed for every card and chip. Casual cadence: a 1-min heartbeat that only ACTS once an
    hour (the first spot inside each hour marks that hour). Off = zero network contact."""
    updated = QtCore.Signal(list, object)      # series [(epoch_s on-the-hour, usd)] · spot (usd, at) or None
    failed = QtCore.Signal(str)
    toggled = QtCore.Signal(bool)
    def __init__(self, parent=None, settings=None, key="geomap/price"):
        super().__init__(parent)
        self._st, self._key = settings, key
        self.series, self.spot, self.error = [], None, ""
        self._last = 0.0; self._w = None
        self._t = QtCore.QTimer(self); self._t.setInterval(60_000); self._t.timeout.connect(self._tick)
        self.enabled = bool(settings and settings.value(key, "false") == "true")
        if self.enabled: self._start()
    def set_enabled(self, on):
        on = bool(on)
        if on == self.enabled: return
        self.enabled = on
        if self._st: self._st.setValue(self._key, "true" if on else "false")
        if on: self._start()
        else: self._t.stop()
        self.toggled.emit(on)
    def _start(self):
        self._t.start(); self._fetch(backfill=len(self.series) < 2)
    def _tick(self):
        now = time.time(); cur_hr = int(now // 3600) * 3600
        if cur_hr not in {ts for ts, _ in self.series} or now - self._last >= 3900:
            self._fetch(backfill=len(self.series) < 2)
    def _fetch(self, backfill=False):
        if self._w is not None and self._w.isRunning(): return
        self._w = _Fetch(backfill); self._w.done.connect(self._on); self._w.failed.connect(self._fail); self._w.start()
    def _on(self, d):
        merged = dict(self.series); merged.update(dict(d.get("hist") or []))
        sp = d.get("spot") or {}
        if sp.get("usd") is not None:
            self._last = time.time()
            merged.setdefault(int(self._last // 3600) * 3600, float(sp["usd"]))
            self.spot = (float(sp["usd"]), sp.get("at") or self._last)
        self.series = sorted(merged.items())[-26:]; self.error = ""
        self.updated.emit(self.series, self.spot)
    def _fail(self, msg):
        self.error = f"CoinGecko unreachable — retrying (casual): {msg[:60]}"; self.failed.emit(self.error)
    def refresh(self):
        self._fetch(backfill=len(self.series) < 2)


class DragCard(QtWidgets.QWidget):
    """Shared overlay-card interaction: DRAG anywhere on the card to move it (release → on_layout,
    which may snap-dock + remember), drag the ⇲ corner to RESIZE — clamped to the parent.
    Subclasses may pin their height via _resize_h()."""
    MIN_W = 240
    def __init__(self, parent):
        super().__init__(parent)
        self.on_layout = None
        self._drag = None; self._resz = None
        self.compact = False; self.in_menu = False; self.on_menu = None   # accordion + top-menu-bar docking (host sets on_menu)
        self._press_at = None
        self._click_t = QtCore.QTimer(self); self._click_t.setSingleShot(True)
        self._click_t.setInterval(QtWidgets.QApplication.doubleClickInterval()); self._click_t.timeout.connect(self._compact_click)
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.OpenHandCursor)
    def setVisible(self, v):                      # a card living in the top menu bar stays hidden on the map
        super().setVisible(bool(v) and not self.in_menu)
    def _compact_click(self):                     # single click on a ONE-LINE card opens it
        if self.compact and hasattr(self, "set_compact"): self.set_compact(False)
    def accordion_dblclick(self, e, title_h):
        """Shared gesture: full card → double-click title = one line · one-line card → double-click = to the top menu bar
        (or open again when no host menu is bound). Single click on a one-line card opens it."""
        self._click_t.stop()
        if self.compact:
            if self.on_menu: self.on_menu(self)
            else: self.set_compact(False)
        elif e.position().y() <= title_h:
            self.set_compact(True)
    def _resize_h(self, h):
        return max(90, min(420, h))
    def _in_grip(self, pos):
        return pos.x() > self.width() - 18 and pos.y() > self.height() - 18
    def mousePressEvent(self, e):
        if e.button() != QtCore.Qt.LeftButton: return
        self._press_at = e.position()
        if self._in_grip(e.position()) and not self.compact:
            self._resz = (e.position().x(), e.position().y(), self.width(), self.height())
        else:
            self._drag = e.position(); self.setCursor(QtCore.Qt.ClosedHandCursor)
    def mouseMoveEvent(self, e):
        par = self.parentWidget()
        if self._resz is not None and par is not None:
            w = int(self._resz[2] + e.position().x() - self._resz[0])
            h = int(self._resz[3] + e.position().y() - self._resz[1])
            self.resize(max(self.MIN_W, min(par.width() - self.x() - 6, w)), self._resize_h(h))
            self.update()
        elif self._drag is not None and par is not None:
            np_ = self.mapToParent(e.position()) - self._drag
            self.move(int(max(0, min(np_.x(), par.width() - self.width()))),
                      int(max(0, min(np_.y(), par.height() - self.height()))))
        else:
            self.setCursor(QtCore.Qt.SizeFDiagCursor if self._in_grip(e.position())
                           else QtCore.Qt.OpenHandCursor)
    def mouseReleaseEvent(self, e):
        if self.compact and self._press_at is not None and (e.position() - self._press_at).manhattanLength() < 4:
            self._click_t.start()                 # waits out the double-click window
        self._press_at = None
        moved = self._drag is not None or self._resz is not None
        self._drag = self._resz = None
        self.setCursor(QtCore.Qt.OpenHandCursor)
        if moved and self.on_layout:
            self.on_layout()


class PriceCard(DragCard):
    """🪙 ₿TC/USD card — floats over whatever it is parented to, drawn IN-HOUSE with QPainter: the
    spot price, its age, and the last ~24 hourly prices each MARKED ON THE HOUR. Drag anywhere to
    move, ⇲ to resize, right-click → remove. `tzfmt(ts, fmt)` formats stamps; `sci()` says whether
    to print the quote's full decimal text instead of 2 dp."""
    removed = QtCore.Signal(object)
    compact_changed = QtCore.Signal(bool)
    COMPACT_H = 28
    def __init__(self, parent, tzfmt=utc_fmt, sci=lambda: False, removable=True, compact_key=None):
        super().__init__(parent)
        self._tzfmt, self._sci, self._removable = tzfmt, sci, removable
        self._series, self._spot, self._err = [], None, ""
        self._ckey = compact_key; self._full_h = 150
        self.compact = bool(compact_key and QtCore.QSettings("BANKON", "bankon-qt").value(compact_key, "false") == "true")
        self.setToolTip("🪙 ₿TC/USD — public data (CoinGecko, hourly) · double-click the title = one line · double-click the line = "
                        "into the top menu bar · click the line = chart again · drag to move · drag ⇲ to resize · right-click to remove")
        self.resize(300, self.COMPACT_H if self.compact else 150)
    def _resize_h(self, h):
        return self.COMPACT_H if self.compact else max(90, min(420, h))
    def mouseDoubleClickEvent(self, e):
        """ACCORDION: double-click the title row → the price as ONE line; double-click that line → the top menu bar;
        single click on the line → the chart again."""
        self.accordion_dblclick(e, 30)
    def menu_fields(self):
        """(text, colour, priority) for the top-menu strip — priority 0 is never dropped, higher drops first."""
        spot, sat = self._spot if self._spot else (None, None)
        out = [("₿ " + (self._usd(spot) if spot else "price …"), ORANGE, 0)]
        if len(self._series) >= 2 and self._series[-2][1]:
            pct = (self._series[-1][1] - self._series[-2][1]) / self._series[-2][1] * 100
            out.append((f"{pct:+.2f}%", GREEN if pct >= 0 else "#f85149", 1))
        if sat: out.append((self._tzfmt(sat) + (" stale" if time.time() - sat > 3900 else ""), MUTED, 2))
        return out
    def compact_width(self):
        f = QtGui.QFont(self.font()); f.setPointSize(11); f.setBold(True); w = QtGui.QFontMetricsF(f).horizontalAdvance("₿ $000,000.00 ") + 20
        f.setPointSize(8); f.setBold(False); w += QtGui.QFontMetricsF(f).horizontalAdvance("+0.00%  00:00Z (stale)") + 12
        return int(w)
    def set_compact(self, on):
        if on == self.compact: return
        if on: self._full_h, self._full_w = self.height(), self.width()
        self.compact = on
        if on: self.resize(self.compact_width(), self.COMPACT_H)        # vertical AND horizontal: one line, its own width
        else: self.resize(max(240, getattr(self, "_full_w", 300)), max(120, self._full_h))
        if self._ckey: QtCore.QSettings("BANKON", "bankon-qt").setValue(self._ckey, "true" if on else "false")
        self.update(); self.compact_changed.emit(on)
    def set_data(self, series, spot):
        self._series = list(series or []); self._err = ""
        if spot: self._spot = spot
        self.update()
    def set_error(self, msg):
        self._err = msg or ""; self.update()
    def contextMenuEvent(self, e):
        if not self._removable: return
        m = QtWidgets.QMenu(self)
        a = m.addAction("✖ remove this price card")
        if m.exec(e.globalPos()) is a: self.removed.emit(self)
    def _usd(self, v):
        dv = Decimal(str(v))
        return f"${dv:,}" if self._sci() else f"${dv:,.2f}"
    def paintEvent(self, e):
        qp = QtGui.QPainter(self); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        qp.setPen(QtGui.QPen(QtGui.QColor(ORANGE), 1))
        qp.setBrush(QtGui.QBrush(QtGui.QColor(4, 7, 12, 215)))
        qp.drawRoundedRect(0, 0, w - 1, h - 1, 8, 8)
        f = qp.font()
        spot, sat = self._spot if self._spot else (None, None)
        if self.compact:                                           # ONE line: the digital price, the hour's change, its time
            ch = ""
            if len(self._series) >= 2 and self._series[-2][1]:
                pct = (self._series[-1][1] - self._series[-2][1]) / self._series[-2][1] * 100
                ch = f"{pct:+.2f}%"; chcol = GREEN if pct >= 0 else "#f85149"
            f.setPointSize(11); f.setBold(True); qp.setFont(f); qp.setPen(QtGui.QColor(ORANGE))
            txt = f"₿ {self._usd(spot)}" if spot else "₿ price …"
            fm = QtGui.QFontMetricsF(f); qp.drawText(QtCore.QPointF(10, h / 2 + fm.ascent() / 2 - 2), txt); x = 10 + fm.horizontalAdvance(txt) + 8
            f.setPointSize(8); f.setBold(False); qp.setFont(f); fm = QtGui.QFontMetricsF(f)
            if ch: qp.setPen(QtGui.QColor(chcol)); qp.drawText(QtCore.QPointF(x, h / 2 + fm.ascent() / 2 - 1), ch); x += fm.horizontalAdvance(ch) + 8
            if sat: qp.setPen(QtGui.QColor(MUTED)); qp.drawText(QtCore.QPointF(x, h / 2 + fm.ascent() / 2 - 1), self._tzfmt(sat) + (" (stale)" if time.time() - sat > 3900 else ""))
            qp.end(); return
        qp.setPen(QtGui.QColor(GRIP)); qp.drawText(w - 14, h - 5, "⇲")
        f.setPointSize(14); f.setBold(True); qp.setFont(f); qp.setPen(QtGui.QColor(ORANGE))
        qp.drawText(QtCore.QRectF(10, 4, w - 20, 24), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter,
                    f"₿ {self._usd(spot)}" if spot else "₿ price …")
        f.setPointSize(8); f.setBold(False); qp.setFont(f); qp.setPen(QtGui.QColor(MUTED))
        age_s = f" · {'last' if self._err else 'updated'} {self._tzfmt(sat)}" if sat else ""
        if sat and time.time() - sat > 3900: age_s += " (stale)"
        sub = (self._err or "CoinGecko free tier · casual hourly poll · marked on the hour") + age_s
        qp.drawText(QtCore.QRectF(10, 26, w - 20, 14), QtCore.Qt.AlignLeft, sub[:96])
        s = self._series[-25:]
        if len(s) < 2:
            qp.end(); return
        L, R, T, B = 12, w - 12, 48, h - 20
        vals = [p for _, p in s]
        lo, hi = min(vals), max(vals); pad = max(1.0, (hi - lo) * 0.15); lo -= pad; hi += pad
        xof = lambda i: L + i / (len(s) - 1) * (R - L)
        yof = lambda v: B - (v - lo) / (hi - lo) * (B - T)
        qp.setPen(QtGui.QColor("#5a7891"))
        for i, (ts, _v) in enumerate(s):
            if (ts // 3600) % 4 == 0:
                qp.drawText(int(xof(i)) - 14, h - 6, self._tzfmt(ts, "%H:%M"))
        line = QtGui.QPainterPath(); line.moveTo(xof(0), yof(s[0][1]))
        for i, (_ts, v) in enumerate(s[1:], 1): line.lineTo(xof(i), yof(v))
        qp.setPen(QtGui.QPen(QtGui.QColor(ORANGE), 1.6)); qp.setBrush(QtCore.Qt.NoBrush)
        qp.drawPath(line)
        qp.setPen(QtGui.QPen(QtGui.QColor("#0b0f15"), 1)); qp.setBrush(QtGui.QBrush(QtGui.QColor(ORANGE)))
        for i, (_ts, v) in enumerate(s):
            qp.drawEllipse(QtCore.QPointF(xof(i), yof(v)), 2.4, 2.4)
        qp.setBrush(QtGui.QBrush(QtGui.QColor(GREEN)))
        qp.drawEllipse(QtCore.QPointF(xof(len(s) - 1), yof(s[-1][1])), 3.2, 3.2)
        qp.setPen(QtGui.QColor(GREEN))
        qp.drawText(int(min(xof(len(s) - 1) - 52, w - 64)), int(yof(s[-1][1])) - 6, self._usd(s[-1][1]))
        qp.setPen(QtGui.QColor("#5a7891"))
        vmax, vmin = max(vals), min(vals)
        qp.drawText(L + 2, max(T + 10, int(yof(vmax)) - 4), self._usd(vmax))
        qp.drawText(L + 2, min(B - 4, int(yof(vmin)) + 10), self._usd(vmin))
        qp.end()


class PriceChip(QtWidgets.QLabel):
    """Toolbar chip: the spot price when the feed is on, 'off' when it is not. CLICK toggles the
    feed; DRAG it (press-and-move) onto any drop target that accepts PRICE_MIME — in ₿ANKON every
    tab page and both tab rows do — to pin a price card there."""
    def __init__(self, feed, sci=lambda: False, parent=None):
        super().__init__("  🪙 ₿ price off", parent)
        self.feed, self._sci, self._press = feed, sci, None
        self.setCursor(QtCore.Qt.OpenHandCursor)
        self.setToolTip("🪙 ₿TC/USD — PUBLIC data (CoinGecko free tier, one poll an hour; opt-in: off = zero external contact).\n"
                        "Click to turn the feed on/off · DRAG this chip onto any tab (or its name in the tab bar) to pin a "
                        "price card there — the card is yours to move, resize and remove; placements are remembered.")
        feed.updated.connect(self._on); feed.failed.connect(lambda m: self._paint()); feed.toggled.connect(lambda _o: self._paint())
        self._paint()
    def _on(self, series, spot):
        self._paint()
    def _paint(self):
        if not self.feed.enabled:
            self.setText("  🪙 ₿ price off"); self.setStyleSheet("color:#5a6b7b; padding:1px 7px; border-radius:7px")
            return
        sp = self.feed.spot
        if sp:
            dv = Decimal(str(sp[0])); txt = f"${dv:,}" if self._sci() else f"${dv:,.2f}"
            stale = time.time() - sp[1] > 3900
            self.setText(f"  🪙 ₿ {txt}" + (" (stale)" if stale else ""))
            self.setStyleSheet(f"color:{ORANGE if not stale else MUTED}; font-weight:700; padding:1px 7px; border-radius:7px")
        else:
            self.setText("  🪙 ₿ price …" if not self.feed.error else "  🪙 ₿ price ✗")
            self.setStyleSheet(f"color:{MUTED}; padding:1px 7px; border-radius:7px")
    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton: self._press = e.position()
    def mouseMoveEvent(self, e):
        if self._press is None: return
        if (e.position() - self._press).manhattanLength() < QtWidgets.QApplication.startDragDistance(): return
        self._press = None
        mime = QtCore.QMimeData(); mime.setData(PRICE_MIME, b"btc-usd")
        drag = QtGui.QDrag(self); drag.setMimeData(mime); drag.setPixmap(self.grab()); drag.setHotSpot(e.position().toPoint())
        drag.exec(QtCore.Qt.CopyAction)
    def mouseReleaseEvent(self, e):
        if self._press is not None and e.button() == QtCore.Qt.LeftButton:
            self.feed.set_enabled(not self.feed.enabled)
        self._press = None


if __name__ == "__main__":                       # demo: python3 pricecard.py
    app = QtWidgets.QApplication(sys.argv)
    win = QtWidgets.QMainWindow(); win.setWindowTitle("pricecard demo"); win.resize(640, 400)
    feed = PriceFeed(win)
    bar = win.addToolBar("price"); bar.addWidget(PriceChip(feed))
    page = QtWidgets.QWidget(); page.setStyleSheet("background:#06090e"); win.setCentralWidget(page)
    card = PriceCard(page); card.move(20, 20); feed.updated.connect(card.set_data); feed.failed.connect(card.set_error)
    card.removed.connect(lambda c: c.hide())
    feed.set_enabled(True)
    win.show(); sys.exit(app.exec())
