"""navmenu — ONE point of access to everything, in the style of the accordioned GNOME applications menu.

    btn = NavMenuButton(groups_fn, title="☰ ₿ANKON")
    toolbar.addWidget(btn)

`groups_fn()` returns the menu fresh each time it opens, so tabs added or removed later appear:
    [ ("📊 Main events · diagnostics", [ (label, callback, tooltip), ... ]), ("🧪 Advanced", [...]), ... ]

The popup: a search line at the top (type to filter every item across every group), then the groups as
accordion sections — click a header to open it, the others fold (one open at a time, like the GNOME menu),
the open section is remembered. Enter opens the first match, Esc closes. Pure Qt Widgets, no dependencies:
drop it into any PySide6 app of the dApp. The web twin is shared/navmenu.js.
"""
from PySide6 import QtCore, QtGui, QtWidgets

STYLE = """
QFrame#navpop { background:#070d14; border:1px solid #F7931A; border-radius:8px; }
QLineEdit#navq { background:#0a121b; border:1px solid #14405c; border-radius:5px; padding:5px 8px; color:#eef3f8; }
QPushButton#navhead { text-align:left; border:0; border-bottom:1px solid #0e2738; padding:6px 8px; color:#F7931A;
                      font-weight:700; background:transparent; }
QPushButton#navhead:hover { background:#0f1a26; }
QPushButton#navitem { text-align:left; border:0; padding:4px 10px 4px 26px; color:#d6e3ef; background:transparent; }
QPushButton#navitem:hover, QPushButton#navitem:focus { background:#14202e; color:#ffffff; }
QLabel#navnone { color:#5a6b7b; padding:6px 10px; }
"""


class NavMenuPopup(QtWidgets.QFrame):
    def __init__(self, groups, settings=None, parent=None):
        super().__init__(parent, QtCore.Qt.Popup)
        self.setObjectName("navpop"); self.setStyleSheet(STYLE)
        self._st = settings; self._sections = []; self._items = []
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6); v.setSpacing(4)
        self.q = QtWidgets.QLineEdit(); self.q.setObjectName("navq"); self.q.setPlaceholderText("search every view…  (Enter opens · Esc closes)")
        self.q.textChanged.connect(self._filter); self.q.returnPressed.connect(self._open_first); v.addWidget(self.q)
        area = QtWidgets.QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QtWidgets.QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        holder = QtWidgets.QWidget(); self.lay = QtWidgets.QVBoxLayout(holder); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(0)
        area.setWidget(holder); v.addWidget(area, 1)
        open_key = self._st.value("navmenu/open", "") if self._st else ""
        for gi, (title, items) in enumerate(groups):
            head = QtWidgets.QPushButton(); head.setObjectName("navhead"); head.setCheckable(True); head.setFlat(True)
            head.setCursor(QtCore.Qt.PointingHandCursor); head.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            body = QtWidgets.QWidget(); bl = QtWidgets.QVBoxLayout(body); bl.setContentsMargins(0, 2, 0, 4); bl.setSpacing(0)
            btns = []
            for label, cb, tip in items:
                b = QtWidgets.QPushButton(label); b.setObjectName("navitem"); b.setFlat(True); b.setCursor(QtCore.Qt.PointingHandCursor)
                if tip: b.setToolTip(tip)
                b.clicked.connect(lambda _c, cb=cb: self._go(cb)); bl.addWidget(b); btns.append(b); self._items.append((label.lower(), b, cb, gi))
            sec = dict(title=title, head=head, body=body, btns=btns)
            head.clicked.connect(lambda on, i=gi: self._toggle(i))
            self._sections.append(sec); self.lay.addWidget(head); self.lay.addWidget(body)
        self.lay.addStretch(1)
        self.none = QtWidgets.QLabel("nothing matches"); self.none.setObjectName("navnone"); self.none.hide(); v.addWidget(self.none)
        idx = next((i for i, s in enumerate(self._sections) if s["title"] == open_key), 0)
        self._toggle(idx)
        self.resize(320, min(560, 90 + 28 * sum(len(s["btns"]) for s in self._sections[:1]) + 34 * len(self._sections)))
    def _label(self, i, opened):
        s = self._sections[i]; s["head"].setText(f"{'▾' if opened else '▸'}  {s['title']}   ({len(s['btns'])})")
    def _toggle(self, i):
        for j, s in enumerate(self._sections):                    # accordion: one section open at a time
            on = (j == i) and not (s["body"].isVisible() and j == i and s.get("open"))
            s["open"] = on; s["body"].setVisible(on); s["head"].setChecked(on); self._label(j, on)
        if self._st: self._st.setValue("navmenu/open", self._sections[i]["title"])
    def _filter(self, text):
        t = text.strip().lower(); any_hit = False
        for s in self._sections:
            hits = 0
            for b in s["btns"]:
                ok = not t or t in b.text().lower(); b.setVisible(ok); hits += ok
            if t:
                s["body"].setVisible(hits > 0); s["head"].setVisible(hits > 0); self._label(self._sections.index(s), hits > 0)
            else:
                s["head"].setVisible(True); s["body"].setVisible(s.get("open", False)); self._label(self._sections.index(s), s.get("open", False))
            any_hit |= hits > 0
        self.none.setVisible(bool(t) and not any_hit)
    def _open_first(self):
        for _l, b, cb, _g in self._items:
            if b.isVisible() and b.parentWidget().isVisible(): self._go(cb); return
    def _go(self, cb):
        self.hide()
        try: cb()
        except Exception as e: print("navmenu:", e)
    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key_Escape: self.hide(); return
        super().keyPressEvent(e)
    def showEvent(self, e):
        super().showEvent(e); self.q.setFocus()


class NavMenuButton(QtWidgets.QToolButton):
    """The single tab point: one button that opens the whole accordion."""
    def __init__(self, groups_fn, title="☰", settings=None, parent=None):
        super().__init__(parent)
        self._fn, self._st = groups_fn, settings
        self.setText(title); self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setToolTip("Every view in one menu — search, or open a section (Ctrl+K)")
        self.setStyleSheet("QToolButton{color:#F7931A;font-weight:800;border:1px solid #F7931A;border-radius:6px;padding:2px 9px}"
                           "QToolButton:hover{background:#1a1200}")
        self.clicked.connect(self.open)
        self._pop = None
    def open(self):
        self._pop = NavMenuPopup(self._fn(), self._st, self.window())
        g = self.mapToGlobal(QtCore.QPoint(0, self.height() + 2))
        scr = (self.screen() or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        self._pop.move(max(scr.left(), min(g.x(), scr.right() - self._pop.width())), max(scr.top(), min(g.y(), scr.bottom() - self._pop.height())))
        self._pop.show()


if __name__ == "__main__":                      # demo: python3 navmenu.py
    import sys
    app = QtWidgets.QApplication(sys.argv); w = QtWidgets.QMainWindow(); w.resize(700, 400)
    lab = QtWidgets.QLabel("pick something", alignment=QtCore.Qt.AlignCenter); w.setCentralWidget(lab)
    say = lambda t: (lambda: lab.setText(t))
    groups = [("📊 Main", [(n, say(n), None) for n in ("Overview", "Node", "Logs", "Net Map", "Geo Map")]),
              ("🧪 Advanced", [(n, say(n), None) for n in ("₿TC.oracle", "Indexes", "I.C.E.", "RPC Console")]),
              ("🧰 Tools", [("Admin", say("Admin"), None), ("Web console", say("web"), None)])]
    bar = w.addToolBar("nav"); bar.addWidget(NavMenuButton(lambda: groups, "☰ ₿ANKON"))
    w.show(); sys.exit(app.exec())
