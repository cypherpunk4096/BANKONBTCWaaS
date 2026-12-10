"""netuse — network impact over time, correlated with the peer setting (Qt-free).

Reads the per-minute `net` samples BANKON already writes to the ICE `.history` evidence trail
(inBps/outBps from getnettotals deltas, plus peersIn/peersOut/maxConn since 2026-12-05) and
answers three questions for the 🕸 Peers · load page:
  • what is the node's average network use over a window (1 h … 7 d), in and out
  • how did each maxconnections setting behave (samples, avg B/s, avg peers, B/s per peer)
  • which setting looks optimal = the lowest bandwidth that still kept the node functional
    (≥ MIN_FUNCTIONAL_PEERS peers on average), with enough samples to mean something
Every number is a plain average of honest samples; nothing is extrapolated.
"""
import json, os, time
from pathlib import Path

STATE = Path(os.environ.get("BANKON_CORE_STATE", str(Path.home() / ".config" / "bankon" / "core-resources.json")))
CONF = Path(os.environ.get("BITCOIN_CONF", str(Path.home() / ".bitcoin" / "bitcoin.conf")))
CORE_DEFAULT = 125                  # Bitcoin Core's own default maxconnections
MIN_FUNCTIONAL_PEERS = 8            # below this the node is on its outbound floor and can stall
MIN_SAMPLES = 10                    # a bucket needs this many minutes to be judged
WINDOWS = (("1 h", 1), ("6 h", 6), ("24 h", 24), ("7 d", 168))
_cache = {"t": 0.0, "v": None}


def _parse_ts(s):
    try: return time.mktime(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception: return None


def setting_now():
    """The maxconnections the node is *configured* for right now (override → own conf → Core
    default), plus the profile name and whether blocksonly is set. Cached for 30 s."""
    if time.time() - _cache["t"] < 30 and _cache["v"] is not None: return _cache["v"]
    out = dict(maxconn=CORE_DEFAULT, profile=None, blocksonly=False, source="core default", applied=None, pending=False)
    try:
        st = json.loads(STATE.read_text()) if STATE.exists() else {}
    except Exception:
        st = {}
    pe = st.get("peers")
    if pe:
        out.update(maxconn=int(pe["n"]), profile=pe.get("profile"), blocksonly=bool(pe.get("blocksonly")), source="I.C.E. override")
    else:
        try:
            for line in CONF.read_text().splitlines():
                line = line.strip()
                if line.startswith("maxconnections="):
                    out.update(maxconn=int(line.split("=", 1)[1].strip()), source="bitcoin.conf"); break
                if line.startswith("blocksonly=") and line.split("=", 1)[1].strip() == "1": out["blocksonly"] = True
        except Exception:
            pass
    out["applied"] = st.get("applied_peers"); out["pending"] = bool(st.get("pending_restart_peers"))
    _cache.update(t=time.time(), v=out); return out


def load(hours=24):
    """Oldest-first net samples within the window: dicts with t, inBps, outBps, peersIn, peersOut, maxConn."""
    from services import history_service as H
    since = time.time() - hours * 3600
    rows = []
    def _net_records():                               # EVERY segment, net samples only — event floods (dial
        for path in H._files():                       # failures, restart spam) must never crowd the samples out
            try:
                with open(path) as fh:
                    for line in fh:
                        if '"kind":"net"' not in line: continue
                        try: yield json.loads(line)
                        except ValueError: pass
            except OSError: pass
    for r in _net_records():
        if r.get("kind") != "net" or r.get("inBps") is None: continue
        t = _parse_ts(r.get("ts", ""))
        if t is None or t < since: continue
        rows.append(dict(t=t, inBps=int(r["inBps"]), outBps=int(r.get("outBps") or 0),
                         peersIn=r.get("peersIn"), peersOut=r.get("peersOut"), maxConn=r.get("maxConn")))
    rows.sort(key=lambda x: x["t"]); return rows


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return (sum(xs) / len(xs)) if xs else None


def summarize(rows):
    """Overall averages + per-maxConn buckets + the optimal pick (None when not enough evidence)."""
    res = dict(samples=len(rows), avgIn=_avg([r["inBps"] for r in rows]), avgOut=_avg([r["outBps"] for r in rows]),
               peakIn=max((r["inBps"] for r in rows), default=None), peakOut=max((r["outBps"] for r in rows), default=None),
               avgPeers=_avg([(r["peersIn"] or 0) + (r["peersOut"] or 0) for r in rows if r["peersIn"] is not None]),
               buckets=[], optimal=None, span_s=(rows[-1]["t"] - rows[0]["t"]) if len(rows) > 1 else 0)
    by = {}
    for r in rows:
        by.setdefault(r["maxConn"] if r["maxConn"] is not None else "?", []).append(r)
    for k, rs in by.items():
        peers = [(r["peersIn"] or 0) + (r["peersOut"] or 0) for r in rs if r["peersIn"] is not None]
        ai, ao, ap = _avg([r["inBps"] for r in rs]), _avg([r["outBps"] for r in rs]), _avg(peers)
        res["buckets"].append(dict(maxConn=k, samples=len(rs), avgIn=ai, avgOut=ao, avgPeers=ap,
                                   avgPeersIn=_avg([r["peersIn"] for r in rs]), avgPeersOut=_avg([r["peersOut"] for r in rs]),
                                   perPeer=((ai + ao) / ap) if ap else None, functional=(ap is not None and ap >= MIN_FUNCTIONAL_PEERS)))
    # EFFICIENCY FROM THE AVERAGE: the long-run average over every sample is the baseline (1.00).
    # cost× = this setting's total B/s ÷ the average total · peers× = its peers ÷ the average peers ·
    # efficiency = peers× ÷ cost× — above 1.00 the setting buys MORE peers per byte than the average.
    avg_total = (res["avgIn"] or 0) + (res["avgOut"] or 0)
    for b in res["buckets"]:
        tot = (b["avgIn"] or 0) + (b["avgOut"] or 0)
        b["cost_x"] = (tot / avg_total) if avg_total else None
        b["peers_x"] = (b["avgPeers"] / res["avgPeers"]) if (b["avgPeers"] and res["avgPeers"]) else None
        b["efficiency"] = (b["peers_x"] / b["cost_x"]) if (b["peers_x"] and b["cost_x"]) else None
    res["buckets"].sort(key=lambda b: (b["maxConn"] if isinstance(b["maxConn"], int) else 10**6))
    ok = [b for b in res["buckets"] if b["functional"] and b["samples"] >= MIN_SAMPLES and isinstance(b["maxConn"], int)]
    if ok:
        best = min(ok, key=lambda b: (b["avgIn"] or 0) + (b["avgOut"] or 0))
        res["optimal"] = dict(maxConn=best["maxConn"], total=(best["avgIn"] or 0) + (best["avgOut"] or 0), samples=best["samples"],
                              avgPeers=best["avgPeers"], tried=len(ok))
    return res


def series(rows, buckets=180):
    """Down-sample to ≤ `buckets` points of (t, avgIn, avgOut, avgPeers) for a chart."""
    if not rows: return []
    t0, t1 = rows[0]["t"], rows[-1]["t"]
    if t1 <= t0: return [(rows[0]["t"], rows[0]["inBps"], rows[0]["outBps"], (rows[0]["peersIn"] or 0) + (rows[0]["peersOut"] or 0))]
    w = (t1 - t0) / buckets; out = []; cur = []; edge = t0 + w
    def flush():
        if cur:
            out.append((_avg([r["t"] for r in cur]), _avg([r["inBps"] for r in cur]), _avg([r["outBps"] for r in cur]),
                        _avg([(r["peersIn"] or 0) + (r["peersOut"] or 0) for r in cur if r["peersIn"] is not None])))
    for r in rows:
        while r["t"] > edge and cur:
            flush(); cur = []; edge += w
        cur.append(r)
    flush(); return out


def verdict(summary, now=None):
    """One honest sentence for the page."""
    now = now or setting_now()
    n, prof = now["maxconn"], now["profile"]
    if summary["samples"] < MIN_SAMPLES:
        return f"collecting — {summary['samples']} of {MIN_SAMPLES} samples at maxconnections {n}; leave it running to judge this setting"
    o = summary["optimal"]
    if not o:
        tried = [b for b in summary["buckets"] if isinstance(b["maxConn"], int)]
        return f"no setting with ≥ {MIN_SAMPLES} samples kept ≥ {MIN_FUNCTIONAL_PEERS} peers yet ({len(tried)} tried)"
    if o["tried"] < 2:
        return f"only maxconnections {o['maxConn']} measured ({o['samples']} min) — try another profile to compare"
    same = " (the current setting)" if o["maxConn"] == n else f" — current is {n}"
    return f"optimal so far: maxconnections {o['maxConn']}{same}: lowest bandwidth ({o['samples']} min) that still held ≥ {MIN_FUNCTIONAL_PEERS} peers (avg {o['avgPeers']:.0f}) across {o['tried']} settings"


def recent_vs_average(rows, minutes=60):
    """The live line: the last `minutes` of samples against the long-run average (the baseline)."""
    if not rows: return None
    cut = rows[-1]["t"] - minutes * 60
    rec = [r for r in rows if r["t"] >= cut]
    if not rec: return None
    tot = lambda rs: (_avg([r["inBps"] for r in rs]) or 0) + (_avg([r["outBps"] for r in rs]) or 0)
    pe = lambda rs: _avg([(r["peersIn"] or 0) + (r["peersOut"] or 0) for r in rs if r["peersIn"] is not None])
    base_t, base_p, rec_t, rec_p = tot(rows), pe(rows), tot(rec), pe(rec)
    cx = (rec_t / base_t) if base_t else None; px = (rec_p / base_p) if (rec_p and base_p) else None
    return dict(minutes=minutes, samples=len(rec), maxConn=rec[-1]["maxConn"], totalBps=rec_t, peers=rec_p,
                baseTotalBps=base_t, basePeers=base_p, cost_x=cx, peers_x=px,
                efficiency=(px / cx) if (px and cx) else None)
