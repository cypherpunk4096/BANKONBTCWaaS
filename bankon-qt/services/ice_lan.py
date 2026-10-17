"""ICE LAN forensics — simplified Kismet + nmap, read by a sober McAfee.

  SURVEY  (Kismet, simplified) — every BSSID in range via NetworkManager's scan list:
          SSID · BSSID · channel · signal · security. Spots the things that matter to a wallet
          host: another BSSID answering for OUR SSID (evil twin / rogue AP — or a legitimate
          mesh; ICE says 'verify', not 'panic'), open networks, and our own AP's identity drift.
  CENSUS  (nmap, simplified) — who is on the LAN: the kernel neighbour table (ARP, free and
          silent) plus an optional `nmap -sn` ping sweep when nmap is installed. A remembered
          baseline (~/.bankon/ice-lan-baseline.json) turns 'a MAC' into 'a NEW MAC since <date>'.
  POSTURE (sober McAfee) — one verdict (SECURE / DEGRADED / BREACHED-RISK) backed by plain,
          specific findings with one-line advice each. No nagging, no pop-ups, nothing phoned
          home; every finding is derivable from the local evidence beside it.

Everything is unprivileged, bounded by timeouts, and never raises into the UI thread.
Nothing here touches wallet keys. Qt-free: drops into the standalone ~/ICE tool unchanged.
"""
import ipaddress, json, os, re, shutil, subprocess, time

BASELINE = os.path.join(os.path.expanduser("~"), ".bankon", "ice-lan-baseline.json")


def _run(cmd, timeout=8):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


def _has(b):
    return shutil.which(b) is not None


# ───────────────────────── SURVEY: Wi-Fi neighbourhood ─────────────────────────
def wifi_survey(iface=None, rescan=False):
    """[{ssid,bssid,chan,signal,security,in_use}] sorted strongest first. rescan=True asks
    NetworkManager for a fresh scan (takes ~3 s and needs no root)."""
    if not _has("nmcli"):
        return []
    cmd = ["nmcli", "-t", "-f", "IN-USE,SSID,BSSID,CHAN,SIGNAL,SECURITY", "device", "wifi", "list"]
    if iface:
        cmd += ["ifname", iface]
    cmd += ["--rescan", "yes" if rescan else "no"]
    r = _run(cmd, timeout=20 if rescan else 8)
    out = []
    for ln in (r.stdout.splitlines() if r else []):
        # BSSID colons are escaped as '\:' — unescape after a careful split
        parts = re.split(r"(?<!\\):", ln)
        if len(parts) < 6:
            continue
        in_use, ssid, bssid, chan, sig, sec = parts[0], parts[1], parts[2], parts[3], parts[4], ":".join(parts[5:])
        try:
            sig = int(sig)
        except ValueError:
            sig = 0
        out.append({"in_use": in_use.strip() == "*", "ssid": ssid.replace("\\:", ":"), "bssid": bssid.replace("\\:", ":").upper(),
                    "chan": chan, "signal": sig, "security": sec.replace("\\:", ":") or "open"})
    out.sort(key=lambda a: -a["signal"])
    return out


def survey_findings(aps, our_ssid=None, our_bssid=None):
    """Kismet-style observations, sober: (level, text, advice). level ∈ info|warn|alert."""
    f = []
    if not aps:
        return f
    our_ssid = our_ssid or next((a["ssid"] for a in aps if a["in_use"]), None)
    our_bssid = (our_bssid or next((a["bssid"] for a in aps if a["in_use"]), None) or "").upper()
    if our_ssid:
        twins = [a for a in aps if a["ssid"] == our_ssid and a["bssid"] != our_bssid]
        ours = next((a for a in aps if a["bssid"] == our_bssid), None)
        for t in twins:
            same_sec = ours and t["security"] == ours["security"]
            oui_same = ours and t["bssid"][:8] == ours["bssid"][:8]
            if t["security"] == "open" and ours and ours["security"] != "open":
                f.append(("alert", f"OPEN network advertising our SSID '{our_ssid}' at {t['bssid']} ({t['signal']}%)",
                          "classic evil-twin shape — never join it; keep the profile pinned to the real BSSID"))
            elif oui_same and same_sec:
                f.append(("info", f"second BSSID {t['bssid']} for '{our_ssid}' (same vendor prefix, same security, ch {t['chan']}, {t['signal']}%)",
                          "looks like a mesh/band-steering sibling of our AP — roaming between them explains some drops"))
            else:
                f.append(("warn", f"another AP answers for '{our_ssid}': {t['bssid']} ch {t['chan']} {t['security']} {t['signal']}%",
                          "verify with the router admin page; if unknown, treat as rogue and pin the BSSID"))
        if ours and ours["security"] == "open":
            f.append(("alert", f"our own link '{our_ssid}' is OPEN (no encryption)", "every LAN frame is readable — AIRGAP before any key operation"))
        if ours and "WEP" in ours["security"]:
            f.append(("alert", f"our link uses WEP", "WEP is broken — treat the LAN as hostile"))
    open_aps = [a for a in aps if a["security"] == "open" and a["ssid"] != our_ssid and a["ssid"]]
    if open_aps:
        f.append(("info", f"{len(open_aps)} open network(s) in range (strongest: '{open_aps[0]['ssid']}' {open_aps[0]['signal']}%)",
                  "ignore; autoconnect to open networks stays off"))
    hidden = sum(1 for a in aps if not a["ssid"])
    if hidden:
        f.append(("info", f"{hidden} hidden-SSID beacon(s) in range", "normal in dense areas"))
    if our_ssid and ours and ours["signal"] < 35:
        f.append(("warn", f"our signal is weak ({ours['signal']}%)", "low ACK is a top drop cause — move the AP/host or pick the stronger band"))
    return f


# ───────────────────────── CENSUS: who is on the LAN ─────────────────────────
def our_subnet(iface):
    r = _run(["ip", "-4", "-o", "addr", "show", iface]) if iface else None
    if r:
        m = re.search(r"inet (\S+)", r.stdout)
        if m:
            try:
                return str(ipaddress.ip_interface(m.group(1)).network)
            except ValueError:
                pass
    return None


def neighbours(iface=None):
    """Kernel ARP/NDP table: [{ip, mac, state, iface}] — free, silent, no packets sent."""
    r = _run(["ip", "-4", "neigh", "show"] + (["dev", iface] if iface else []))
    out = []
    for ln in (r.stdout.splitlines() if r else []):
        p = ln.split()
        if not p:
            continue
        d = {"ip": p[0], "mac": None, "state": p[-1], "iface": iface}
        if "lladdr" in p:
            d["mac"] = p[p.index("lladdr") + 1].upper()
        if "dev" in p and not iface:
            d["iface"] = p[p.index("dev") + 1]
        if d["state"] not in ("FAILED", "INCOMPLETE"):
            out.append(d)
    return out


def nmap_available():
    return _has("nmap")


def ping_sweep(subnet, timeout=45):
    """nmap -sn (host discovery only, unprivileged = ICMP/TCP-ACK pings). Returns [{ip, host}]
    or None when nmap is absent. Loud on the wire — only on explicit click, never on a timer."""
    if not subnet or not nmap_available():
        return None
    r = _run(["nmap", "-sn", "-n", "--max-retries", "1", "-T4", subnet], timeout=timeout)
    out, cur = [], None
    for ln in (r.stdout.splitlines() if r else []):
        m = re.match(r"Nmap scan report for (\S+)(?: \((\S+)\))?", ln)
        if m:
            ip = m.group(2) or m.group(1); host = m.group(1) if m.group(2) else ""
            cur = {"ip": ip, "host": host}; out.append(cur)
    return out


def load_baseline():
    try:
        with open(BASELINE) as fh:
            return json.load(fh)
    except Exception:
        return {"macs": {}, "since": None}


def update_baseline(neigh):
    """Remember every MAC ever seen with first/last-seen; returns the NEW ones this call."""
    b = load_baseline(); now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    b.setdefault("macs", {})
    first_census = not b.get("since")
    if first_census:
        b["since"] = now
    new = []
    for n in neigh:
        if not n.get("mac"):
            continue
        rec = b["macs"].get(n["mac"])
        if rec is None:
            b["macs"][n["mac"]] = {"first": now, "last": now, "ip": n["ip"]}
            if not first_census:           # not the very first census — a genuinely new device
                new.append(n)
        else:
            rec["last"] = now; rec["ip"] = n["ip"]
    try:
        os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
        with open(BASELINE, "w") as fh:
            json.dump(b, fh)
    except OSError:
        pass
    return new


# ───────────────────────── EXPOSURE: what the LAN can reach on this host ─────────────────────────
def listeners():
    """[(proto, local_addr, port, process)] TCP listeners — the host's attack surface as seen
    from the LAN. ss is unprivileged; process names need root, so may be blank."""
    r = _run(["ss", "-ltnHp"])
    out = []
    for ln in (r.stdout.splitlines() if r else []):
        p = ln.split()
        if len(p) < 4:
            continue
        addr = p[3]; host, _, port = addr.rpartition(":")
        proc = ""
        m = re.search(r'users:\(\("([^"]+)"', ln)
        if m:
            proc = m.group(1)
        try:
            out.append(("tcp", host, int(port), proc))
        except ValueError:
            pass
    return out


def exposure_findings(lst, our_ip=None):
    f = []
    wide = {}
    for _t, h, p, pr in lst:                      # one row per PORT (v4 + v6 wildcards collapse)
        if h in ("0.0.0.0", "*", "::", "[::]") or (our_ip and h == our_ip):
            wide.setdefault(p, (h, p, pr))
    for h, p, pr in sorted(wide.values(), key=lambda x: x[1]):
        who = f" ({pr})" if pr else ""
        if p == 8333:
            f.append(("info", f"₿itcoin P2P :8333 listens on all interfaces{who}", "expected for a listening node; ufw can scope it to the WAN side only"))
        elif p in (8332, 18332, 28332, 28333):
            f.append(("alert", f"RPC/ZMQ port :{p} reachable from the LAN{who}", "bind RPC/ZMQ to 127.0.0.1 — the LAN must never see them"))
        elif p in (8090, 8080, 3000, 5173, 8000):
            f.append(("warn", f"console/web port :{p} reachable from the LAN{who}", "bind to 127.0.0.1 or firewall it; the Console is a local tool"))
        elif p == 22:
            f.append(("info", f"SSH :22 reachable from the LAN{who}", "keys-only, or ufw-limit it"))
        else:
            f.append(("info", f"port :{p} reachable from the LAN{who}", "know what it is or close it"))
    return f


# ───────────────────────── POSTURE: the sober verdict ─────────────────────────
def posture(link=None, aps=None, neigh=None, new_macs=None, drops24=None, listeners_=None):
    """→ (level, findings[(level,text,advice)]) · level ∈ SECURE | DEGRADED | RISK."""
    f = []
    link = link or {}
    if link.get("hardgate"):
        f.append(("info", "Wi-Fi HARD GATE is down — driver unloaded, no RF path exists", "strongest posture for key operations"))
    elif link.get("airgap"):
        f.append(("info", "AIRGAP engaged (rfkill) — radios soft-blocked", "a driver could still lift a soft block; use the HARD GATE for signing"))
    else:
        if link.get("powersave") == "on":
            f.append(("warn", "Wi-Fi power-save is ON (iwlwifi/NetworkManager default)", "the #1 cause of 'inactivity timeout' drops — turn it off in ICE netkeep"))
        if link.get("gw_ok") is False:
            f.append(("warn", "gateway does not answer ping", "link may be up but the LAN is not — netkeep will re-dial"))
    f += survey_findings(aps or [], link.get("ssid"), link.get("bssid"))
    for n in (new_macs or []):
        f.append(("warn", f"NEW device on the LAN: {n['ip']} {n.get('mac') or ''}", "identify it (router admin / nmap -sn); unknown hosts share your broadcast domain"))
    if drops24:
        codes = {}
        for _t, _b, c, txt in drops24:
            codes[txt.split(" · ")[0]] = codes.get(txt.split(" · ")[0], 0) + 1
        top = sorted(codes.items(), key=lambda x: -x[1])[:3]
        lvl = "warn" if len(drops24) >= 3 else "info"
        f.append((lvl, f"{len(drops24)} Wi-Fi disconnect(s) in the window — " + ", ".join(f"{k} ×{v}" for k, v in top),
                  "deauth storms (reason 1/6/7 repeating) are an attack shape; inactivity/low-ACK are power/range"))
    f += exposure_findings(listeners_ or [], (link.get("ip") or "").split("/")[0] or None)
    worst = "SECURE"
    if any(l == "warn" for l, _t, _a in f):
        worst = "DEGRADED"
    if any(l == "alert" for l, _t, _a in f):
        worst = "RISK"
    return worst, f
