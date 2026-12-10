"""hd_audit — an ACCURACY AUDIT of BANKON's disk ("HD") monitoring: every number the Overview's datadir card,
the runway and the Console show, checked against independent readings on the same instant.

    from services.hd_audit import audit; r = audit()      # or: python3 -m services.hd_audit
    r["checks"] → [ { name, ours, independent, delta, tolerance, ok, note } ]   r["io"] → live disk activity

Sources (existing stack only — nothing new to install): os.statvfs (the syscall df uses), psutil (python3-psutil /
pip — optional; skipped honestly if missing), `df -B1`, /proc/diskstats (the kernel's own I/O counters), `du -sb`
on the small datadir parts, Bitcoin Core's `size_on_disk`, and the Console's /api/filesystem (what the UI shows).
Every check states its tolerance and why: free space moves while it is read, du counts allocated blocks.
"""
import json, os, subprocess, time

DATADIR = os.path.realpath(os.environ.get("BANKON_BTC_DATADIR", os.path.expanduser("~/.bitcoin")))
CONSOLE = os.environ.get("BANKON_CONSOLE_URL", "http://127.0.0.1:8090")
MB = 1 << 20


def _console(path, timeout=15):
    import urllib.request
    try:
        with urllib.request.urlopen(CONSOLE + path, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def _device_of(path):
    """Block device (e.g. 'sda') holding `path`, from the mount table + sysfs (partition → parent disk)."""
    best, dev = "", None
    with open("/proc/mounts") as f:
        for ln in f:
            src, mnt = ln.split()[:2]
            if path.startswith(mnt.rstrip("/") + "/") or path == mnt:
                if len(mnt) > len(best) and src.startswith("/dev/"): best, dev = mnt, src
    if not dev: return None, None
    name = os.path.basename(os.path.realpath(dev))
    parent = name
    if os.path.exists(f"/sys/class/block/{name}/partition"):
        parent = os.path.basename(os.path.dirname(os.path.realpath(f"/sys/class/block/{name}")))
    return name, parent


def _diskstats(disk):
    with open("/proc/diskstats") as f:
        for ln in f:
            p = ln.split()
            if p[2] == disk:
                return dict(reads=int(p[3]), rsect=int(p[5]), writes=int(p[7]), wsect=int(p[9]), io_ms=int(p[12]), t=time.monotonic())
    return None


def io_sample(disk, seconds=3.0):
    """Live activity from the kernel's counters: reads/s, writes/s, MB/s each way, busy % of wall time."""
    a = _diskstats(disk); time.sleep(seconds); b = _diskstats(disk)
    if not a or not b: return None
    dt = b["t"] - a["t"]
    return dict(disk=disk, rotational=open(f"/sys/block/{disk}/queue/rotational").read().strip() == "1",
                reads_s=round((b["reads"] - a["reads"]) / dt, 1), writes_s=round((b["writes"] - a["writes"]) / dt, 1),
                read_Bps=int((b["rsect"] - a["rsect"]) * 512 / dt), write_Bps=int((b["wsect"] - a["wsect"]) * 512 / dt),
                busy_pct=round(min(100.0, (b["io_ms"] - a["io_ms"]) / (dt * 10)), 1))


def _check(name, ours, indep, tol, note=""):
    if ours is None or indep is None:
        return dict(name=name, ours=ours, independent=indep, delta=None, tolerance=tol, ok=None, note=note or "a source was unavailable")
    d = ours - indep
    try:                                                    # relative error at 18 decimals, ROUND_HALF_UP (services.precision)
        from services.precision import dec18
        rel = dec18(abs(d), indep) if indep else "—"
    except Exception:
        rel = None
    return dict(name=name, ours=ours, independent=indep, delta=d, rel_err18=rel, tolerance=tol, ok=abs(d) <= tol, note=note)


def audit(io_seconds=3.0):
    part, disk = _device_of(DATADIR)
    st = os.statvfs(DATADIR)
    sv_size, sv_free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    sv_used = (st.f_blocks - st.f_bfree) * st.f_frsize
    try:
        import psutil; pu = psutil.disk_usage(DATADIR); ps = dict(size=pu.total, free=pu.free, used=pu.used, ver=psutil.__version__)
    except Exception:
        ps = None
    fs = _console("/api/filesystem") or {}; df = fs.get("df") or {}; comp = fs.get("components") or {}
    checks = [
        _check("device size — UI (df) vs statvfs", df.get("size"), sv_size, 0, "same syscall: must match exactly"),
        _check("free space — UI (df) vs statvfs", df.get("avail"), sv_free, 64 * MB, "free space moves while Core writes: ±64 MiB"),
        _check("used space — UI (df) vs statvfs", df.get("used"), sv_used, 64 * MB, "±64 MiB, same reason"),
        _check("free space — psutil vs statvfs", ps and ps["free"], sv_free, 64 * MB, f"psutil {ps['ver']}" if ps else "psutil not importable"),
    ]
    # small datadir parts: our cached du vs a fresh du (the big blocks/ dir is skipped: du over ~840 GB on USB is minutes)
    for sub in ("chainstate", "indexes", "wallets"):
        p = os.path.join(DATADIR, sub)
        if not os.path.isdir(p) or comp.get(sub) is None: continue
        try: fresh = int(subprocess.run(["du", "-sb", "-L", p], capture_output=True, text=True, timeout=120).stdout.split()[0])
        except Exception: fresh = None
        checks.append(_check(f"{sub} size — UI (cached du) vs fresh du", comp.get(sub), fresh, max(256 * MB, int((fresh or 0) * 0.02)),
                             "the UI's du is refreshed every 30 min: ±2 % or 256 MiB"))
    # blocks on disk: Core's own size_on_disk vs the blk/rev files actually there (a stat sum — fast)
    try:
        bdir = os.path.join(DATADIR, "blocks"); files = sum(os.path.getsize(os.path.join(bdir, f)) for f in os.listdir(bdir) if f[:3] in ("blk", "rev"))
    except Exception:
        files = None
    sod = None
    def _find(o):                                              # size_on_disk wherever the Console nests it
        if isinstance(o, dict):
            if "size_on_disk" in o: return o["size_on_disk"]
            for v in o.values():
                x = _find(v)
                if x is not None: return x
        return None
    sod = _find(_console("/api/overview") or {})
    checks.append(_check("blocks — Core size_on_disk vs blk+rev file sizes", sod, files, 512 * MB,
                         "Core counts blk+rev files; ±512 MiB for the file being appended"))
    io = io_sample(disk, io_seconds) if disk else None
    passed = [c for c in checks if c["ok"] is True]; failed = [c for c in checks if c["ok"] is False]
    return dict(datadir=DATADIR, partition=part, disk=disk, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                checks=checks, io=io, verdict=("✓ all %d checks within tolerance" % len(passed) if not failed and passed else
                                               "✗ %d of %d checks out of tolerance" % (len(failed), len(passed) + len(failed))))


if __name__ == "__main__":
    r = audit(); M = lambda v: "—" if v is None else f"{v / (1 << 30):,.3f} GiB"
    print(f"{r['datadir']} on /dev/{r['partition']} (disk {r['disk']}) — {r['at']}")
    for c in r["checks"]:
        mark = "✓" if c["ok"] else "✗" if c["ok"] is False else "?"
        print(f" {mark} {c['name']}: ours {M(c['ours'])} · independent {M(c['independent'])} · Δ {M(c['delta'])} · rel {c.get('rel_err18', '—')}  ({c['note']})")
    io = r["io"]
    if io: print(f" io {io['disk']} ({'spinning' if io['rotational'] else 'solid-state'}): {io['reads_s']} reads/s · {io['writes_s']} writes/s · "
                 f"read {io['read_Bps'] / MB:.2f} MiB/s · write {io['write_Bps'] / MB:.2f} MiB/s · busy {io['busy_pct']} %")
    print(r["verdict"])
