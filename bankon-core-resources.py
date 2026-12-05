#!/usr/bin/env python3
"""bankon-core-resources — ONE dial for how much of this machine ₿itcoin Core may use.

    level 0 ⏸ pause · 1 🐢 quiet · 2 ⚖ balanced · 3 🚀 normal · 4 🔥 full (= your own bitcoin.conf)

Used by the launcher slider, by I.C.E. (autonomous thermal backoff) and from the CLI:

    bankon-core-resources.py get                 → JSON state
    bankon-core-resources.py set N [--live-only] [--restart]
    bankon-core-resources.py enable-cgroup       (root) delegate the cpu/io controllers to the user
                                                 slice so CPUQuota works live; persists via a drop-in
    bankon-core-resources.py peers               → peer profile state (I.C.E. 🕸 Peers · load)
    bankon-core-resources.py peers set <N|minimal|lean|default|wide|max> [--blocksonly] [--restart]
    bankon-core-resources.py peers default       drop the peer override (your own maxconnections)

PEER profiles (maxconnections, independent of the dial level — the override wins over the level):
  🪶 minimal 8 + blocksonly   hyper-efficient: 8 outbound, no inbound, no tx relay (~90 % less
                              bandwidth); blocks still arrive and your own txs still broadcast
  🐢 lean 16 · ⚖ default 64 · 🚀 wide 128 · 🔥 max 256 (bounded by `ulimit -n`; Core trims)
  Lowering is applied LIVE by disconnecting the excess (inbound first); raising needs a restart.

LIVE levers — apply instantly to the running bitcoind, no restart, no root:
  • CPU affinity (taskset)   how many cores bitcoind's threads may run on
  • CPUQuota                 systemd cgroup cap, when the cpu controller is delegated (enable-cgroup)
  • network pause (level 0)  `setnetworkactive false` — best effort, the RPC may be choked
CONF levers — a managed block in bitcoin.conf, applied on the NEXT restart (--restart does it now):
  dbcache · par · maxconnections · maxmempool · maxuploadtarget · rpcthreads · rpcworkqueue
  plus MemoryHigh on the systemd unit, sized to that dbcache.
Level 4 restores the values bitcoin.conf had before this tool first touched it (kept in the state
file), so "full" always means *your* configuration, not ours.
"""
import json, os, pwd, re, subprocess, sys, time

UNIT = "bitcoind.service"
NPROC = os.cpu_count() or 4
NAMES = {0: "pause", 1: "quiet", 2: "balanced", 3: "normal", 4: "full"}
ICONS = {0: "⏸", 1: "🐢", 2: "⚖", 3: "🚀", 4: "🔥"}
# fraction of cores · CPUQuota % · MemoryHigh · conf levers (None = your original value)
LEVELS = {
    0: dict(cores=0.25, quota=25,   mem="900M", conf=dict(dbcache=300,  par=1, maxconnections=8,   maxmempool=50,  maxuploadtarget=20,  rpcthreads=4,  rpcworkqueue=64)),
    1: dict(cores=0.25, quota=40,   mem="1200M", conf=dict(dbcache=450,  par=1, maxconnections=16,  maxmempool=100, maxuploadtarget=200, rpcthreads=4,  rpcworkqueue=64)),
    2: dict(cores=0.5,  quota=60,   mem="2G",    conf=dict(dbcache=1024, par=2, maxconnections=40,  maxmempool=300, maxuploadtarget=0,   rpcthreads=8,  rpcworkqueue=128)),
    3: dict(cores=0.75, quota=85,   mem="3500M", conf=dict(dbcache=2048, par=3, maxconnections=80,  maxmempool=300, maxuploadtarget=0,   rpcthreads=16, rpcworkqueue=256)),
    4: dict(cores=1.0,  quota=None, mem=None,    conf=None),
}
MANAGED = ("dbcache", "par", "maxconnections", "maxmempool", "maxuploadtarget", "rpcthreads", "rpcworkqueue", "blocksonly")
PEERS = {   # profile → conf keys; "default" is BANKON's default (Core's own is 125)
    "minimal": dict(maxconnections=8, blocksonly=1, maxuploadtarget=50),
    "lean":    dict(maxconnections=16),
    "default": dict(maxconnections=64),
    "wide":    dict(maxconnections=128),
    "max":     dict(maxconnections=256),
}
PEER_ICONS = {"minimal": "🪶", "lean": "🐢", "default": "⚖", "wide": "🚀", "max": "🔥", "custom": "⚙"}
BEGIN, END = "# >>> bankon-core-resources", "# <<< bankon-core-resources"


# ── who is the node's user? (I.C.E. runs this as root) ─────────────────────────────────────────
def _user():
    if os.geteuid() != 0:
        return pwd.getpwuid(os.getuid())
    for pid in _pids():
        try: return pwd.getpwuid(os.stat(f"/proc/{pid}").st_uid)
        except OSError: pass
    name = os.environ.get("SUDO_USER") or os.environ.get("PKEXEC_UID")
    if name:
        try: return pwd.getpwuid(int(name)) if name.isdigit() else pwd.getpwnam(name)
        except KeyError: pass
    return pwd.getpwuid(os.getuid())

PW = _user()
HOME = PW.pw_dir
DATADIR = os.environ.get("BANKON_BTC_DATADIR") or os.path.join(HOME, ".bitcoin")
CONF = os.path.join(DATADIR, "bitcoin.conf")
BIN = os.environ.get("BANKON_BTC_BIN") or os.path.join(HOME, "bitcoin-31.0", "bin")
CLI = os.path.join(BIN, "bitcoin-cli")
STATE = os.path.join(HOME, ".config", "bankon", "core-resources.json")


def _pids():
    try:
        return [int(x) for x in subprocess.run(["pgrep", "-x", "bitcoind"], capture_output=True, text=True).stdout.split()]
    except Exception:
        return []


def _as_user(cmd, timeout=20):
    """Run a command as the node's user with its systemd/dbus environment (works from root too)."""
    env = dict(os.environ, XDG_RUNTIME_DIR=f"/run/user/{PW.pw_uid}",
               DBUS_SESSION_BUS_ADDRESS=f"unix:path=/run/user/{PW.pw_uid}/bus")
    if os.geteuid() == 0 and PW.pw_uid != 0:
        cmd = ["runuser", "-u", PW.pw_name, "--", "env", f"XDG_RUNTIME_DIR={env['XDG_RUNTIME_DIR']}",
               f"DBUS_SESSION_BUS_ADDRESS={env['DBUS_SESSION_BUS_ADDRESS']}"] + list(cmd)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)


def _sysctl(*args, timeout=20):
    return _as_user(["systemctl", "--user", *args], timeout)


# ── state ────────────────────────────────────────────────────────────────────────────────────
def load_state():
    try:
        with open(STATE) as f: return json.load(f)
    except Exception:
        return {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f: json.dump(st, f, indent=2)
    os.replace(tmp, STATE)
    _chown(STATE); _chown(os.path.dirname(STATE))


def _chown(p):
    if os.geteuid() == 0:
        try: os.chown(p, PW.pw_uid, PW.pw_gid)
        except OSError: pass


# ── bitcoin.conf: managed block ──────────────────────────────────────────────────────────────
def read_conf():
    try:
        with open(CONF) as f: return f.read()
    except OSError:
        return ""


def _strip_block(text):
    return re.sub(rf"\n?{re.escape(BEGIN)}.*?{re.escape(END)}[^\n]*\n?", "\n", text, flags=re.S)


def original_values(text):
    """The user's own values for the managed keys (outside our block, including ones we commented)."""
    body = _strip_block(text)
    vals = {}
    for line in body.splitlines():
        m = re.match(r"^\s*(?:#\s*bankon-core-resources moved:\s*)?([a-z]+)\s*=\s*(\S+)\s*$", line)
        if m and m.group(1) in MANAGED and m.group(1) not in vals:
            vals[m.group(1)] = m.group(2)
    return vals


def write_conf(level):
    """Move the user's managed keys into comments (first value wins in Core, so they MUST not stay
    live) and write our block. Level 4 restores the originals verbatim and removes the block."""
    text = read_conf()
    st = load_state()
    orig = st.get("original_conf") or original_values(text)
    st["original_conf"] = orig
    body = _strip_block(text)
    body = re.sub(r"^# bankon-core-resources moved:\s*", "", body, flags=re.M)   # start from the originals
    # what the block will set: the level's levers, then the peer override on top (it wins)
    conf = dict(LEVELS[level]["conf"] or {})
    if level != 4 and not conf.get("maxuploadtarget") and orig.get("maxuploadtarget") is not None:
        conf["maxuploadtarget"] = orig["maxuploadtarget"]
    peers = st.get("peers")
    if peers:
        conf["maxconnections"] = int(peers["n"])
        if peers.get("blocksonly"): conf["blocksonly"] = 1
        elif "blocksonly" in conf: del conf["blocksonly"]
        if peers.get("maxuploadtarget") is not None: conf["maxuploadtarget"] = peers["maxuploadtarget"]
    if level == 4 and not conf.get("maxuploadtarget"): conf.pop("maxuploadtarget", None)
    setkeys = [k for k in MANAGED if conf.get(k) is not None]
    lines = []
    for line in body.splitlines():                       # first value wins in Core: move ONLY the keys we set
        m = re.match(r"^\s*([a-z]+)\s*=\s*(\S+)\s*$", line)
        if m and m.group(1) in setkeys:
            lines.append(f"# bankon-core-resources moved: {line.strip()}")
        else:
            lines.append(line)
    body = "\n".join(lines).rstrip("\n") + "\n"
    if not setkeys:
        new = body                                        # full restore: originals live, no block
    else:
        what = (f"level {level} {NAMES[level]}" if level != 4 else "your conf") + \
               (f" + peers {peers.get('profile', 'custom')} {peers['n']}" if peers else "")
        block = [f"{BEGIN} ({what}) — written {time.strftime('%Y-%m-%d %H:%M')}; applied on restart >>>"]
        block += [f"{k}={conf[k]}" for k in setkeys]
        block.append(f"{END} — slide to 🔥 full / peers default to restore your own values <<<")
        new = body + "\n" + "\n".join(block) + "\n"
    if new != text:
        tmp = CONF + ".tmp"
        with open(tmp, "w") as f: f.write(new)
        os.replace(tmp, CONF); _chown(CONF)
    st["conf_level"] = level
    save_state(st)
    return orig


# ── live levers ──────────────────────────────────────────────────────────────────────────────
def cpu_controller_available():
    cg = f"/sys/fs/cgroup/user.slice/user-{PW.pw_uid}.slice/user@{PW.pw_uid}.service/app.slice/{UNIT}"
    return os.path.exists(os.path.join(cg, "cpu.max"))


def set_affinity(level):
    pids = _pids()
    if not pids: return None
    n = max(1, round(NPROC * LEVELS[level]["cores"]))
    mask = f"0-{n-1}" if n > 1 else "0"
    ok = True
    for pid in pids:
        r = subprocess.run(["taskset", "-a", "-p", "-c", mask, str(pid)], capture_output=True, text=True)
        ok &= r.returncode == 0
    return n if ok else None


def set_quota(level):
    if not cpu_controller_available():
        return "unavailable"
    q = LEVELS[level]["quota"]
    rc, out = _sysctl("set-property", "--runtime", UNIT, f"CPUQuota={q}%" if q else "CPUQuota=")
    return (f"{q}%" if q else "unlimited") if rc == 0 else f"failed: {out[:80]}"


def set_memory_high(level):
    mem = LEVELS[level]["mem"]
    rc, out = _sysctl("set-property", UNIT, f"MemoryHigh={mem}" if mem else "MemoryHigh=")
    return (mem or "unlimited") if rc == 0 else f"failed: {out[:80]}"


def set_network(active):
    if not _pids(): return None
    rc, out = _as_user([CLI, f"-datadir={DATADIR}", "-rpcclienttimeout=8", "setnetworkactive", "true" if active else "false"], timeout=12)
    return ("on" if active else "paused") if rc == 0 else f"rpc busy ({out.splitlines()[-1][:60] if out else 'timeout'})"


def _cli(*args, timeout=12):
    rc, out = _as_user([CLI, f"-datadir={DATADIR}", "-rpcclienttimeout=8", *args], timeout=timeout)
    return rc, out


def trim_peers(n):
    """LIVE: when the node holds more than n connections, drop the excess now — inbound first,
    then the youngest non-manual outbound. Core refills up to its running maxconnections, so
    this is the immediate relief; the conf makes it stick after a restart."""
    if not _pids(): return None
    rc, out = _cli("getpeerinfo", timeout=15)
    if rc != 0: return f"rpc busy ({(out or 'timeout').splitlines()[-1][:60]})"
    try: peers = json.loads(out)
    except ValueError: return "unreadable getpeerinfo"
    excess = len(peers) - int(n)
    if excess <= 0: return f"{len(peers)} connected ≤ {n}: nothing to trim"
    order = sorted(peers, key=lambda p: (0 if p.get("inbound") else 1, -(p.get("conntime") or 0)))
    victims = [p for p in order if p.get("connection_type") != "manual"][:excess]
    dropped = 0
    for p in victims:
        rc, _ = _cli("disconnectnode", "", str(p["id"]), timeout=6)
        dropped += rc == 0
    return f"disconnected {dropped} of {len(peers)} (inbound first) → ≤ {n}"


def set_peers(spec, blocksonly=None, restart=False):
    """Set the peer profile (name or a number 1–512). Writes the conf block, trims live."""
    st = load_state()
    if spec in PEERS:
        prof = dict(PEERS[spec]); profile = spec
        if blocksonly is not None: prof["blocksonly"] = int(bool(blocksonly))
    else:
        n = max(1, min(512, int(spec)))
        profile = next((k for k, v in PEERS.items() if v["maxconnections"] == n and not (v.get("blocksonly") and not blocksonly)), "custom")
        prof = dict(maxconnections=n, blocksonly=int(bool(blocksonly)))
    st["peers"] = dict(n=prof["maxconnections"], profile=profile, blocksonly=bool(prof.get("blocksonly")),
                       maxuploadtarget=prof.get("maxuploadtarget"), ts=time.time())
    save_state(st)
    write_conf(st.get("conf_level", 4))
    st = load_state()
    res = dict(peers=st["peers"], icon=PEER_ICONS.get(profile, "⚙"))
    res["trim"] = trim_peers(prof["maxconnections"])
    applied = st.get("applied_peers")                        # what the running node was started with
    st["pending_restart_peers"] = bool(_pids()) and not restart and (applied != st["peers"]["n"] or bool(prof.get("blocksonly")) != bool(st.get("applied_blocksonly")))
    if restart:
        res["restart"] = restart_node(); st["pending_restart_peers"] = False
        st["applied_peers"] = st["peers"]["n"]; st["applied_blocksonly"] = bool(prof.get("blocksonly"))
        st["pending_restart"] = False; st["applied_conf_level"] = st.get("conf_level", 4)
    save_state(st)
    res["pending_restart"] = st["pending_restart_peers"]
    return res


def clear_peers(restart=False):
    st = load_state(); st["peers"] = None; save_state(st)
    write_conf(st.get("conf_level", 4))
    st = load_state()
    st["pending_restart_peers"] = bool(_pids()) and not restart and st.get("applied_peers") is not None
    res = dict(peers=None, conf="your own maxconnections is live again")
    if restart:
        res["restart"] = restart_node(); st["pending_restart_peers"] = False
        st["applied_peers"] = None; st["applied_blocksonly"] = False
    save_state(st); res["pending_restart"] = st["pending_restart_peers"]
    return res


def peers_state():
    st = load_state(); pe = st.get("peers")
    orig = (st.get("original_conf") or original_values(read_conf())).get("maxconnections")
    return dict(peers=pe, profiles={k: dict(v, icon=PEER_ICONS[k]) for k, v in PEERS.items()},
                effective=(pe["n"] if pe else (int(orig) if orig else 125)),       # Core default 125
                own_maxconnections=orig, applied=st.get("applied_peers"), applied_blocksonly=st.get("applied_blocksonly", False),
                pending_restart=st.get("pending_restart_peers", False), running=bool(_pids()))


def restart_node():
    rc, out = _sysctl("is-active", UNIT, timeout=10)
    if out.strip() == "active":
        rc, out = _sysctl("restart", UNIT, timeout=660)
        return "restarted via systemd" if rc == 0 else f"restart failed: {out[:100]}"
    return "node is not running under systemd — start it from the launcher to apply the conf"


# ── commands ─────────────────────────────────────────────────────────────────────────────────
def get():
    st = load_state()
    level = st.get("level", 4)
    pids = _pids()
    aff = None
    if pids:
        r = subprocess.run(["taskset", "-p", "-c", str(pids[0])], capture_output=True, text=True)
        m = re.search(r"list:\s*(\S+)", r.stdout); aff = m.group(1) if m else None
    rc, props = _sysctl("show", UNIT, "-p", "CPUQuotaPerSecUSec,MemoryHigh", timeout=10)
    return dict(level=level, name=NAMES[level], icon=ICONS[level], running=bool(pids), nproc=NPROC,
                affinity=aff, unit=dict(l.split("=", 1) for l in props.splitlines() if "=" in l) if rc == 0 else {},
                conf_level=st.get("conf_level", 4), pending_restart=st.get("pending_restart", False),
                cpu_quota_available=cpu_controller_available(), levels={k: f"{ICONS[k]} {v}" for k, v in NAMES.items()},
                peers=st.get("peers"), pending_restart_peers=st.get("pending_restart_peers", False),
                state_file=STATE, conf=CONF)


def set_level(level, live_only=False, restart=False):
    level = max(0, min(4, int(level)))
    st = load_state()
    res = dict(level=level, name=NAMES[level], icon=ICONS[level])
    res["cores"] = set_affinity(level)
    res["cpu_quota"] = set_quota(level)
    if level == 0:
        res["network"] = set_network(False)
    elif st.get("level", 4) == 0:
        res["network"] = set_network(True)
    if not live_only:
        write_conf(level)
        res["memory_high"] = set_memory_high(level)
        st = load_state()
        running_with = st.get("applied_conf_level", 4)        # the node runs the conf it was started with
        st["pending_restart"] = bool(_pids()) and not restart and level != running_with
        res["conf"] = "written — restart to apply" if st["pending_restart"] else ("written" if level != running_with else "unchanged for the running node")
        if restart:
            res["restart"] = restart_node()
            st["pending_restart"] = False; st["applied_conf_level"] = level
    st["level"] = level; st["ts"] = time.time()
    save_state(st)
    res["pending_restart"] = st.get("pending_restart", False)
    return res


def enable_cgroup():
    if os.geteuid() != 0:
        return dict(ok=False, error="run as root (pkexec)")
    uid = PW.pw_uid
    chain = ["/sys/fs/cgroup/user.slice", f"/sys/fs/cgroup/user.slice/user-{uid}.slice",
             f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service",
             f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service/app.slice"]
    errs = []
    for d in chain:
        try:
            with open(os.path.join(d, "cgroup.subtree_control"), "w") as f: f.write("+cpu +io\n")
        except OSError as e:
            errs.append(f"{d}: {e.strerror}")
    dd = "/etc/systemd/system/user@.service.d"
    os.makedirs(dd, exist_ok=True)
    with open(os.path.join(dd, "10-bankon-delegate.conf"), "w") as f:
        f.write("# bankon-core-resources: let user services carry CPUQuota / IOWeight (cgroup v2 delegation)\n"
                "[Service]\nDelegate=cpu cpuset io memory pids\n")
    subprocess.run(["systemctl", "daemon-reload"], check=False)
    _sysctl("daemon-reexec", timeout=30)          # the user manager re-reads its controller mask
    time.sleep(1)
    return dict(ok=cpu_controller_available(), errors=errs, cpu_quota_available=cpu_controller_available())


def main(argv):
    if not argv or argv[0] in ("get", "status"):
        print(json.dumps(get(), indent=2)); return 0
    if argv[0] == "set":
        if len(argv) < 2: sys.exit("usage: set N [--live-only] [--restart]")
        print(json.dumps(set_level(argv[1], "--live-only" in argv, "--restart" in argv), indent=2)); return 0
    if argv[0] == "enable-cgroup":
        print(json.dumps(enable_cgroup(), indent=2)); return 0
    if argv[0] == "restart":
        r = restart_node(); st = load_state(); st["pending_restart"] = False; st["applied_conf_level"] = st.get("conf_level", 4)
        st["pending_restart_peers"] = False; st["applied_peers"] = (st.get("peers") or {}).get("n"); st["applied_blocksonly"] = bool((st.get("peers") or {}).get("blocksonly"))
        save_state(st)
        print(json.dumps(dict(restart=r, pending_restart=False), indent=2)); return 0
    if argv[0] == "peers":
        if len(argv) == 1: print(json.dumps(peers_state(), indent=2)); return 0
        if argv[1] == "default": print(json.dumps(clear_peers("--restart" in argv), indent=2)); return 0
        if argv[1] == "set" and len(argv) > 2:
            print(json.dumps(set_peers(argv[2], "--blocksonly" in argv or None, "--restart" in argv), indent=2)); return 0
        sys.exit("usage: peers | peers set <N|minimal|lean|default|wide|max> [--blocksonly] [--restart] | peers default [--restart]")
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
