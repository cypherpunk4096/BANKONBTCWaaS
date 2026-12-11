"""Whole-network view from a SINGLE Bitcoin Core instance — no external API.

bitnodes.io is a `getaddr` crawler that gossips the reachable network; our own node
already accumulates exactly that in its addrman, exposed by `getnodeaddresses`. So we
render the whole known network self-sourced from one node (the bitnodes.io service is
unreliable/down, and this needs no third party). Each address is geolocated locally with
GeoLite2. Edges are NOT exposed by Bitcoin Core, so peer arcs (drawn elsewhere) are the
*connected* peers only — the broader set here is "known", not "connected" (disclosed).
"""
import time

from services.rpc_service import rpc
from services.geoip_service import geolocate, asn as asn_lookup

_cache = {"ts": 0, "nodes": [], "census": {}}
TTL = 180   # getnodeaddresses is moderately heavy; cache ~3 min


def known_nodes(limit=5000, max_age=TTL):
    """[{ip,lat,lon,iso,country,asn,org,net}] from the node's addrman. Cached; stale on error."""
    now = time.time()
    if _cache["nodes"] and now - _cache["ts"] < max_age:
        return _cache["nodes"]
    try:
        addrs = rpc("getnodeaddresses", [limit], timeout=20)
    except Exception:
        return _cache["nodes"]   # serve last-known on failure (node busy during IBD)
    # Bitnodes discipline (export.py / crawl.py / resolve.py, MIT © Addy Yeow): de-duplicate by address-port,
    # COUNT every node by network (Tor/I2P/CJDNS too — Bitnodes keeps .onion as org "Tor network"), and round the
    # GeoIP position to 4 dp (GEO_PREC). Only nodes with a GeoIP position can be plotted; the census counts them all.
    out, seen, by_net, unlocated = [], set(), {}, 0
    for a in addrs or []:
        net = a.get("network") or "?"
        key = f"{a.get('address')}-{a.get('port')}"
        if key in seen: continue
        seen.add(key); by_net[net] = by_net.get(net, 0) + 1
        if net in ("onion", "i2p", "cjdns"):   # no geolocation for these — counted, not plotted
            unlocated += 1; continue
        ip = a.get("address", "")
        g = geolocate(ip)
        if not g:
            unlocated += 1; continue
        an = asn_lookup(ip) or {}
        out.append({"ip": ip, "lat": round(g["lat"], 4), "lon": round(g["lon"], 4), "iso": g["iso"],
                    "country": g["country"], "asn": an.get("asn"), "org": an.get("org"), "net": net})
    if out:
        _cache.update(ts=now, nodes=out, census={"total": len(seen), "by_net": by_net, "located": len(out), "unlocated": unlocated})
    return out


def network_census():
    """Bitnodes-style breakdown of the last allnodes sample: total · by network · located · without a position."""
    return dict(_cache.get("census") or {})


def network_asof():
    return _cache["ts"]
