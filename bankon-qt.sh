#!/usr/bin/env bash
# bankon-qt.sh — launch the ₿ANKON Qt diagnostics UI.
# Handles the one-time PySide6 install and forces SOFTWARE rendering, because
# this machine's Intel HD 3000 + Mesa black-screens Qt's GL path (the reason we
# moved the node itself off bitcoin-qt to headless bitcoind).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/bitcoin-31.0/bin:$PATH"
# Operator config (rage handoff target, BANKON_CONSOLE_URL, …) — auto-exported.
[ -f "$HERE/bankon.env" ] && { set -a; . "$HERE/bankon.env"; set +a; }

if ! python3 -c "import PySide6" >/dev/null 2>&1; then
  echo "PySide6 not found — installing (one-time, ~150 MB)…"
  python3 -m pip install --user pyside6 || { echo "pip install failed. Install manually: pip install --user pyside6"; exit 1; }
fi
# recommended modules — non-fatal: each one degrades honestly when missing (bankon-qt/requirements.txt)
if ! python3 -c "import numpy, PIL, maxminddb, zmq, psutil, mpmath" >/dev/null 2>&1; then
  echo "installing recommended Qt modules (one-time; optional)…"
  python3 -m pip install --user -r "$(dirname "$0")/bankon-qt/requirements.txt" >/dev/null 2>&1 || echo "  some optional modules not installed — the app still runs"
fi

# Software rendering — the fix for the HD 3000 black-screen.
# IMPORTANT: QT_OPENGL=software ALONE works and loads fast. Do NOT add
# LIBGL_ALWAYS_SOFTWARE=1 or QT_XCB_FORCE_SOFTWARE_OPENGL=1 — on this HD 3000 they
# force a GL path that hangs and the window never appears (verified June 2026).
export QT_OPENGL=software
# Not on a terminal (desktop icon, launcher, a script)? → the ₿ANKON log the launcher shows: bankon-qt/bankon.log.
# Appended with a start header; bounded (over 5 MB it keeps the newest 1 MB) — a log never grows without end.
if [ ! -t 1 ]; then
  LOGF="$HERE/bankon-qt/bankon.log"
  if [ -f "$LOGF" ] && [ "$(stat -c %s "$LOGF" 2>/dev/null || echo 0)" -gt 5242880 ]; then
    tail -c 1048576 "$LOGF" > "$LOGF.tmp" 2>/dev/null && mv -f "$LOGF.tmp" "$LOGF"
  fi
  { echo; echo "▶ ₿ANKON started $(date '+%Y-%m-%d %H:%M:%S %Z') — pid $$ · software rendering"; } >> "$LOGF"
  exec >> "$LOGF" 2>&1
fi
exec python3 -u "$HERE/bankon-qt/bankon_qt.py" "$@"
