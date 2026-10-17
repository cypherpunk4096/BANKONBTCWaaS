"""ICE tool registry — one job, one tool, one snippet (GNU style). The ICE tab renders this
table; adding a row IS the extension mechanism. Picked from Kali's defensive/recon shelf
(kismet · nmap · arp-scan · tcpdump · tshark · darkstat · wavemon) and dyne:bolic's
OpenSnitch (per-application egress firewall), plus the coreutils ICE already leans on.
No attack tools: ICE is a wall and a witness, not a weapon.

Row = (key, binary, apt package, role, snippet, needs_root, kind)
  kind: 'gui' → launch via pkexec/plain; 'tui' → runs in a terminal; 'cli' → output to a dialog
Snippet placeholders: {iface} {subnet} {gw} {ssid} {out} (an evidence file under ~/.bankon/captures)
"""
import os, shutil, subprocess, time

CAPTURES = os.path.join(os.path.expanduser("~"), ".bankon", "captures")

TOOLS = [
    # ── primitives (what every other row is built on) ──
    ("ifconfig",  "ifconfig",  "net-tools", "the interface as the kernel sees it — flags, addr, RX/TX errors+drops",
     "ifconfig {iface}", False, "cli"),
    ("ping",      "ping",      "iputils-ping", "is the gateway there — 4 echoes, loss and RTT",
     "ping -c 4 -W 1 {gw}", False, "cli"),
    # ── see (Kismet simplified) ──
    ("wavemon",   "wavemon",   "wavemon",   "link quality / signal history for the live Wi-Fi link",
     "wavemon -i {iface}", False, "tui"),
    ("kismet",    "kismet",    "kismet",    "passive 802.11 survey — every AP/client in range, rogue-AP detection (web UI :2501)",
     "kismet -c {iface}", True, "tui"),
    ("iw-scan",   "iw",        "iw",        "one-shot BSS scan (the raw beacons behind the survey)",
     "iw dev {iface} scan | grep -E 'BSS|SSID|signal|freq'", True, "cli"),
    # ── census (nmap simplified) ──
    ("arp-scan",  "arp-scan",  "arp-scan",  "every live MAC on the subnet in one ARP sweep (vendor from OUI)",
     "arp-scan --localnet --interface={iface}", True, "cli"),
    ("nmap-sn",   "nmap",      "nmap",      "host discovery on the LAN (no port scan)",
     "nmap -sn -n {subnet}", False, "cli"),
    ("nmap-self", "nmap",      "nmap",      "what THIS host exposes to the LAN — the wallet host's own attack surface",
     "nmap -sT -n --open -p- 127.0.0.1", False, "cli"),
    # ── witness (the wire) ──
    ("tcpdump",   "tcpdump",   "tcpdump",   "record 60 s of LAN traffic to an evidence pcap (shred-able in .history terms)",
     "timeout 60 tcpdump -i {iface} -n -w {out}.pcap 'not port 8333'", True, "cli"),
    ("tshark",    "tshark",    "tshark",    "read a pcap as conversations (who talked to whom, bytes)",
     "tshark -r {out}.pcap -q -z conv,ip", False, "cli"),
    ("etherape",  "etherape",  "etherape",  "live radial traffic picture of the LAN (display reference for Net Map)",
     "etherape -i {iface} -f 'net {subnet}'", True, "gui"),
    ("darkstat",  "darkstat",  "darkstat",  "quiet per-host traffic accounting over hours (web UI :667)",
     "darkstat -i {iface} -p 667 --no-dns", True, "cli"),
    # ── move (evidence leaves ONLY by your hand) ──
    ("ssh",       "ssh",       "openssh-client", "shell to a remote node — keys only (lists the keys this host would offer)",
     "ssh-add -L 2>/dev/null || ls -1 ~/.ssh/*.pub", False, "cli"),
    ("sftp",      "sftp",      "openssh-client", "move an evidence file (pcap / .history export / PSBT) over SSH — interactive",
     "sftp {sftp_target}", False, "tui"),
    ("ipfs",      "ipfs",      "kubo", "content-address the latest evidence capture (CID = its own digest); pin locally only",
     "ls -t {captures}/*.pcap 2>/dev/null | head -1 | xargs -r ipfs add -q --pin=true", False, "cli"),
    # ── wall (the sober part) ──
    ("opensnitch","opensnitch","opensnitch","per-APPLICATION egress firewall (dyne:bolic's choice) — asks before any program talks",
     "opensnitch-ui", False, "gui"),
    ("ufw",       "ufw",       "ufw",       "scope ₿itcoin P2P to the WAN side: deny 8333 from the LAN subnet",
     "ufw deny from {subnet} to any port 8333", True, "cli"),
]


def status(binary):
    p = shutil.which(binary)
    return (True, p) if p else (False, None)


def render(snippet, ctx):
    ctx = dict(ctx or {})
    ctx.setdefault("iface", "wlan0"); ctx.setdefault("subnet", "192.168.1.0/24")
    ctx.setdefault("gw", ""); ctx.setdefault("ssid", ""); ctx.setdefault("captures", CAPTURES)
    ctx.setdefault("sftp_target", "user@host")
    os.makedirs(CAPTURES, exist_ok=True)
    ctx.setdefault("out", os.path.join(CAPTURES, time.strftime("ice-%Y%m%d-%H%M%S")))
    try:
        return snippet.format(**ctx)
    except (KeyError, IndexError):
        return snippet


def run(row, ctx, on_text=None):
    """Execute ONE tool. gui → Popen (pkexec if root) · tui → in a terminal · cli → captured
    text to on_text (bounded 120 s). Returns the exact command line that ran."""
    key, binary, pkg, role, snippet, root, kind = row
    cmd = render(snippet, ctx)
    full = ("pkexec sh -c " + _q(cmd)) if root else ("sh -c " + _q(cmd))
    if kind == "gui":
        subprocess.Popen(["pkexec", "sh", "-c", cmd] if root else ["sh", "-c", cmd])
    elif kind == "tui":
        term = shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal") or shutil.which("xterm")
        if term:
            subprocess.Popen([term, "-e", "sh", "-c", (("pkexec " if root else "") + cmd + " ; echo ; read -p 'ICE: done — enter to close' _")])
        else:
            subprocess.Popen(["pkexec", "sh", "-c", cmd] if root else ["sh", "-c", cmd])
    else:
        try:
            r = subprocess.run(["pkexec", "sh", "-c", cmd] if root else ["sh", "-c", cmd],
                               capture_output=True, text=True, timeout=120)
            out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
        except subprocess.TimeoutExpired:
            out = "(timed out after 120 s)"
        except Exception as e:
            out = f"(failed: {e})"
        if on_text:
            on_text(f"$ {cmd}\n{out.strip()[:20000]}")
    return full


def _q(s):
    return "'" + s.replace("'", "'\\''") + "'"
