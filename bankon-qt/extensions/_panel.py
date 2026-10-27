"""ExtPanel — the ONE Qt panel that renders ANY extension (so extensions stay Qt-free).

    header (TITLE · DOC) · status line from probe() every EVERY s while visible · one button per
    ACTION · output line · everything evidenced to .history as 'ice-<KEY>'.
Hooked into the 🧊 ICE tab by: for m in ice_ext.discover(): v.addWidget(ExtPanel(m))
Honours the shell's DISPLAY mode: an extension's render(state) may import fmt_* from the shell via
state["_fmt"] (a dict of the helpers) when it wants actual/scientific notation.
"""
from PySide6 import QtCore, QtWidgets

COL = {"ok": "#16C784", "warn": "#F7931A", "alert": "#f85149", "off": "#5a6b7b"}


class ExtPanel(QtWidgets.QFrame):
    def __init__(self, mod, fmt=None, spawn_fn=None):
        super().__init__()
        from services import ice_ext as X
        self.X, self.m, self._fmt, self._spawn = X, mod, fmt or {}, spawn_fn
        self.setStyleSheet("QFrame{border:1px solid #0e3d57;border-radius:6px}")
        v = QtWidgets.QVBoxLayout(self)
        hd = QtWidgets.QLabel(getattr(mod, "TITLE", mod.KEY)); hd.setStyleSheet("color:#F7931A;font-weight:700;border:0")
        if getattr(mod, "DOC", ""): hd.setToolTip(mod.DOC)
        v.addWidget(hd)
        self.line = QtWidgets.QLabel("…"); self.line.setWordWrap(True)
        self.line.setStyleSheet("border:0;font-family:'DejaVu Sans Mono',monospace;color:#d6e3ef")
        self.line.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); v.addWidget(self.line)
        acts = getattr(mod, "ACTIONS", []) or []
        if acts:
            row = QtWidgets.QHBoxLayout()
            for label, fn, tip, root in acts:
                b = QtWidgets.QPushButton(label); b.setToolTip((tip or "") + ("  (pkexec)" if root else ""))
                b.clicked.connect(lambda _c, l=label, f=fn: self._act(l, f)); row.addWidget(b)
            row.addStretch(1); v.addLayout(row)
        self.out = QtWidgets.QLabel(""); self.out.setWordWrap(True); self.out.setStyleSheet("border:0;color:#8aa0b4;font-size:10px")
        v.addWidget(self.out)
        self._busy = False; self.state = {}
        self._t = QtCore.QTimer(self); self._t.timeout.connect(self.tick)
        self._t.start(int(float(getattr(mod, "EVERY", 5.0)) * 1000)); QtCore.QTimer.singleShot(600, self.tick)
    def tick(self):
        if self._busy or not self.isVisible(): return
        self._busy = True
        work = lambda: self.X.safe_probe(self.m)
        if self._spawn: self._spawn(work, self._on, lambda _e: setattr(self, "_busy", False))
        else: self._on(work())
    def _on(self, st):
        self._busy = False; st["_fmt"] = self._fmt; self.state = st
        self.line.setText(self.X.render(self.m, st))
        self.line.setStyleSheet(f"border:0;font-family:'DejaVu Sans Mono',monospace;color:{COL.get(self.X.level(self.m, st), '#d6e3ef')}")
    def _act(self, label, fn):
        self.out.setText(f"{label} …")
        def work():
            try: return str(fn())
            except Exception as e: return f"failed: {e}"
        def done(msg):
            self.out.setText(f"{label}: {msg}"); self.X.evidence(self.m, action=label, result=msg[:300])
            QtCore.QTimer.singleShot(1500, self.tick)
        if self._spawn: self._spawn(work, done, lambda e: done(f"failed: {e}"))
        else: done(work())
