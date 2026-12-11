# Getting Started

## Prerequisites
- A running **Bitcoin Core** node (v31) with RPC enabled (cookie auth in `~/.bitcoin/.cookie`).
- **Node.js** (v22+) and npm — used by the WaaS API and Console.
- Don't have Bitcoin Core? `bankon install-core` fetches v31, verifies SHA256SUMS, and installs it.

## 1. Bring BANKON up
```bash
~/bankon-tools/bankon up
```
This detects the running node, installs npm deps on first run, and starts:
- **WaaS** — http://127.0.0.1:8088 (create/manage wallets)
- **Console** — http://127.0.0.1:8090 (read-only diagnostics)

## 2. Check health
```bash
~/bankon-tools/bankon status     # node sync %, peers, services up?
~/bankon-tools/bankon doctor     # bitcoind/node/npm/RPC/cookie checks
```

## 3. Create your first wallet
Open http://127.0.0.1:8088, click **Use BTC Standard defaults**, then **Generate**.
- Write down the recovery phrase (the only copy — BANKON can't recover it).
- Click **Register watch-only with BANKON** — the node now tracks it.
- See [wallets.md](wallets.md) for receiving, signing, and sending.

## One-click Bitcoin Core install
```bash
~/bankon-tools/bankon install-core
# downloads bitcoin-31.0, verifies SHA256SUMS, extracts to ~/bitcoin-31.0,
# writes a default ~/.bitcoin/bitcoin.conf. Then:  bitcoind  &&  bankon up
```

## Other entry points
```bash
~/bankon-tools/bankon qt          # native Qt diagnostics UI (auto-installs PySide6)
~/bankon-tools/bankon stop        # stop BANKON services (node keeps running)
```

## Run as background services (optional)
```bash
~/bankon-tools/systemd/install-units.sh    # user systemd units; see operations.md
```

### Qt app — Python requirements
`bankon-qt/requirements.txt`: **PySide6** is required; **numpy · Pillow · maxminddb · pyzmq · psutil · mpmath** are
recommended (each degrades honestly when missing: vector globe, no GeoIP, polling instead of ZMQ push, no psutil
cross-check, standard-precision geodesy). `./bankon.sh` installs them (apt first on Debian/Ubuntu, `pip --user` for
the rest) and `./bankon-qt.sh` installs any still missing on first run.

### The launcher and the console, together (2026-12-11)
- **⚓ DOCK** parks the launcher on the console's footer and **stays docked**: it follows the console as you move or
  resize it. Click **⚓ DOCKED** or drag the launcher away to undock; closing the console undocks. The choice is
  remembered — after START or 📞 CALL it re-docks when the console window appears. Hold DOCK = console behind.
- **📜 ₿ANKON logs** show `bankon-qt/bankon.log` live, and the header says how long ago it was written.
- **🔆 ↔ 🌑 slider** — brightness to blackness: toward black the log panels dim and turn transparent; starts at 100 %.
  **🖥 + console** applies it to the ₿ANKON console window too (window opacity, never below 40 %); off restores it.
- **Right-click menus** in the log panels are dark with light text (they were white on white).
- Only one launcher and one console run at a time; a second launch raises the first.
- **Double-click the launcher's title** ("₿ANKON ₿TC — the wallet you can ₿ANKON"): small mode, docked on the
  console's footer, plus a card of these directions · double-click again: undock.
- **Drag and drop to dock:** drag the launcher to a console edge and let go — the closest edge wins: **footer** (inside
  the bottom strip) · **under** (below the console, at least its full width — widen it past the console to the screen
  edge; its height fits the room left) · **left** · **right** · **top**. Docked, it follows every move and resize of
  the console. The mode is remembered.
- **⇲ corner grip** (bottom-right): pull diagonally — width and height together; under-dock keeps your size.
