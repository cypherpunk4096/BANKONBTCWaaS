"""single_conn — the SINGLE-CONNECTION test: one inbound and one outbound peer, measured on their own.

    from services.single_conn import measure; r = measure(seconds=20)      # or: python3 -m services.single_conn

For each of the two connections, over a sampling window (getpeerinfo every 2 s):
  speed     ▼ received and ▲ sent bytes/s from Core's per-peer byte counters (monotonic clock), the busiest message
            types in the window, ping and minimum ping;
  bearing   the great-circle INITIAL BEARING (forward azimuth, degrees from true north) and DISTANCE (km, haversine on
            a 6,371.0088 km mean-radius sphere) from this node to the peer — computed with mpmath at 40 digits.
Every number is reported at 18 decimal places, ROUND_HALF_UP (services.precision's rule). PRECISION ≠ ACCURACY: the
arithmetic is exact to 18 dp, but the endpoints come from GeoLite2, whose own radius (±km, reported) bounds how true
the bearing and distance are; a Tor/I2P peer has no position, so it has no bearing. Read-only RPC; nothing is changed.
"""
import time
from decimal import Decimal, ROUND_HALF_UP

from services.rpc_service import rpc
from services.geoip_service import geolocate

Q18 = Decimal(1).scaleb(-18)
R_KM = "6371.0088"                                     # IUGG mean Earth radius


def d18(x) -> str:
    """Any number → its exact decimal text at 18 dp, ROUND_HALF_UP."""
    if x is None:
        return None
    return format(Decimal(str(x)).quantize(Q18, rounding=ROUND_HALF_UP), "f")     # 'f': 0 → 0.000…, never 0E-18


def bearing_distance(lat1, lon1, lat2, lon2):
    """(initial bearing °, distance km) as 18-dp strings — mpmath at 40 significant digits."""
    import mpmath as mp
    mp.mp.dps = 40
    p1, p2 = mp.radians(mp.mpf(str(lat1))), mp.radians(mp.mpf(str(lat2)))
    dl = mp.radians(mp.mpf(str(lon2)) - mp.mpf(str(lon1)))
    y = mp.sin(dl) * mp.cos(p2)
    x = mp.cos(p1) * mp.sin(p2) - mp.sin(p1) * mp.cos(p2) * mp.cos(dl)
    brg = (mp.degrees(mp.atan2(y, x)) + 360) % 360
    dp = p2 - p1
    a = mp.sin(dp / 2) ** 2 + mp.cos(p1) * mp.cos(p2) * mp.sin(dl / 2) ** 2
    dist = 2 * mp.mpf(R_KM) * mp.asin(mp.sqrt(a))
    return d18(mp.nstr(brg, 38, strip_zeros=False)), d18(mp.nstr(dist, 38, strip_zeros=False))


def _host(addr):
    return (addr or "").rsplit(":", 1)[0].strip("[]")


def my_position(peers, ni):
    """Where this node is: its public local address, else the address its peers say they see (ISP egress)."""
    for a in (ni or {}).get("localaddresses") or []:
        g = geolocate(a.get("address", ""))
        if g:
            return g, "localaddress"
    from collections import Counter
    seen = Counter(_host(p.get("addrlocal")) for p in peers if p.get("addrlocal"))
    for ip, _n in seen.most_common(3):
        g = geolocate(ip)
        if g:
            return g, "addrlocal (ISP egress — approximate)"
    return None, "unknown"


def pick(peers, inbound):
    """The connection to test in one direction: a geolocatable clearnet peer if there is one (so it has a bearing),
    then the lowest ping."""
    c = [p for p in peers if bool(p.get("inbound")) == inbound and p.get("connection_type") != "block-relay-only"]
    c.sort(key=lambda p: (0 if geolocate(_host(p.get("addr"))) else 1, p.get("pingtime") or 9e9))
    return c[0] if c else None


def measure(seconds=20, out_id=None, in_id=None, step=2.0):
    peers = rpc("getpeerinfo", timeout=20) or []
    ni = rpc("getnetworkinfo", timeout=10) or {}
    by_id = {p["id"]: p for p in peers}
    chosen = {"out": by_id.get(out_id) if out_id is not None else pick(peers, False),
              "in": by_id.get(in_id) if in_id is not None else pick(peers, True)}
    me, me_src = my_position(peers, ni)
    first = {k: (p["bytesrecv"], p["bytessent"], dict(p.get("bytesrecv_per_msg", {})), dict(p.get("bytessent_per_msg", {})), time.monotonic())
             for k, p in chosen.items() if p}
    samples = {k: [] for k in first}
    end = time.monotonic() + seconds
    last = {}
    while time.monotonic() < end:
        time.sleep(min(step, max(0.0, end - time.monotonic())))
        now = {p["id"]: p for p in (rpc("getpeerinfo", timeout=20) or [])}
        for k, p in chosen.items():
            if p and p["id"] in now:
                q = now[p["id"]]; last[k] = q
                samples[k].append((q.get("pingtime"), q.get("minping")))
    t_end = time.monotonic()
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "seconds": d18(seconds), "me": None, "connections": {}}
    if me:
        out["me"] = {"lat": d18(me["lat"]), "lon": d18(me["lon"]), "source": me_src, "geoip_radius_km": me.get("acc"),
                     "city": me.get("city"), "country": me.get("country")}
    for k, p in chosen.items():
        if not p:
            out["connections"][k] = {"note": f"no {'inbound' if k == 'in' else 'outbound'} peer to test"}
            continue
        q = last.get(k)
        if q is None:
            out["connections"][k] = {"id": p["id"], "addr": p.get("addr"), "note": "disconnected during the window"}
            continue
        br0, bs0, rm0, sm0, t0 = first[k]
        dt = Decimal(str(t_end - t0))
        drecv, dsent = q["bytesrecv"] - br0, q["bytessent"] - bs0
        msgs = {}
        for m, v in (q.get("bytesrecv_per_msg") or {}).items():
            if v - rm0.get(m, 0): msgs["▼ " + m] = v - rm0.get(m, 0)
        for m, v in (q.get("bytessent_per_msg") or {}).items():
            if v - sm0.get(m, 0): msgs["▲ " + m] = v - sm0.get(m, 0)
        pings = [s[0] for s in samples[k] if s[0]]
        g = geolocate(_host(p.get("addr")))
        rec = {"id": p["id"], "addr": p.get("addr"), "network": p.get("network"), "type": p.get("connection_type"),
               "transport": p.get("transport_protocol_type"), "client": p.get("subver"),
               "connected_s": d18(time.time() - p.get("conntime", time.time())),
               "window_s": d18(dt),
               "recv_bytes": drecv, "sent_bytes": dsent,
               "recv_Bps": d18(Decimal(drecv) / dt) if dt else None, "sent_Bps": d18(Decimal(dsent) / dt) if dt else None,
               "total_Bps": d18(Decimal(drecv + dsent) / dt) if dt else None,
               "ping_ms": d18(Decimal(str(pings[-1])) * 1000) if pings else None,
               "ping_mean_ms": d18(sum(Decimal(str(x)) for x in pings) / len(pings) * 1000) if pings else None,
               "minping_ms": d18(Decimal(str(q.get("minping"))) * 1000) if q.get("minping") else None,
               "top_messages": dict(sorted(msgs.items(), key=lambda kv: -kv[1])[:6])}
        if g and me:
            brg, km = bearing_distance(me["lat"], me["lon"], g["lat"], g["lon"])
            rec.update(bearing_deg=brg, distance_km=km, peer_lat=d18(g["lat"]), peer_lon=d18(g["lon"]),
                       peer_place=f"{g.get('city') or '?'}, {g.get('country') or '?'}", peer_geoip_radius_km=g.get("acc"),
                       accuracy_note=f"computed exactly to 18 dp; true only within the GeoIP radii "
                                     f"(this node ±{me.get('acc') or '?'} km, peer ±{g.get('acc') or '?'} km)")
        else:
            rec["bearing_note"] = "no geographic position (Tor / I2P / unmapped) — no bearing or distance"
        out["connections"][k] = rec
    return out


if __name__ == "__main__":
    import json, sys
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
    print(json.dumps(measure(secs), indent=2, ensure_ascii=False))
