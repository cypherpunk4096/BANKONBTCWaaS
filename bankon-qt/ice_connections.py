"""🔌 Connections — the ICE dialog for setting up connections and reading their diagnostics.

Four pages, every number honest, every action a single task evidenced to .history:
  📶 Wi-Fi        scan (SSID · BSSID · channel · signal · security · in use) · connect (password
                  never logged) · saved profiles (autoconnect, priority, retries, power-save, BSSID pin)
  🌐 Reachability every inbound path as an option with its live state (IPv4 forward · IPv6 pinhole ·
                  PCP · UPnP · Tor onion · I2P · ufw · tunnel) + one button per path the host can act on
                  + the onion SELF-TEST (dial our own .onion through Tor)
  ⇶ Peers         manual peers (addnode add / onetry / remove) with connected state
  🕸 Peers · load  the peer-count dial (🪶 minimal 8+blocksonly · 🐢 16 · ⚖ 64 default · 🚀 128 ·
                  🔥 256 · custom) with the node's measured network use over time and a per-setting
                  table, so the optimal setting is READ off the evidence, not guessed
  🩺 Diagnostics  link · gateway · route · internet · DNS · MTU · PHY · errors · drops — from ping,
                  ip, getent, iw; re-run on demand; copy as text
Qt only here; everything it calls lives in services/ice_netkeep.py · ice_lan.py · ice_reach.py."""
import os, subprocess, json, time
from PySide6 import QtCore, QtWidgets, QtGui

CORE_TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bankon-core-resources.py")
ORANGE, GREEN, BLUE = "#F7931A", "#16C784", "#00BFFF"


class NetUseChart(QtWidgets.QWidget):
    """Network use over time (QPainter, static — repaints only when fed): orange = bytes IN
    per second, green = bytes OUT, faint blue = connected peers (right axis). Vertical ticks mark
    where the configured maxconnections changed, so cause and effect sit on the same axis."""
    def __init__(self):
        super().__init__(); self.setMinimumHeight(170); self._pts = []; self._marks = []; self._fmt = None
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
    def feed(self, pts, marks, fmt_rate):
        self._pts, self._marks, self._fmt = pts, marks, fmt_rate; self.update()
    def paintEvent(self, e):
        qp = QtGui.QPainter(self); qp.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height(); qp.fillRect(0, 0, W, H, QtGui.QColor("#070d14"))
        L, R, T, B = 58, 44, 10, 22; w, h = W - L - R, H - T - B
        if not self._pts or w < 20 or h < 20:
            qp.setPen(QtGui.QColor(DIM)); qp.drawText(self.rect(), QtCore.Qt.AlignCenter, "no samples in this window yet — one per minute while ₿ANKON runs"); return
        t0, t1 = self._pts[0][0], self._pts[-1][0]; span = max(1.0, t1 - t0)
        ymax = max(max(p[1] or 0, p[2] or 0) for p in self._pts) or 1.0
        pmax = max((p[3] or 0) for p in self._pts) or 1.0
        X = lambda t: L + (t - t0) / span * w
        Y = lambda v: T + h - (v / ymax) * h
        P = lambda n: T + h - (n / pmax) * h
        qp.setPen(QtGui.QPen(QtGui.QColor("#0e2738"), 1))
        for k in range(5):
            y = T + h * k / 4; qp.drawLine(L, y, L + w, y)
            qp.setPen(QtGui.QColor("#5a6b7b")); qp.drawText(QtCore.QRectF(0, y - 7, L - 6, 14), QtCore.Qt.AlignRight, self._fmt(ymax * (1 - k / 4)))
            qp.drawText(QtCore.QRectF(L + w + 4, y - 7, R, 14), QtCore.Qt.AlignLeft, f"{pmax * (1 - k / 4):.0f}p")
            qp.setPen(QtGui.QPen(QtGui.QColor("#0e2738"), 1))
        for t, lab in self._marks:                                   # setting changes
            x = X(t); qp.setPen(QtGui.QPen(QtGui.QColor(BLUE), 1, QtCore.Qt.DashLine)); qp.drawLine(x, T, x, T + h)
            qp.setPen(QtGui.QColor(BLUE)); qp.drawText(QtCore.QPointF(x + 3, T + 11), lab)
        for col, idx, width in ((QtGui.QColor(0, 191, 255, 110), 3, 1.0), (QtGui.QColor(GREEN), 2, 1.6), (QtGui.QColor(ORANGE), 1, 1.6)):
            path = QtGui.QPainterPath(); first = True
            for p in self._pts:
                v = p[idx]
                if v is None: continue
                pt = QtCore.QPointF(X(p[0]), (P if idx == 3 else Y)(v))
                path.moveTo(pt) if first else path.lineTo(pt); first = False
            qp.setPen(QtGui.QPen(col, width)); qp.drawPath(path)
        qp.setPen(QtGui.QColor("#5a6b7b"))
        for frac in (0.0, 0.5, 1.0):
            t = t0 + span * frac; lab = time.strftime("%d %H:%M", time.localtime(t))
            qp.drawText(QtCore.QRectF(X(t) - 40, T + h + 4, 80, 16), QtCore.Qt.AlignCenter, lab)
        qp.setPen(QtGui.QColor(ORANGE)); qp.drawText(QtCore.QPointF(L + 6, T + h - 6), "▼ in B/s")
        qp.setPen(QtGui.QColor(GREEN)); qp.drawText(QtCore.QPointF(L + 70, T + h - 6), "▲ out B/s")
        qp.setPen(QtGui.QColor(BLUE)); qp.drawText(QtCore.QPointF(L + 140, T + h - 6), "— peers (right axis)")

OK, WARN, BAD, DIM = "#16C784", "#F7931A", "#f85149", "#5a6b7b"
STATE_COL = {"working": OK, "configured": WARN, "installed": WARN, "candidate": WARN, "available": DIM,
             "unknown": DIM, "unsupported": DIM, "error": BAD, "blocked": BAD, "manual": DIM, "no-ipv6": DIM, "router-has-igd": WARN}


def _mono(w):
    w.setStyleSheet("font-family:'DejaVu Sans Mono',monospace"); return w


class ConnectionsDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, spawn_fn=None, fmt=None):
        super().__init__(parent)
        self.setWindowTitle("🔌 ICE — Connections: set up · reach · diagnose"); self.resize(980, 640)
        self._spawn = spawn_fn; self._fmt = fmt or {}
        from services import ice_netkeep as N, ice_lan as L, ice_reach as R
        self.N, self.L, self.R = N, L, R
        lay = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget(); lay.addWidget(self.tabs, 1)
        self.tabs.addTab(self._wifi_page(), "📶 Wi-Fi")
        self.tabs.addTab(self._reach_page(), "🌐 Reachability")
        self.tabs.addTab(self._tor_page(), "🧅 Tor")
        self.tabs.addTab(self._tunnel_page(), "🚇 Tunnel")
        self.tabs.addTab(self._peers_page(), "⇶ Peers")
        self.tabs.addTab(self._load_page(), "🕸 Peers · load")
        self.tabs.addTab(self._diag_page(), "🩺 Diagnostics")
        self.status = QtWidgets.QLabel("every action here is a single task and is recorded in the ICE .history")
        self.status.setStyleSheet(f"color:{DIM}"); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.tabs.currentChanged.connect(self._on_tab)
        QtCore.QTimer.singleShot(300, self._wifi_scan)
    # ---- plumbing ----
    def _bg(self, work, done):
        if self._spawn: self._spawn(work, done, lambda e: self._say(f"failed: {e}", BAD))
        else: done(work())
    def _say(self, msg, col=DIM):
        self.status.setText(msg); self.status.setStyleSheet(f"color:{col}")
    def _ev(self, **f):
        try:
            from services import history_service as H; H.append("ice-connections", **f)
        except Exception: pass
    def _on_tab(self, i):
        fns = (self._wifi_scan, self._reach_refresh, self._tor_refresh, self._tunnel_refresh, self._peers_refresh, self._load_refresh, self._diag_run)
        if i < len(fns): fns[i]()
    def open_page(self, title_prefix):
        """Show the dialog on the page whose tab text starts with `title_prefix`."""
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i).startswith(title_prefix): self.tabs.setCurrentIndex(i); break
        self.show(); self.raise_(); self.activateWindow()
    @staticmethod
    def _table(cols):
        t = QtWidgets.QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols); t.verticalHeader().setVisible(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive)        # HD3000 rule
        return t
    @staticmethod
    def _fill(t, rows, colors=None):
        t.setUpdatesEnabled(False); t.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                it = QtWidgets.QTableWidgetItem("—" if val is None else str(val))
                if colors and colors[r]: it.setForeground(QtGui.QColor(colors[r]))
                t.setItem(r, c, it)
        t.resizeColumnsToContents(); t.setUpdatesEnabled(True)
    # ================= 📶 Wi-Fi =================
    def _wifi_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        top = QtWidgets.QHBoxLayout()
        self.w_scan = QtWidgets.QPushButton("👁 rescan"); self.w_scan.clicked.connect(lambda: self._wifi_scan(True)); top.addWidget(self.w_scan)
        self.w_note = QtWidgets.QLabel("networks in range — NetworkManager scan list"); self.w_note.setStyleSheet(f"color:{DIM}"); top.addWidget(self.w_note, 1)
        v.addLayout(top)
        self.w_tbl = self._table(["", "SSID", "BSSID", "ch", "signal", "security"]); v.addWidget(self.w_tbl, 2)
        self.w_tbl.itemSelectionChanged.connect(self._wifi_pick)
        row = QtWidgets.QHBoxLayout()
        self.w_ssid = QtWidgets.QLineEdit(); self.w_ssid.setPlaceholderText("SSID (pick above or type a hidden one)"); row.addWidget(self.w_ssid, 2)
        self.w_psk = QtWidgets.QLineEdit(); self.w_psk.setPlaceholderText("passphrase (never logged)"); self.w_psk.setEchoMode(QtWidgets.QLineEdit.Password); row.addWidget(self.w_psk, 2)
        self.w_hidden = QtWidgets.QCheckBox("hidden"); row.addWidget(self.w_hidden)
        b = QtWidgets.QPushButton("🔗 connect"); b.clicked.connect(self._wifi_connect); row.addWidget(b)
        v.addLayout(row)
        hd = QtWidgets.QLabel("saved profiles — the persistence settings netkeep relies on"); hd.setStyleSheet(f"color:{WARN};font-weight:700"); v.addWidget(hd)
        self.p_tbl = self._table(["profile", "SSID", "autoconnect", "priority", "retries", "power-save", "BSSID pin", "last activated"]); v.addWidget(self.p_tbl, 2)
        prow = QtWidgets.QHBoxLayout()
        for label, fn, tip in (("▲ up", lambda: self._profile_act("up"), "nmcli connection up"),
                               ("▼ down", lambda: self._profile_act("down"), "nmcli connection down"),
                               ("♾ retries forever", lambda: self._profile_set(retries=0), "autoconnect-retries 0"),
                               ("⚡ power-save off", lambda: self._profile_set(powersave=2), "802-11-wireless.powersave 2"),
                               ("⬆ priority +10", lambda: self._profile_set(priority=10), "autoconnect-priority 10"),
                               ("📌 pin BSSID", self._profile_pin, "pin the profile to the BSSID currently in use (evil-twin defence)"),
                               ("🗑 forget", lambda: self._profile_act("delete"), "nmcli connection delete")):
            b = QtWidgets.QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); prow.addWidget(b)
        prow.addStretch(1); v.addLayout(prow)
        return w
    def _wifi_scan(self, rescan=False):
        self.w_note.setText("scanning…" if rescan else "reading scan list…")
        def work():
            st = self.N.link_state(); aps = self.L.wifi_survey(st.get("iface"), rescan=rescan)
            profs = [(n, self.N.profile_detail(n)) for n, _a, _r, _p in self.N.wifi_profiles()]
            return st, aps, profs
        def done(res):
            st, aps, profs = res; self._aps = aps
            self._fill(self.w_tbl, [["★" if a["in_use"] else "", a["ssid"] or "<hidden>", a["bssid"], a["chan"], f"{a['signal']}%", a["security"]] for a in aps],
                       [OK if a["in_use"] else (WARN if a["security"] == "open" else None) for a in aps])
            rows, cols = [], []
            for n, d in profs:
                ts = d.get("timestamp"); when = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts))) if ts and ts.isdigit() and int(ts) > 0 else "—"
                ps = {"2": "off", "3": "on", "default": "default (NM: on)", "0": "default"}.get(d.get("powersave", ""), d.get("powersave", "—"))
                rows.append([n, d.get("ssid", "—"), d.get("autoconnect", "—"), d.get("autoconnect-priority", "—"),
                             "∞" if d.get("autoconnect-retries") == "0" else d.get("autoconnect-retries", "—"), ps, d.get("bssid") or "—", when])
                cols.append(OK if n == st.get("conn") else None)
            self._fill(self.p_tbl, rows, cols)
            self.w_note.setText(f"{len(aps)} networks in range · {len(profs)} saved profiles · connected: {st.get('ssid') or '—'} on {st.get('iface') or '—'}")
        self._bg(work, done)
    def _wifi_pick(self):
        r = self.w_tbl.currentRow()
        if r >= 0 and hasattr(self, "_aps") and r < len(self._aps): self.w_ssid.setText(self._aps[r]["ssid"])
    def _wifi_connect(self):
        ssid = self.w_ssid.text().strip()
        if not ssid: self._say("enter or pick an SSID", WARN); return
        psk = self.w_psk.text() or None; hidden = self.w_hidden.isChecked(); self._say(f"connecting to {ssid}…")
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="wifi-connect", ssid=ssid, ok=ok)
            self.w_psk.clear(); QtCore.QTimer.singleShot(2500, self._wifi_scan)
        self._bg(lambda: self.N.wifi_connect(ssid, psk, hidden=hidden), done)
    def _profile_name(self):
        r = self.p_tbl.currentRow()
        return self.p_tbl.item(r, 0).text() if r >= 0 and self.p_tbl.item(r, 0) else None
    def _profile_act(self, what):
        n = self._profile_name()
        if not n: self._say("select a profile", WARN); return
        if what == "delete" and QtWidgets.QMessageBox.question(self, "forget profile", f"Delete the saved profile '{n}'?") != QtWidgets.QMessageBox.Yes: return
        fn = {"up": self.N.profile_up, "down": self.N.profile_down, "delete": self.N.profile_delete}[what]
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action=f"profile-{what}", profile=n, ok=ok)
            QtCore.QTimer.singleShot(2000, self._wifi_scan)
        self._bg(lambda: fn(n), done)
    def _profile_set(self, **kw):
        n = self._profile_name()
        if not n: self._say("select a profile", WARN); return
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="profile-set", profile=n, ok=ok, **kw)
            self._wifi_scan()
        self._bg(lambda: self.N.profile_set(n, **kw), done)
    def _profile_pin(self):
        st = self.N.link_state(); n = self._profile_name() or st.get("conn")
        if not n or not st.get("bssid"): self._say("connect first — the pin uses the BSSID in use", WARN); return
        self._profile_set(bssid=st["bssid"])
    # ================= 🌐 Reachability =================
    def _reach_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        hrow = QtWidgets.QHBoxLayout()
        self.r_head = QtWidgets.QLabel("probing…"); self.r_head.setStyleSheet("font-weight:700"); self.r_head.setWordWrap(True); hrow.addWidget(self.r_head, 1)
        self.consumer = QtWidgets.QCheckBox("🔇 consumer mode — take, don't serve")
        self.consumer.setToolTip("ON: the node stops ACCEPTING inbound — bitcoin.conf listen=0 (Core stops listening after a restart), "
                                 "ufw deny 8333/tcp now, current inbound peers disconnected now. Outbound (the chain) is untouched. "
                                 "OFF: listen=1 + ufw allow 8333/tcp. One pkexec prompt.")
        self.consumer.setStyleSheet(f"color:{WARN};font-weight:700"); self.consumer.clicked.connect(self._consumer_toggle); hrow.addWidget(self.consumer)
        v.addLayout(hrow)
        self.r_tbl = self._table(["path", "state", "what we know", "action"]); v.addWidget(self.r_tbl, 1)
        row = QtWidgets.QHBoxLayout()
        for label, fn, tip in (("↻ refresh", self._reach_refresh, "re-probe every path"),
                               ("🧅 enable Tor onion", lambda: self._reach_act("onion"), "install tor · ControlPort (hashed password) · bitcoin.conf listenonion/torcontrol/onion · restart Core — one pkexec prompt"),
                               ("🧪 onion self-test", self._onion_test, "dial our own .onion through Tor's SOCKS — proves inbound over Tor without outside help"),
                               ("⇄ clearnet self-test", self._clearnet_test, "dial our own public IPv4 (and IPv6) :8333 from a Tor exit — proves the router forward / pinhole from OUTSIDE; Core logs a short inbound from the exit"),
                               ("🌀 enable I2P", lambda: self._reach_act("i2p"), "install i2pd with the SAM bridge · bitcoin.conf i2psam · restart Core"),
                               ("🛡 ufw allow 8333", lambda: self._reach_act("ufw"), "ufw allow 8333/tcp (v4+v6)")):
            b = QtWidgets.QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        note = QtWidgets.QLabel("Inbound = others can dial us. Outbound already carries the chain; inbound makes this node a full participant others can reach. "
                                "IPv4 forward and IPv6 pinhole live in the router UI — the host can only verify them (inbound count). Tor needs no router.")
        note.setWordWrap(True); note.setStyleSheet(f"color:{DIM}"); v.addWidget(note)
        return w
    def _reach_refresh(self):
        self.r_head.setText("probing every path…")
        def done(p):
            nets = " · ".join(f"{k} {'✓' if v else '✗'}" for k, v in (p.get("networks") or {}).items())
            bn = p.get("inbound_by_net"); pub = p.get("public") or {}
            by = (" (" + " · ".join(f"{k} {v}" for k, v in bn.items()) + ")") if bn else ""
            seen = " · ".join(f"{fam} {a}" for fam, pa in pub.items() if pa for a, _n in [pa])
            self.r_head.setText(f"inbound {p['inbound'] if p['inbound'] is not None else '—'}{by} · outbound {p['outbound'] if p['outbound'] is not None else '—'} · "
                                f"reachable nets: {nets or '—'} · seen from outside as: {seen or '—'} · advertised: {', '.join(p['local'][:2]) or '—'}")
            self._fill(self.r_tbl, [[x["name"], x["state"], x["detail"], x["action"]] for x in p["paths"]],
                       [STATE_COL.get(x["state"]) for x in p["paths"]])
        self._bg(self.R.probe, done)
        def cdone(cs):
            self.consumer.blockSignals(True); self.consumer.setChecked(bool(cs.get("on"))); self.consumer.blockSignals(False)
            self.consumer.setText("🔇 consumer mode ON — not serving" + (" (applied)" if cs.get("applied") else " (restart Core to stop listening)") if cs.get("on") else "🔇 consumer mode — take, don't serve")
        self._bg(self.R.consumer_state, cdone)
    def _consumer_toggle(self, on):
        what = "ON — stop accepting inbound (listen=0, ufw deny 8333, disconnect inbound peers)" if on else "OFF — accept inbound again (listen=1, ufw allow 8333)"
        if QtWidgets.QMessageBox.question(self, "consumer mode", f"Switch consumer mode {what}?\n\nOutbound and the chain are untouched. One pkexec prompt.") != QtWidgets.QMessageBox.Yes:
            self.consumer.setChecked(not on); return
        self._say("consumer mode: working — authorize in the pkexec prompt…", WARN)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="consumer-mode", on=on, ok=ok); self._reach_refresh()
        self._bg(lambda: self.R.set_consumer_mode(on), done)
    def _reach_act(self, what):
        label = {"onion": "Tor onion service", "i2p": "I2P", "ufw": "ufw allow 8333/tcp"}[what]
        if what in ("onion", "i2p") and QtWidgets.QMessageBox.question(self, label, f"Enable {label}?\n\nThis installs the package, writes its config, appends to bitcoin.conf and RESTARTS Bitcoin Core (a few minutes offline). One pkexec prompt.") != QtWidgets.QMessageBox.Yes:
            return
        self._say(f"{label}: working — authorize in the pkexec prompt…", WARN)
        fn = {"onion": self.R.enable_onion, "i2p": self.R.enable_i2p, "ufw": self.R.allow_ufw}[what]
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action=f"reach-{what}", ok=ok, detail=msg[:300]); self._reach_refresh()
        self._bg(fn, done)
    def _onion_test(self):
        self._say("dialling our own onion through Tor (up to 25 s)…", WARN)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ " if ok is False else "… ") + msg, OK if ok else BAD if ok is False else WARN); self._ev(action="onion-selftest", ok=ok, detail=msg[:300])
        self._bg(self.R.onion_selftest, done)
    def _clearnet_test(self):
        self._say("dialling our own public address from a Tor exit (IPv4 then IPv6, up to 25 s each)…", WARN)
        def run():
            return [(fam,) + tuple(self.R.clearnet_selftest(fam)) for fam in ("ipv4", "ipv6")]
        def done(res):
            parts = []
            for fam, ok, msg in res:
                parts.append(f"{fam}: {'✓' if ok else '✗' if ok is False else '…'} {msg}")
                self._ev(action="clearnet-selftest", family=fam, ok=ok, detail=msg[:300])
            worst = BAD if any(ok is False for _f, ok, _m in res) else OK if any(ok for _f, ok, _m in res) else WARN
            self._say("  ·  ".join(parts), worst); self._reach_refresh()
        self._bg(run, done)
    # ================= 🧅 Tor =================
    def _tor_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        row = QtWidgets.QHBoxLayout()
        self.tor_sw = QtWidgets.QCheckBox("🧅 Tor ON"); self.tor_sw.setStyleSheet(f"font-weight:700;color:{OK}")
        self.tor_sw.setToolTip("ON: systemctl enable --now tor (and, if the onion service is not configured yet, the full enable: ControlPort · bitcoin.conf · Core restart). "
                               "OFF: systemctl disable --now tor — outbound onion peers drop too; Core's torcontrol simply fails until it is back.")
        self.tor_sw.clicked.connect(self._tor_toggle); row.addWidget(self.tor_sw)
        for label, fn, tip in (("↻ diagnostics", self._tor_refresh, "read Tor's control port: bootstrap · liveness · circuits · traffic · onion · peers"),
                               ("🧪 onion self-test", self._onion_test, "dial our own .onion through Tor's SOCKS"),
                               ("🧅 enable onion service", lambda: self._reach_act("onion"), "full enable when bitcoin.conf has no listenonion/torcontrol yet"),
                               ("📡 publish service onion", self._svc_onion, "publish the WaaS API :8088 (and optionally the Console :8090) as a v3 hidden service — clients reach it with no router; refused while the API has no BANKON_API_TOKEN"),
                               ("🧪 service self-test", self._svc_test, "dial every published service port through tor"),
                               ("🗑 remove service onion", self._svc_remove, "delete the torrc block, keys and address")):
            b = QtWidgets.QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        self.tor_tbl = self._table(["check", "", "detail"]); v.addWidget(self.tor_tbl, 1)
        note = QtWidgets.QLabel("Diagnostics come from Tor's own control port (authenticated with bitcoin.conf's torpassword) and from Core (getnetworkinfo / getpeerinfo). "
                                "Inbound onion peers appear in Core as 127.0.0.1:<port> — Tor's local proxy socket — and are tagged 🧅 on the Net Map.")
        note.setWordWrap(True); note.setStyleSheet(f"color:{DIM}"); v.addWidget(note)
        return w
    def _tor_refresh(self):
        self._say("reading Tor's control port…")
        def done(rows):
            self._fill(self.tor_tbl, [[k, "✓" if ok else "✗" if ok is False else "·", d] for k, ok, d in rows], [OK if ok else BAD if ok is False else DIM for _k, ok, _d in rows])
            svc = next((d for k, _ok, d in rows if k == "tor service"), ""); on = "active" in svc
            self.tor_sw.blockSignals(True); self.tor_sw.setChecked(on); self.tor_sw.blockSignals(False)
            self.tor_sw.setText("🧅 Tor ON" if on else "🧅 Tor OFF"); self.tor_sw.setStyleSheet(f"font-weight:700;color:{OK if on else DIM}")
            bad = [k for k, ok, _d in rows if ok is False]; self._say(("✗ Tor: " + ", ".join(bad)) if bad else "✓ Tor healthy", BAD if bad else OK)
        self._bg(self.R.tor_diagnostics, done)
    def _tor_toggle(self, on):
        if not on and QtWidgets.QMessageBox.question(self, "Tor OFF", "Stop Tor? Outbound onion peers drop and the onion service goes dark until Tor is back.") != QtWidgets.QMessageBox.Yes:
            self.tor_sw.setChecked(True); return
        self._say(f"Tor {'starting' if on else 'stopping'} — authorize in the pkexec prompt…", WARN)
        def work():
            st = self.R.tor_state()
            if on and not (st["conf_listenonion"] and st["conf_torcontrol"]):
                return self.R.enable_onion()
            return self.R.tor_set(on)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="tor-toggle", on=on, ok=ok, detail=msg[:200]); QtCore.QTimer.singleShot(2500, self._tor_refresh)
        self._bg(work, done)
    def _svc_onion(self):
        box = QtWidgets.QMessageBox(self); box.setWindowTitle("service onion"); box.setIcon(QtWidgets.QMessageBox.Question)
        box.setText("Publish BANKON services as a Tor hidden service?\n\nWaaS API :8088 is always included. Clients then use http://<addr>.onion:8088.\nOne pkexec prompt (torrc block + tor reload).")
        cb = QtWidgets.QCheckBox("also the Console :8090 (read-only node diagnostics)"); box.setCheckBox(cb)
        box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
        if box.exec() != QtWidgets.QMessageBox.Yes:
            return
        services = ("waas", "console") if cb.isChecked() else ("waas",)
        self._say("publishing service onion — authorize in the pkexec prompt…", WARN)
        def done(res):
            ok, msg = res
            if not ok and msg.startswith("refused"):
                if QtWidgets.QMessageBox.warning(self, "WaaS API is open", msg + "\n\nPublish anyway? Anyone who learns the address can call the API.",
                                                 QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                    self._bg(lambda: self.R.service_onion_enable(services, force=True), done); return
            self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="service-onion", services=list(services), ok=ok, detail=msg[:300]); self._tor_refresh()
        self._bg(lambda: self.R.service_onion_enable(services), done)
    def _svc_test(self):
        self._say("dialling the service onion through tor…", WARN)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ " if ok is False else "… ") + msg, OK if ok else BAD if ok is False else WARN); self._ev(action="service-onion-selftest", ok=ok, detail=msg[:300])
        self._bg(self.R.service_onion_selftest, done)
    def _svc_remove(self):
        if QtWidgets.QMessageBox.question(self, "remove service onion", "Delete the service onion (torrc block, keys, address)? Clients using it lose access.") != QtWidgets.QMessageBox.Yes:
            return
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="service-onion-remove", ok=ok); self._tor_refresh()
        self._bg(self.R.service_onion_remove, done)
    # ================= 🚇 Tunnel =================
    def _tunnel_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        self.tn_head = QtWidgets.QLabel("—"); self.tn_head.setStyleSheet("font-weight:700"); self.tn_head.setWordWrap(True); v.addWidget(self.tn_head)
        form = QtWidgets.QGridLayout()
        self.tn_ep = QtWidgets.QLineEdit(); self.tn_ep.setPlaceholderText("user@vps.example — an account you hold an ssh KEY for")
        self.tn_sshp = QtWidgets.QSpinBox(); self.tn_sshp.setRange(1, 65535); self.tn_sshp.setValue(22)
        self.tn_rp = QtWidgets.QSpinBox(); self.tn_rp.setRange(1, 65535); self.tn_rp.setValue(8333)
        self.tn_key = QtWidgets.QLineEdit(); self.tn_key.setPlaceholderText("~/.ssh/id_ed25519 (blank = ssh default keys)")
        self.tn_adv = QtWidgets.QCheckBox("advertise — write externalip=<endpoint ip>:<port> so Core announces it (restart Core after)"); self.tn_adv.setChecked(True)
        for r, (lab, wd) in enumerate((("endpoint", self.tn_ep), ("ssh port", self.tn_sshp), ("public port on the endpoint", self.tn_rp), ("identity file", self.tn_key))):
            form.addWidget(QtWidgets.QLabel(lab), r, 0); form.addWidget(wd, r, 1)
        form.addWidget(self.tn_adv, 4, 0, 1, 2); v.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        for label, fn, tip in (("▶ install & start", self._tunnel_setup, "write + enable the systemd USER unit bankon-ice-tunnel.service (ssh -R, Restart=always); no pkexec"),
                               ("🧪 prove from outside", self._tunnel_prove, "a Tor exit dials <endpoint ip>:<port>; a control dial to our own peer decides what a failure means"),
                               ("↻ status", self._tunnel_refresh, "unit state · externalip · inbound via tunnel · last log lines"),
                               ("🔁 restart Core", self._tunnel_core, "so Core advertises (or stops advertising) the endpoint"),
                               ("■ remove", self._tunnel_remove, "stop + disable + delete the unit; comment out externalip")):
            b = QtWidgets.QPushButton(label); b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        self.tn_tbl = self._table(["check", "", "detail"]); v.addWidget(self.tn_tbl, 1)
        note = QtWidgets.QLabel("The endpoint needs: your public key in authorized_keys, and in sshd_config  GatewayPorts clientspecified  (else the port binds on its loopback only), "
                                "plus its firewall open on the public port. Inbound peers then arrive from 127.0.0.1 (the tunnel's local end) — one netgroup to Core. docs/reversetunnel.md")
        note.setWordWrap(True); note.setStyleSheet(f"color:{DIM}"); v.addWidget(note)
        return w
    def _tunnel_refresh(self):
        def done(st):
            cfg = st
            if cfg.get("configured"):
                self.tn_ep.setText(cfg.get("endpoint") or ""); self.tn_rp.setValue(int(cfg.get("remote_port") or 8333))
            unit = st.get("unit")
            self.tn_head.setText(("configured → %s:%s · unit %s" % (st.get("endpoint"), st.get("remote_port"), unit or "missing")) if st.get("configured") else "no tunnel configured")
            self.tn_head.setStyleSheet(f"font-weight:700;color:{OK if unit == 'active' else WARN if unit == 'activating' else BAD if unit else DIM}")
            rows = [("ssh client", st.get("ssh"), "openssh-client present" if st.get("ssh") else "install openssh-client"),
                    ("unit", unit == "active" if unit else None, f"bankon-ice-tunnel.service {unit or 'not installed'}"),
                    ("endpoint", bool(st.get("endpoint_ip")) if st.get("configured") else None, f"{st.get('endpoint') or '—'} → ip {st.get('endpoint_ip') or '—'} · public port {st.get('remote_port') or '—'}"),
                    ("externalip (Core advertises)", bool(st.get("externalip")) if st.get("configured") else None, str(st.get("externalip") or "— (not advertised)")),
                    ("inbound via tunnel", ((st.get("inbound_via") or 0) > 0 if st.get("inbound_via") is not None else None) if st.get("configured") else None, f"{st.get('inbound_via') if st.get('inbound_via') is not None else '—'} peers from 127.0.0.1 not via the onion listener"),
                    ("unit log", None, st.get("log") or "—")]
            self._fill(self.tn_tbl, [[k, "✓" if ok else "✗" if ok is False else "·", d] for k, ok, d in rows], [OK if ok else BAD if ok is False else DIM for _k, ok, _d in rows])
        self._bg(self.R.tunnel_state, done)
    def _tunnel_setup(self):
        ep = self.tn_ep.text().strip()
        if "@" not in ep:
            self._say("endpoint must be user@host", BAD); return
        self._say("writing the unit and starting ssh…", WARN)
        args = (ep, self.tn_rp.value(), self.tn_sshp.value(), self.tn_key.text(), self.tn_adv.isChecked())
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="tunnel-setup", endpoint=ep, port=self.tn_rp.value(), ok=ok, detail=msg[:300]); self._tunnel_refresh()
        self._bg(lambda: self.R.tunnel_setup(*args), done)
    def _tunnel_prove(self):
        self._say("a Tor exit is dialling the endpoint (up to 25 s, plus a control dial)…", WARN)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ " if ok is False else "… ") + msg, OK if ok else BAD if ok is False else WARN); self._ev(action="tunnel-selftest", ok=ok, detail=msg[:300]); self._tunnel_refresh()
        self._bg(self.R.tunnel_selftest, done)
    def _tunnel_core(self):
        if QtWidgets.QMessageBox.question(self, "restart Core", "Restart Bitcoin Core now (a few minutes offline) so it advertises the endpoint?") != QtWidgets.QMessageBox.Yes:
            return
        self._say("restarting Core…", WARN)
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="core-restart", why="tunnel-advertise", ok=ok)
        self._bg(self.R.restart_core, done)
    def _tunnel_remove(self):
        if QtWidgets.QMessageBox.question(self, "remove tunnel", "Stop and remove the tunnel unit and stop advertising the endpoint?") != QtWidgets.QMessageBox.Yes:
            return
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="tunnel-remove", ok=ok, detail=msg[:200]); self._tunnel_refresh()
        self._bg(self.R.tunnel_remove, done)
    # ================= ⇶ Peers =================
    def _peers_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        hd = QtWidgets.QLabel("manual peers — addnode (kept across restarts via bitcoin.conf only if you add them there too)"); hd.setStyleSheet(f"color:{DIM}"); v.addWidget(hd)
        self.pe_tbl = self._table(["peer", "connected", "resolved addresses"]); v.addWidget(self.pe_tbl, 1)
        row = QtWidgets.QHBoxLayout()
        self.pe_addr = QtWidgets.QLineEdit(); self.pe_addr.setPlaceholderText("host:port · ip:port · xyz.onion:8333"); row.addWidget(self.pe_addr, 2)
        for label, mode in (("＋ add", "add"), ("↗ onetry", "onetry"), ("－ remove", "remove")):
            b = QtWidgets.QPushButton(label); b.clicked.connect(lambda _c, m=mode: self._peer_act(m)); row.addWidget(b)
        b = QtWidgets.QPushButton("↻"); b.clicked.connect(self._peers_refresh); row.addWidget(b)
        v.addLayout(row); return w
    def _peers_refresh(self):
        def done(rows):
            self._fill(self.pe_tbl, [[r["addr"], "✓" if r["connected"] else "✗", r["via"] or "—"] for r in rows], [OK if r["connected"] else DIM for r in rows])
        self._bg(self.R.manual_peers, done)
    def _peer_act(self, mode):
        addr = self.pe_addr.text().strip() or (self.pe_tbl.item(self.pe_tbl.currentRow(), 0).text() if self.pe_tbl.currentRow() >= 0 else "")
        if not addr: self._say("enter a peer address", WARN); return
        def done(res):
            ok, msg = res; self._say(("✓ " if ok else "✗ ") + msg, OK if ok else BAD); self._ev(action="addnode", mode=mode, addr=addr, ok=ok); self._peers_refresh()
        self._bg(lambda: self.R.addnode(addr, mode), done)
    # ================= 🕸 Peers · load =================
    PROFILES = (("minimal", "🪶 minimal 8", "8 connections + blocksonly: outbound only, no tx relay (~90 % less bandwidth); blocks still arrive, your own txs still broadcast; fee estimates go stale"),
                ("lean", "🐢 lean 16", "16 connections"), ("default", "⚖ default 64", "64 connections — BANKON's default (Core's own is 125)"),
                ("wide", "🚀 wide 128", "128 connections"), ("max", "🔥 max 256", "256 connections — bounded by ulimit -n; Core trims what the host cannot hold"))
    def _load_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        hd = QtWidgets.QLabel("peer-count dial + the node's MEASURED network use over time, per setting — lowering is applied live "
                              "(excess peers disconnected, inbound first); raising takes a restart. Samples: one per minute into .history.")
        hd.setStyleSheet(f"color:{DIM}"); hd.setWordWrap(True); v.addWidget(hd)
        self.ld_now = _mono(QtWidgets.QLabel("reading…")); self.ld_now.setWordWrap(True); v.addWidget(self.ld_now)
        row = QtWidgets.QHBoxLayout(); self.ld_btns = {}
        for key, label, tip in self.PROFILES:
            b = QtWidgets.QPushButton(label); b.setToolTip(tip); b.setCheckable(True)
            b.clicked.connect(lambda _c, k=key: self._load_set(k)); row.addWidget(b); self.ld_btns[key] = b
        self.ld_spin = QtWidgets.QSpinBox(); self.ld_spin.setRange(1, 512); self.ld_spin.setValue(64); self.ld_spin.setToolTip("custom maxconnections (1–512)")
        row.addWidget(self.ld_spin)
        b = QtWidgets.QPushButton("apply custom"); b.clicked.connect(lambda: self._load_set(str(self.ld_spin.value()))); row.addWidget(b)
        b = QtWidgets.QPushButton("⟲ your own conf"); b.setToolTip("drop the override — bitcoin.conf's own maxconnections (or Core's 125) is live again after a restart")
        b.clicked.connect(lambda: self._load_set(None)); row.addWidget(b)
        self.ld_restart = QtWidgets.QPushButton("↻ restart node to apply"); self.ld_restart.setObjectName("secondary"); self.ld_restart.setVisible(False)
        self.ld_restart.clicked.connect(self._load_restart); row.addWidget(self.ld_restart); row.addStretch(1); v.addLayout(row)
        wr = QtWidgets.QHBoxLayout(); wr.addWidget(QtWidgets.QLabel("window"))
        self.ld_win = QtWidgets.QComboBox()
        from services import netuse as NU
        for lab, hrs in NU.WINDOWS: self.ld_win.addItem(lab, hrs)
        self.ld_win.setCurrentText("24 h"); self.ld_win.currentIndexChanged.connect(lambda _i: self._load_refresh()); wr.addWidget(self.ld_win)
        self.ld_avg = _mono(QtWidgets.QLabel("")); wr.addWidget(self.ld_avg, 1)
        b = QtWidgets.QPushButton("↻"); b.clicked.connect(self._load_refresh); wr.addWidget(b); v.addLayout(wr)
        self.ld_chart = NetUseChart(); v.addWidget(self.ld_chart, 2)
        self.ld_tbl = self._table(["maxconnections", "samples (min)", "avg ▼ in", "avg ▲ out", "avg peers (in / out)", "per peer",
                                   "cost × avg", "peers × avg", "efficiency", "functional ≥ 8"])
        self.ld_tbl.setToolTip("Efficiency from the AVERAGE: the long-run average over every sample = 1.00.\n"
                               "cost × = this setting's bandwidth ÷ the average · peers × = its peers ÷ the average ·\n"
                               "efficiency = peers × ÷ cost × — above 1.00 it buys more peers per byte than the average.")
        self.ld_live = QtWidgets.QLabel("—"); self.ld_live.setWordWrap(True); self.ld_live.setStyleSheet(f"color:{ORANGE};font-weight:600")
        self.ld_tbl.setMaximumHeight(150); v.addWidget(self.ld_tbl, 1); v.addWidget(self.ld_live)
        self.ld_verdict = QtWidgets.QLabel("—"); self.ld_verdict.setWordWrap(True); self.ld_verdict.setStyleSheet(f"color:{BLUE};font-weight:700"); v.addWidget(self.ld_verdict)
        return w
    def _core(self, *args):
        r = subprocess.run([CORE_TOOL, *args], capture_output=True, text=True, timeout=700)
        if r.returncode != 0: raise RuntimeError((r.stderr or r.stdout).strip()[-200:] or f"exit {r.returncode}")
        return json.loads(r.stdout)
    def _load_refresh(self):
        hours = self.ld_win.currentData() or 24
        fr = self._fmt.get("fmt_rate", lambda b: f"{b:.0f} B/s" if b is not None else "—")
        def work():
            from services import netuse as NU
            from services.rpc_service import rpc
            rows = NU.load(hours); sm = NU.summarize(rows); now = NU.setting_now()
            try: ni = rpc("getnetworkinfo", timeout=8) or {}
            except Exception: ni = {}
            try: st = self._core("peers")
            except Exception: st = {}
            return rows, sm, now, ni, st
        def done(res):
            rows, sm, now, ni, st = res
            pe = st.get("peers"); applied = st.get("applied"); pend = st.get("pending_restart")
            prof = (pe or {}).get("profile") if pe else None
            for k, b in self.ld_btns.items(): b.setChecked(k == prof)
            if pe and prof == "custom": self.ld_spin.setValue(int(pe["n"]))
            live = (f"{ni.get('connections')} connected ({ni.get('connections_in')} in / {ni.get('connections_out')} out)"
                    if ni.get("connections") is not None else "node not answering")
            self.ld_now.setText(f"configured maxconnections {now['maxconn']} ← {now['source']}"
                                + (" + blocksonly" if now['blocksonly'] else "")
                                + (f" · running node started with {applied}" if applied is not None else " · running node: its own conf")
                                + f" · live: {live}")
            self.ld_restart.setVisible(bool(pend))
            fr_ = lambda b: fr(int(b)) if b is not None else "—"
            self.ld_avg.setText(f"avg ▼{fr_(sm['avgIn'])} ▲{fr_(sm['avgOut'])} · peak ▼{fr_(sm['peakIn'])} · {sm['samples']} samples"
                                + (f" · avg {sm['avgPeers']:.0f} peers" if sm['avgPeers'] is not None else ""))
            from services import netuse as NU
            marks, last = [], None
            for r in rows:
                if r["maxConn"] != last and r["maxConn"] is not None: marks.append((r["t"], str(r["maxConn"]))); last = r["maxConn"]
            self.ld_chart.feed(NU.series(rows), marks[1:] if marks else [], lambda b: fr(int(b)) if b else "0")
            self._fill(self.ld_tbl, [[b["maxConn"], b["samples"], fr_(b["avgIn"]), fr_(b["avgOut"]),
                                     (f"{b['avgPeers']:.0f} ({b['avgPeersIn']:.0f} / {b['avgPeersOut']:.0f})" if b["avgPeers"] is not None else "—"),
                                     fr_(b["perPeer"]),
                                     f"{b['cost_x']:.2f}" if b.get("cost_x") else "—", f"{b['peers_x']:.2f}" if b.get("peers_x") else "—",
                                     f"{b['efficiency']:.2f}" if b.get("efficiency") else "—",
                                     "✓" if b["functional"] else ("✗" if b["avgPeers"] is not None else "?")] for b in sm["buckets"]],
                       [OK if b["functional"] else DIM for b in sm["buckets"]])
            self.ld_verdict.setText("🕸 " + NU.verdict(sm, now))
            rv = NU.recent_vs_average(rows, 60)
            self.ld_live.setText(("⏱ last hour at maxconnections %s: %s peers · %s total — %s× the average cost for %s× the average peers · efficiency %s (average = 1.00)"
                                  % (rv["maxConn"], f"{rv['peers']:.0f}" if rv["peers"] else "—", fr_(rv["totalBps"]),
                                     f"{rv['cost_x']:.2f}" if rv["cost_x"] else "—", f"{rv['peers_x']:.2f}" if rv["peers_x"] else "—",
                                     f"{rv['efficiency']:.2f}" if rv["efficiency"] else "—")) if rv else "⏱ no recent samples")
        self._bg(work, done)
    def _load_set(self, spec):
        args = ("peers", "default") if spec is None else ("peers", "set", spec)
        self._say(f"applying peers {spec or 'default'}…")
        def done(res):
            trim = res.get("trim"); pend = res.get("pending_restart")
            self._say(("✓ " + (f"peers {res['peers']['n']}" if res.get("peers") else "your own conf")
                       + (f" · {trim}" if trim else "") + (" · ↻ restart to apply the raise" if pend else "")), OK)
            self._ev(action="peers", spec=spec, trim=trim, pending_restart=pend)
            try: from services import netuse as NU; NU._cache["t"] = 0.0
            except Exception: pass
            self._load_refresh()
        self._bg(lambda: self._core(*args), done)
    def _load_restart(self):
        m = QtWidgets.QMessageBox(self); m.setIcon(QtWidgets.QMessageBox.Question); m.setWindowTitle("restart ₿itcoin Core?")
        m.setText("Restart the node now to apply the new maxconnections? Peers reconnect over the next minutes; wallet RPCs pause during the restart.")
        m.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No); m.setDefaultButton(QtWidgets.QMessageBox.No)
        if m.exec() != QtWidgets.QMessageBox.Yes: return
        self._say("restarting the node (systemd)…", WARN)
        def done(res):
            self._say("✓ " + str(res.get("restart")), OK); self._ev(action="peers-restart", result=res.get("restart")); self._load_refresh()
        self._bg(lambda: self._core("restart"), done)
    # ================= 🩺 Diagnostics =================
    def _diag_page(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        row = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("▶ run diagnostics"); b.clicked.connect(self._diag_run); row.addWidget(b)
        b = QtWidgets.QPushButton("📋 copy"); b.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.d_text.toPlainText())); row.addWidget(b)
        b = QtWidgets.QPushButton("🔁 verify (netkeep)"); b.setToolTip("gateway · internet · DNS · Tor SOCKS · (Core P2P in the netkeep panel)"); b.clicked.connect(self._diag_verify); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        self.d_tbl = self._table(["check", "", "detail"]); v.addWidget(self.d_tbl, 1)
        self.d_text = QtWidgets.QPlainTextEdit(); self.d_text.setReadOnly(True); self.d_text.setMaximumHeight(140); _mono(self.d_text); v.addWidget(self.d_text)
        return w
    def _diag_run(self):
        self._say("running diagnostics (ping · ip · getent · iw)…")
        def done(rows):
            self._fill(self.d_tbl, [[k, "✓" if ok else "✗" if ok is False else "?", d] for k, ok, d in rows], [OK if ok else BAD if ok is False else DIM for _k, ok, _d in rows])
            self.d_text.setPlainText(time.strftime("%Y-%m-%d %H:%M:%S ") + "ICE diagnostics\n" + "\n".join(f"{k:10} {'OK ' if ok else 'BAD' if ok is False else 'n/a'}  {d}" for k, ok, d in rows))
            bad = [k for k, ok, _d in rows if ok is False]; self._say(("✗ attention: " + ", ".join(bad)) if bad else "✓ every check passed", BAD if bad else OK)
            self._ev(action="diagnostics", bad=bad)
        self._bg(self.N.diagnostics, done)
    def _diag_verify(self):
        def done(rows):
            self._fill(self.d_tbl, [[k, "✓" if ok else "✗" if ok is False else "n/a", d] for k, ok, d in rows], [OK if ok else BAD if ok is False else DIM for _k, ok, _d in rows])
            self.d_text.setPlainText("\n".join(f"{k:9} {'✓' if ok else '✗' if ok is False else 'n/a'}  {d}" for k, ok, d in rows))
        self._bg(self.N.verify, done)
