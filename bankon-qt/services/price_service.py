"""₿TC price via the CoinGecko FREE public API — strictly OPT-IN (the 🪙 toggle).

Free tier, no API key. Everything the free tier offers for one coin is here, as the chart
desk's chooser options:
    /simple/price                       spot (+ last_updated_at)
    /coins/bitcoin/market_chart         prices · market_caps · total_volumes (24 h rolling)
                                        days 1 → 5-min points · 2–90 → hourly · >90 → daily
    /coins/bitcoin/ohlc                 candles: days 1|7|14|30|90|180|365|max
                                        (30-min candles ≤2 d · 4 h ≤30 d · 4 d beyond)
    /simple/supported_vs_currencies     every quote currency (usd, eur, btc, sats, xau, …)
Cadence is casual — every answer is cached for an hour per request — far inside the free
tier's rate limit. Nothing in this module runs unless the participant enables the toggle,
and nothing but these GETs ever touches the network. Public data only; never a key.
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.coingecko.com/api/v3"
_HDRS = {"User-Agent": "BANKON-tools (local diagnostics; opt-in hourly price ticker)",
         "Accept": "application/json"}


class RateLimited(Exception):
    """CoinGecko answered 429 — the free tier's per-minute budget is spent; back off, never retry hot."""


_BACKOFF_UNTIL = 0.0


def _get(url, timeout=15):
    global _BACKOFF_UNTIL
    if time.time() < _BACKOFF_UNTIL:
        raise RateLimited(f"rate-limited — retry in {int(_BACKOFF_UNTIL - time.time())} s")
    req = urllib.request.Request(url, headers=_HDRS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(1 << 20).decode())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            _BACKOFF_UNTIL = time.time() + 75          # the public tier resets per minute
            raise RateLimited("rate-limited (HTTP 429) — retry in 75 s") from None
        raise


def spot_usd():
    """Current BTC/USD spot → {"usd": float, "at": epoch_s}."""
    d = _get(f"{API}/simple/price?ids=bitcoin&vs_currencies=usd&include_last_updated_at=true")
    b = d.get("bitcoin") or {}
    return {"usd": b.get("usd"), "at": b.get("last_updated_at") or int(time.time())}


def hourly_usd(days=1):
    """Backfill: [(epoch_s snapped ON THE HOUR, usd)] ascending. days=1 gives the free
    tier's 5-minutely series; the first sample at/after each hour boundary IS the
    on-the-hour price (≤5 min skew, marked approximate by the caller)."""
    d = _get(f"{API}/coins/bitcoin/market_chart?vs_currency=usd&days={days}")
    out, seen = [], set()
    for ms, px in d.get("prices") or []:
        hr = int(ms // 1000 // 3600) * 3600
        if hr not in seen:
            seen.add(hr)
            out.append((hr, float(px)))
    return out


# ── the chooser's option space (the free tier, nothing more) ────────────────────────────────
DAYS = (1, 7, 14, 30, 90, 180, 365, "max")                 # market_chart + ohlc spans
SERIES = ("prices", "total_volumes", "market_caps")        # market_chart arrays
DEFAULT_VS = ("usd", "eur", "gbp", "jpy", "cad", "aud", "chf", "cny", "inr", "brl",
              "btc", "sats", "eth", "xau", "xag")            # shown first; the full list is fetched lazily
_CACHE = {}
_TTL = 3600.0
# answers are also cached ON DISK (public data) so every ₿ANKON process — the app, a second globe,
# a test run — shares one hourly fetch instead of each spending the free tier's budget
_DISK = Path(os.environ.get("BANKON_HISTORY_DIR", str(Path.home() / ".bankon"))) / ".pricecache.json"


def _disk_load():
    try: return json.loads(_DISK.read_text())
    except Exception: return {}


def _disk_save(d):
    try:
        _DISK.parent.mkdir(parents=True, exist_ok=True)
        tmp = _DISK.with_suffix(".tmp"); tmp.write_text(json.dumps(d)); os.replace(tmp, _DISK)
    except Exception: pass


def _cached(key, fn):
    now = time.time(); hit = _CACHE.get(key)
    if hit and now - hit[0] < _TTL: return hit[1]
    k = "|".join(map(str, key)); d = _disk_load(); dh = d.get(k)
    if dh and now - dh[0] < _TTL:
        _CACHE[key] = (dh[0], dh[1]); return dh[1]
    v = fn(); _CACHE[key] = (now, v)
    d[k] = (now, v); _disk_save({kk: vv for kk, vv in d.items() if now - vv[0] < 2 * _TTL})
    return v


def market_chart(days=30, vs="usd"):
    """{"prices": [(t, v)], "total_volumes": [(t, v)], "market_caps": [(t, v)]} ascending, raw
    free-tier granularity (5-min / hourly / daily by span). Cached one hour per (days, vs)."""
    def fetch():
        d = _get(f"{API}/coins/bitcoin/market_chart?vs_currency={vs}&days={days}", timeout=25)
        return {k: [(int(ms // 1000), float(v)) for ms, v in (d.get(k) or [])] for k in SERIES}
    return _cached(("mc", str(days), vs), fetch)


def ohlc(days=30, vs="usd"):
    """Candles [(t, open, high, low, close)] ascending. Cached one hour per (days, vs)."""
    def fetch():
        d = _get(f"{API}/coins/bitcoin/ohlc?vs_currency={vs}&days={days}", timeout=25)
        return [(int(r[0] // 1000), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in (d or []) if len(r) >= 5]
    return _cached(("ohlc", str(days), vs), fetch)


def supported_vs_currencies():
    """Every quote currency the free tier knows (sorted), the defaults first."""
    def fetch():
        lst = sorted(str(x) for x in (_get(f"{API}/simple/supported_vs_currencies") or []))
        return list(DEFAULT_VS) + [c for c in lst if c not in DEFAULT_VS]
    return _cached(("vs",), fetch)
