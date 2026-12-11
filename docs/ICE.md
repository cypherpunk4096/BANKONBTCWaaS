# 🧊 ICE — the wall between the network and the wallet

**ICE is the security perimeter around the moment your keys exist.** It does two jobs on the local
machine: it **holds the CPU cool** (thermal / performance scaling) and it **severs the machine's
radios** (RF kill-switch → AIRGAP). Together those make the host a stable, quiet, network-dark place
to generate and sign Bitcoin keys — which is exactly what BANKON's non-custodial model needs.

- **Standalone tool:** `~/ICE/ice.py` — a single-window **Python + GTK3** app that lives in the
  system tray. Its own repo, **GPLv3** (client-controlled crypto/security code stays free and
  auditable, the same principle as BANKON's client crypto). Follows the
  [cypherpunk2048](https://github.com/cypherpunk2048) standard: local-first, nothing leaves the machine.
- **Inside BANKON:** the Qt app's **🧊 ICE tab** surfaces the wall (CPU temp, AIRGAP, restore
  radios) plus a forensic toolkit and a UI-interception shield (see §1F). No wallet data is ever
  involved in ICE itself.

> **Why it exists.** BANKON never custodies keys — they are minted and signed **client-side**. The
> most dangerous instants in that model are *key generation* and *signing*, when a secret briefly
> lives in memory. ICE lets you take the host RF-dark and thermally stable for exactly those
> instants, so a secret can't leak over a radio and the machine can't throttle or crash mid-operation.

**The name.** ICE = *Intrusion Countermeasures Electronics*, coined by **Tom Maddox** (per the
Jargon File and Gibson's own acknowledgement) and popularized by **William Gibson** in "Burning
Chrome" (*Omni*, 1982 — "…ice from ICE, Intrusion Countermeasures Electronics") and *Neuromancer*
(Ace, 1984), where **black ICE** strikes back at the intruder. BANKON's ICE takes that posture: a
passive wall (thermal/radio/UI gates) plus active countermeasures (boot/ban, evidence trail, the
*blackICE* roadmap in §6). Short quotes used with attribution; full passages are in the books.

---

## 1 · Two jobs

### A. Thermal / CPU scaling
ICE caps and holds CPU performance to keep temperature down on a Linux laptop:

- **`intel_pstate` `max_perf_pct`** — a direct 0–100 % performance cap (primary knob).
- **Turbo boost** toggle.
- **cpufreq governors** (`powersave` / `performance` / …).
- **Fallback:** on non-pstate systems it writes `scaling_max_freq` instead.
- **Fan** — reads RPM and, where the platform exposes PWM, can set fan % or return it to auto.
- Live, colour-coded temperature readout (green < 70 °C · amber ≥ 70 · red ≥ 85).
- **🤖 Autonomous I.C.E. — a master switch, OFF at every launch** (never persisted). While OFF,
  I.C.E. only reads and obeys the manual controls. While ON and the CPU is over the thermostat
  target it climbs an escalation ladder one rung at a time, and climbs back down in reverse once
  the CPU is ≥ 8 °C under the target for a minute:
  1. **fan → 100 %** (when PWM is exposed);
  2. **room hook** — if `/etc/ice-room-hook` is executable it is called `cool <now> <target>`
     (your HVAC / smart-plug / window fan), at most once a minute, and `ok …` when recovered;
  3. **CPU performance cap** −5 % per 1.5 s tick down to a 20 % floor (the classic auto-cool);
  4. **₿itcoin Core backoff** — when the cap is on the floor and the CPU is *still* hot, I.C.E.
     turns `bankon-tools/bankon-core-resources.py` one level down (🔥→🚀→⚖→🐢→⏸), **live levers
     only** (cores · CPU quota · network pause); it never rewrites `bitcoin.conf`, one step per
     minute, and restores the level it found before stepping the cap or the fan back.
  Flipping the switch OFF hands everything back immediately. See `docs/operations.md` → *Core
  resource dial* for the levels.

### B. Network wall (RF kill-switch → AIRGAP)
ICE gates the machine's radios with `rfkill`, soft-blocking a whole class at a time:

| Radio | `rfkill` class |
|-------|----------------|
| Bluetooth | `bluetooth` |
| Wi-Fi | `wifi` |
| Cellular / WWAN | `wwan` |
| NFC | `nfc` |
| **AIRGAP (everything)** | `rfkill block all` |

**AIRGAP** severs every RF path in one action — the wall between the network and the wallet.
"Restore radios" unblocks them again.

> **Two different "AIRGAP" switches — don't confuse them:**
> - **ICE AIRGAP** (`rfkill`) cuts the machine's **physical radios** — a true airgap.
> - **BANKON Console AIRGAP** (`POST /api/node/netactive` → `setnetworkactive`) only stops **Bitcoin
>   Core's P2P** — the node goes dark to peers, but the OS radios stay on. Use it to quiet the node
>   while minting keys; use ICE AIRGAP to take the whole host RF-dark.

### B2. netkeep — persistent LAN link, and the Wi-Fi HARD GATE
The laptop's Wi-Fi uplink kept dropping (journal: `wpa_supplicant … CTRL-EVENT-DISCONNECTED reason=4`
*inactivity timeout*, `reason=15` *4-way handshake timeout*, with `iwlwifi` power-save on). **netkeep**
is the modular ICE extension that answers it — one Qt-free file, `bankon-qt/services/ice_netkeep.py`,
used by the Qt 🧊 ICE tab, the standalone `~/ICE` tool (`ice_netkeep.py` beside `ice.py`), a CLI, and
a headless systemd user unit:

- **Watchdog** — every *N* s (default 5) ping the default gateway (`ping -c 3 -W 3`, loss % and
  avg RTT recorded). **Never interrupts a live link:** a slow or lossy gateway is logged as
  `degraded` (evidence, no action); a **drop** needs silence across all echoes for two probes — or
  six while NetworkManager still reports *connected* — before the retry ladder touches anything.
  Drops go to the ICE `.history` (`kind: ice-net`) with the link snapshot (SSID/BSSID/channel/
  signal/IP/profile/power-save) and, from the journal, the 802.11 **reason code** in plain words.
- **Systematic retry** — exponential backoff (5 s ×2 → 60 s cap, ±20 % jitter) up an escalation
  **ladder**: `profile` (`nmcli connection up`) → `device` (disconnect/connect) → `radio`
  (`nmcli radio wifi off/on`) → `driver` (`modprobe -r`/`modprobe`, **opt-in**, pkexec, Qt only).
- **Measurement while up** — session time from NetworkManager's own activation timestamp
  (`connection.timestamp`, honest even if the watchdog started later), volume from the kernel's
  interface counters (`/sys/class/net/<iface>/statistics`, exact integers: session bytes and
  lifetime bytes), live throughput from counter deltas with session peaks, the negotiated PHY rate
  and signal (`iw dev … link`), errors/drops, and the gateway loss/RTT. One `sample` event a minute
  carries all of it into `.history`; a `drop` carries the session's duration, volume and peaks.
  These feed the shell's ⇅ chip and the banner's right-hand diagnostics (see QTbankonQT.md).
- **Verification after restore** — gateway · internet (ICMP 9.9.9.9) · DNS (a Core seed) · **Tor
  SOCKS** when `bitcoin.conf` says the node uses it · **Core P2P** (`getnetworkinfo`: peers in/out,
  `networkactive`, reachable nets). An `onlynet=onion` node is not asked for clearnet answers.
- **The two usual culprits, one button each** — `⚡ power-save OFF` (`iw dev … set power_save off`
  now + a NetworkManager drop-in `wifi.powersave=2` + the profile's own `powersave=2`, so it
  persists) and `♾ autoconnect ∞` (`autoconnect-retries 0`, priority 10).
- **📌 persist** — a systemd **user** unit `bankon-ice-netkeep.service` runs `ice_netkeep.py --watch`
  without the app (same watchdog, same `.history`). While it is active the Qt panel only *observes*,
  so the two never double-dial.
- **Precedence** — ICE's wall always wins: under AIRGAP or the hard gate the watchdog **pauses**
  itself (logged `paused`/`resumed`) and never fights the wall.
- **🚧 Wi-Fi HARD GATE** — stronger than rfkill's soft block, which a driver or daemon can lift:
  `nmcli radio wifi off` → device *unmanaged* → `ip link down` → `rfkill block wifi` →
  **`modprobe -r <driver + its consumers>`** (resolved from `lsmod`, e.g. `iwldvm → iwlwifi`). The
  interface **ceases to exist**. One pkexec prompt, the plan shown first; the module list is
  remembered in `~/.bankon/ice-hardgate.json` so **🔌 up** reloads exactly those modules and hands
  the device back to NetworkManager. Both edges are `.history` evidence (`kind: ice-gate`).
- **Core Tor / P2P compatibility (optional, read-only)** — the panel reads `bitcoin.conf`
  (`proxy`, `onion`, `listenonion`, `onlynet`, `torcontrol`, `i2psam`, `listen`) and reports the
  Tor SOCKS port + `tor` service state when configured; nothing is written to Core's settings.

CLI (no Qt): `python3 bankon-qt/services/ice_netkeep.py [--status | --verify | --drops 24 |
--gate plan|down|up | --install --every 5 | --remove | --watch]`.

### B2b. Wi-Fi handlers — survey · steer · roam · confirmed quality (2026-12-10)
netkeep now treats Wi-Fi as a first-class link, so connectivity is reported as it IS:
- **Survey** — `ice_netkeep.py --survey`: every access point carrying the SSID with signal, band and channel, and the
  per-band best. Mesh and dual-band routers publish one name on several radios; here "Range" is 2.4 GHz (ch 6, signal
  47) and 5 GHz (ch 44, signal 34), and the logged disconnects match roaming onto the weaker 5 GHz radio.
- **Steer** — `ice_netkeep.py --steer [auto | "2.4 GHz" | "5 GHz" | off]`: locks the profile to one band
  (NetworkManager `802-11-wireless.band`), so it still roams between access points on that band but never onto the
  weaker one. `auto` only acts when one band is ≥ 8 signal points stronger. Applied 2026-12-10: "Auto Range" → 2.4 GHz
  (with powersave off). Reversible: `--steer off`.
- **Roam events** — every change of access point is logged with from/to BSSID, band and signal.
- **Confirmed quality** — *degraded* / *quality-ok* now need two consecutive samples to agree; one lost ping out of
  three no longer flips the state every five seconds. Each edge carries the BSSID and band.
- **IPv6 privacy-address rotation** — found 2026-12-10: three IPv6 peers dropped within a minute (*socket send error … Network
  is unreachable*) while both default routes stayed up. The kernel had retired the temporary IPv6 address the connections
  went out from (RFC 4941, `use_tempaddr=2`); every socket bound to it dies. Fix: `ipv6.ip6-privacy 1` on the profile —
  temporary addresses still exist, but outbound traffic uses the stable address (applied to "Auto Range"; takes effect at
  the next reconnect). No privacy is lost: Core already advertises its stable IPv6 addresses, and Tor / I2P carry the
  private paths. Revert: `nmcli con modify "Auto Range" ipv6.ip6-privacy -1`.
- **Survives drops** — the watchdog no longer crashes on the link-DOWN path (fixed 2026-12-09), so its reconnect
  ladder (profile → device → radio) actually runs when the link falls.

### B3. reach — inbound reachability, every path as an option · 🔌 Connections
Outbound connections carry the chain; **inbound** makes the node a participant others can dial.
`services/ice_reach.py` probes every path honestly and the 🔌 **Connections** dialog
(`bankon-qt/ice_connections.py`, button in the ICE tab) turns them into options:

| path | the host can… | state source |
|---|---|---|
| IPv4 router forward → :8333 | only verify — set in the router UI; **⇄ clearnet self-test** proves it from outside | inbound peers **on ipv4** (`getpeerinfo`, an onion inbound does not count) + our public address as peers report it (`addrlocal`) |
| IPv6 firewall pinhole | only verify — router UI; ⇄ clearnet self-test | global IPv6 + `localaddresses` + inbound peers on ipv6 |
| PCP / NAT-PMP (`-natpmp`, Core default) | observe Core's attempts | `debug.log` `pcp:` lines + a NAT-PMP probe of the gateway |
| UPnP | say so (Core ≥ v29 has no UPnP client) | SSDP probe |
| **Tor onion service** | **enable** — one pkexec: tor · ControlPort with a hashed password · `listenonion=1` `torcontrol=127.0.0.1:9051` `torpassword` `onion=127.0.0.1:9050` · Core restart | tor unit · :9050/:9051 · `localaddresses` `.onion` · `networks.onion.reachable` |
| I2P | **enable** — i2pd (Debian/Ubuntu: from `ppa:purplei2p/i2pd`, the distro build segfaults; also `bankonos/install.sh` `reach` component and `~/ICE/install.sh --reach`) + SAM bridge · `i2psam=127.0.0.1:7656` · Core restart — `docs/I2P.md` | i2pd unit · SAM :7656 · a `.b32.i2p` in `localaddresses` (Core's `reachable:i2p` is config, not a live session) |
| ufw 8333/tcp | **enable** — `ufw allow 8333/tcp` | rules file / `ufw status` |
| **rented endpoint — reverse SSH tunnel** | **🚇 Tunnel page**: endpoint · port · key → systemd user unit `bankon-ice-tunnel.service` (Restart=always), `externalip` written; 🧪 prove from outside; remove — `docs/reversetunnel.md` | unit state · journal · inbound peers from loopback not via the onion listener |
| **WaaS service onion** | **🧅 Tor page → publish service onion**: the WaaS API :8088 (+ optional Console :8090) as a v3 hidden service so clients reach the SERVICE with no router; refused while `BANKON_API_TOKEN` is unset unless forced — `docs/tor.md` §6 | `~/.bankon/ice-service-onion.json` · tor unit · local ports listening · service self-test |

**Onion self-test** — the one inbound test that needs no outside help: dial our own `.onion` through
Tor's SOCKS; a connect proves the hidden service answers. Enabled and proven on this host 2026-10-27
(`rx6aafds…pid.onion:8333`, `networks.onion.reachable = true`).

**⇄ Clearnet self-test** — the router forward / IPv6 pinhole proven *from outside* with no third-party
service: dial our own public address `:8333` (the `addrlocal` our outbound peers report, with how many
agree) through a **Tor exit**. A SOCKS success means the connection reached Core's listener (Core logs
a short inbound from the exit's IP). On failure a **control dial** to one of our own outbound peers
through the same exit path decides the verdict: control connects + ours times out ⇒ the router drops
it (conclusive ✗); control fails ⇒ inconclusive (that exit cannot do the family; retry picks another).
Result on this host 2026-10-27 evening: IPv4 `24.66.188.14:8333` silently dropped (control reached a
peer in 0.5 s) and IPv6 dropped (control 0.7 s) — the Rogers forward is still pending; onion inbound
works. Every run is `.history` evidence (`clearnet-selftest`, per family).

**🔇 Consumer mode** (Reachability page, and the `reach` panel): ON = the node takes but does not
serve — `listen=0` in bitcoin.conf (Core stops listening after a restart), `ufw deny 8333/tcp` now,
current inbound peers disconnected now; outbound and the chain are untouched. OFF restores
`listen=1` + `ufw allow 8333/tcp`. The switch says whether the mode is applied or still waits on a
Core restart.

**🧅 Tor page**: Tor ON/OFF (`systemctl enable/disable --now tor`; ON runs the full onion enable when
bitcoin.conf has no `listenonion`/`torcontrol` yet) and **Tor diagnostics** read from Tor's own
control port, authenticated with bitcoin.conf's `torpassword`: service · ports · bootstrap % ·
network liveness · circuits built / OR connections · traffic read/written · tor version · onion
address + Core's `reachable:onion` · onion peers in/out · the bitcoin.conf Tor lines · the last tor
log lines; plus the onion self-test. Inbound onion peers appear in Core as `127.0.0.1:<port>` (Tor's
local proxy socket) and are tagged 🧅 on the Net Map.

The dialog's other pages: **📶 Wi-Fi** (scan with BSSID/channel/signal/security, connect — passphrase
never logged, saved profiles with autoconnect · priority · retries ∞ · power-save off · **BSSID pin**
as evil-twin defence · forget), **⇶ Peers** (`addnode` add / onetry / remove with connected state),
**🩺 Diagnostics** (link · gateway · route · internet · DNS · MTU · PHY · errors · drops 24 h — all from
`ping`, `ip`, `getent`, `iw`; copy as text) plus netkeep's verify. Every action is `.history`
evidence (`ice-connections`). The `reach` extension shows the same truth as a panel; the `tunnel`
extension (`extensions/tunnel.py`) is the reverse tunnel as a panel and CLI (`--status`, `--do`).

**No router admin?** Tor onion and I2P need nothing but the laptop; the reverse tunnel needs an
account on any public host; the service onion gives WaaS clients a door. Deep dives: `docs/tor.md`,
`docs/I2P.md`, `docs/reversetunnel.md`.

### B4. 🕸 Peers · load — the peer-count dial, judged by evidence

**Where:** Qt I.C.E. tab → `🕸 Peers · load…` (a page of the 🔌 Connections dialog), plus a one-line
status under the buttons. **Backend:** `bankon-core-resources.py peers …` (shared with the ⚙ dial).

| profile | maxconnections | notes |
|---|---|---|
| 🪶 minimal | 8 + `blocksonly=1` + `maxuploadtarget=50` | hyper-efficient for an extreme network limit: 8 outbound, no inbound, no tx relay (~90 % less bandwidth). Blocks still arrive, your own transactions still broadcast; fee estimates go stale |
| 🐢 lean | 16 | |
| ⚖ default | 64 | BANKON's default (Bitcoin Core's own is 125) |
| 🚀 wide | 128 | |
| 🔥 max | 256 | bounded by `ulimit -n`; Core trims what the host cannot hold |
| ⚙ custom | 1–512 | spin box |

- **Lowering is applied live**: the excess peers are disconnected now (inbound first, then the youngest
  non-manual outbound). **Raising needs a restart** — the page shows `↻ restart node to apply` only then.
- The override rides in the same managed `bitcoin.conf` block as the ⚙ dial and **wins over the level**;
  `⟲ your own conf` drops it and your original `maxconnections` is live again after a restart.
- **Network impact over time:** ₿ANKON writes one `net` sample a minute to the ICE `.history`
  (bytes in/out per second from `getnettotals`, peers in/out, the configured `maxconnections`). The page
  charts in/out/peers over 1 h · 6 h · 24 h · 7 d, marks every setting change on the time axis, and tables
  each setting's samples, average in/out, average peers and bytes per peer.
- **Optimal = read, not guessed:** the lowest-bandwidth setting with ≥ 10 samples that still averaged
  ≥ 8 peers (the outbound floor below which a node can stall). Until two settings have evidence the
  verdict says so. Shredding `.history` (a feature) resets the evidence.

### C. Firewall (ufw) — the software wall
ICE is Intrusion Countermeasure Electronics; it controls the **firewall** directly. The Network-wall
section shows a live `🛡 firewall (ufw)` status (active/inactive + rule count, refreshed ~12 s) with
**Enable / Disable / Reload / Status ▸** controls (Status opens `ufw status verbose`). Runs as root,
so no extra prompts; greyed out if ufw isn't installed.

### D. Bitcoin datadir — custody of where `.bitcoin` lives
ICE shows the current datadir **attach point** (`~/.bitcoin → <target>`, symlink-aware), live disk
diagnostics (% used, free/total, ⚠ FULL / low warnings, valid-datadir check, background `du` sizes
for blocks/indexes/chainstate on ↻ Rescan), and **📂 Change location…** — a folder picker that
validates the target (must contain `blocks/` or `bitcoin.conf`), refuses to switch while `bitcoind`
is running, then repoints the `~/.bitcoin` symlink atomically (`ln -sfn`). **Open folder** reveals
the datadir in the file manager. This is the recovery path when a chain disk fills: copy the datadir
to a bigger drive, stop Core, point ICE at the copy, start Core.

### D2. rageBTC discovery + `.history`
ICE carries the rageBTC datadir tools: **🔎 Find all .bitcoin** searches local + external devices
(well-known layouts probed instantly — `~/.bitcoin`, `/home/*/.bitcoin`, `<vol>/.bitcoin`,
`<vol>/home/*/.bitcoin` — then a bounded breadth-first sweep), lists every datadir **largest-first**
with ⭐ largest / ✓ current marks, and runs automatically **on first startup**. Every location ever
seen persists in one shared **`.history`** (`bankon-console/.history`, shared with the Console's
`GET /api/datadirs`) — an unplugged drive's datadir stays remembered (`⚪ offline`). Hygiene:
**🗑 delete** (plain remove) or **🔥 shred** — a TRUE shred (`shred -u -z -n N`, choice of overwrite
passes, **default 7**, plus a final zero pass) for when the location record itself is sensitive.
**🔥 shred net + log** is the wider action (same passes): every local record of *who this node talked
to* — the Qt evidence trail, the Console's addrman census + measured-fast index, and the net lines of
`debug.log` (rotated out, then shredded; the live file is truncated because Core holds it open).
`peers.dat` and favourites stay. It runs in the Console (`POST /api/hygiene/net-shred`).

### Control links & precedence
BANKON control surfaces (Qt Control Center, the ₿UTTON, the Qt **🛠 Admin popup**'s
"🧊 I.C.E — the tool" section) **link to ICE** — they can *launch* it (or jump to the Qt 🧊 ICE
tab). That is the whole contract: ICE exposes **no network listener and no remote-control API**;
every ICE action (firewall, AIRGAP, thermal, datadir custody, `.history` hygiene) executes only in
ICE, as root, locally. **ICE has precedence** — nothing outside ICE can drive ICE.

> **Naming, once and for all:** 🧊 **I.C.E is the TOOL** (this document — the wall). 🖤 **blackICE
> is a Qt console THEME** (transparent fields, black font/outlines) that merely borrows the name;
> §6's *blackICE roadmap* is the tool's future active-defense evolution. The Admin popup labels all
> three accordingly so they are never confused.

### E. 3D controllers (knobs)
Both primary controls are cairo-drawn **rotary knobs** (QKnob-styled: coloured value arc on a dark
track, raised bevelled centre disc, drag to turn · scroll to nudge — software-rendered, no GL):
- **CPU cap knob** — the max-performance % (electric-blue arc), synced with the presets.
- **Thermostat knob** — bitcoin-orange arc to the draggable **target**, a thin heat-coloured inner
  arc for the **current** temperature, centre shows target big + `now N°C` small (heat-coloured).

### F. Qt ICE tab — forensic toolkit, transport switches, UI shield
The Qt **🧊 ICE tab** (`bankon-qt/bankon_qt.py::IceTab`) adds, beside the CPU/AIRGAP wall:
- **🛡 UI-interception shield** (`ICEShield`) — an app-wide event filter that drops input the window
  system didn't originate (synthetic/injected mouse+keys, UI automation) and denies the
  accessibility bridge (`QT_ACCESSIBILITY=0`/`NO_AT_BRIDGE=1`). Honest scope: it can't stop OS
  screenshots or kernel injection, so it **persistently recommends AIRGAP** (banner turns green once
  radios are dark). Live block tally; arm/disarm logged to `.history`.
- **🔀 transport switches** (`services/ice_transport.py`) — VPN · ₿luetooth · Ethernet · Infrared
  on/off, present in this tab and ⟲ SPINTRADE only; OS-backed shared state, pkexec-escalated.
- **🔎 geo/IP forensics** (offline GeoLite2 City+ASN, distance from node) · **◎ show on Net Map**
  cross-link · **📐 18-dp precision metrics** (shared Decimal core with ₿TC.oracle).
- **🕸 EtherApe** live wire capture — now with an **interface picker** and **BPF presets**:
  `₿ P2P only (port 8333)` · `LAN — our subnet` · **`LAN non-₿`** (`net <subnet> and not port 8333`
  — every LAN conversation that is *not* the node's own P2P: the forensic view) · everything ·
  custom BPF. Each launch is `.history` evidence (`kind: ice-capture`).
- **🔎 LAN forensics** (`services/ice_lan.py`) — *simplified Kismet + nmap, read by a sober McAfee*:
  **survey** (every BSSID in range from NetworkManager's scan list; flags a second BSSID answering
  for our SSID — mesh sibling vs. **evil twin** by vendor prefix + security, open/WEP links, weak
  signal), **census** (kernel ARP table, free and silent; a remembered baseline turns a MAC into a
  *NEW device since …*), **exposure** (`ss -ltn`: what this host offers the LAN — RPC/ZMQ on the LAN
  is an alert, Console ports a warning, :8333 expected), and a **posture** verdict
  SECURE / DEGRADED / RISK with one plain finding + one line of advice each. Nothing is probed until
  you press ↻; the loud things (`nmap -sn`, `arp-scan`) only on click.
- **🧰 tool shelf** (`services/ice_tools.py`) — *one job, one tool, one snippet* (GNU style). A data
  table rendered as rows — adding a row **is** the extension mechanism. Chosen from Kali's defensive
  shelf and dyne:bolic's OpenSnitch: `ifconfig` · `ping` · `wavemon` · `kismet` · `iw scan` ·
  `arp-scan` · `nmap -sn` · `nmap` (self) · `tcpdump` (60 s evidence pcap) · `tshark` (conversations)
  · `etherape` · `darkstat` · `ssh` · `sftp` · `ipfs add` (content-address the latest capture, pin
  locally) · `opensnitch` · `ufw` (scope :8333 off the LAN). Each row shows the exact command,
  found/missing (⬇ one-click install), and runs *as itself* (CLI → output box, TUI → a terminal,
  GUI → launched). Every run is `.history` evidence (`kind: ice-tool`). No attack tools.
- **One truth, three surfaces** — netkeep's link events (`drop` · `retry` · `restored` · `verified`
  · `paused`) ride the **📡 Net Log** as kind `link` (filterable), and the LAN posture appears on
  **Net Map → 🔬 Advanced → 🧊 ICE · LAN**.
- **📜 connectivity evidence `.history`** — JSONL at `~/.bankon/.history`, rotating 5 MB × 20
  (100 MB ceiling; `BANKON_HISTORY_MB`/`BANKON_HISTORY_KEEP`). Export CSV/JSON, **⧉ mint** the
  digest as an Ordinal/anchor (gas measured in SAT, then the tx is followed from the local node),
  and secure-erase via coreutils [shred(1)](https://manpages.debian.org/testing/coreutils/shred.1.en.html)
  — 'care' (default) = 7 passes; wipe intensity casual / 93% / 100%. **🔥 Shred net activity + log**
  widens it to the Console's census + fast index and `debug.log`'s net lines in one action (§D2).
  Price data is a separate public store (`.pricehistory`). *(Distinct from the Console/GTK
  datadir-location `.history` in §D2.)*

---

## 2 · Root, safety & clean exit

- **Self-elevates.** Writing `/sys` needs root, so on startup ICE re-executes itself with
  `sudo -E` (keeping your X session so the window/tray appear) and waits for the password in the
  terminal. Inside BANKON's Qt tab, radio changes are dispatched with **`pkexec`**.
- **Clean gone.** Quitting **restores full CPU** (100 %, turbo on, default governor) and cleans up
  its cache. It also restores on `SIGINT`/`SIGTERM`, so it never leaves your CPU throttled.
- **The only thing that survives a quit** is the boot-persistence unit — and only if you explicitly
  enable it.

## 3 · Usage

### Standalone
```bash
cd ~/ICE
./ice.sh                 # or ./ice.py — prints "Requesting sudo…", prompts, then opens the tray
```
CLI (used by the boot unit / lifecycle):
```bash
ice.py --apply           # apply the saved /etc config to hardware and exit (boot unit calls this)
ice.py --uninstall       # restore defaults, remove unit/config/launcher and the folder, exit
```
Optional menu launcher: `cp ice.desktop ~/.local/share/applications/` (runs in a terminal so the
sudo prompt shows, then lives in the tray).

### Boot persistence
The GUI can install a **systemd unit** that re-applies your chosen cap/turbo/governor at boot
(`--apply`), and remove it again. Config is stored under `/etc`. Nothing persists unless you ask.

### From BANKON
- **Qt → 🧊 ICE tab:** live CPU temp · **🛑 AIRGAP (cut all radios)** · **📡 Restore radios** ·
  **Open full ICE controller** (scaling · auto-cool · persistence · radios). Radio changes go
  through `pkexec`. No wallet data is involved.
- The launcher's GTK window also exposes a small **🧊 ICE** button that opens the controller.

## 4 · Requirements
`python3`, PyGObject (`python3-gi`), GTK3, Ayatana AppIndicator typelib
(`gir1.2-ayatanaappindicator3-0.1`), `python3-psutil` (temp/CPU readouts), a CPU with `cpufreq`
sysfs (all modern Intel/AMD laptops), and `rfkill` for the radio wall.

## 5 · Security model
- **Local-first, client-controlled** — ICE talks only to `/sys` and `rfkill` on this machine.
  Nothing leaves the host; there is no network surface.
- **No wallet involvement** — ICE never reads, writes, or touches keys, descriptors, or wallet
  files. It only changes the *environment* (thermals + radios) in which BANKON's client-side key
  operations happen.
- **GPLv3** — like BANKON's client crypto, the code that guards your keys' environment stays free
  and auditable.

---

## 6 · blackICE — roadmap

**ICE today is a passive wall you raise by hand.** *blackICE* is its evolution into an **active,
policy-driven defense** that watches the sensitive moments in BANKON's signing flow and responds on
its own — the "black ICE" of cyberpunk lore: countermeasures that don't just stand there, they act.
The north star: **the machine defends the instant a key exists, automatically, and proves it did.**

The guiding rule stays ICE's rule — **local-first, non-custodial, clean-gone, GPLv3, never touches
keys** — extended from *manual wall* to *autonomous perimeter*.

### Phase 0 — ICE (shipped)
Manual thermal scaling + `rfkill` AIRGAP; GTK tray; clean exit; optional boot persistence. The wall
exists, but a human raises it.

### Next — continue the I.C.E. integration of EtherApe (network diagnostics)
**To do, carried forward (2026-12-10):** bring [EtherApe](reference/etherape.md) into I.C.E. as a first-class network
diagnostic, alongside the data the Console now keeps:
- **Launch from I.C.E.** with the Bitcoin filter preset (`pkexec etherape -f 'port 8333 or port 8334'`, plus Tor `9050`
  / I2P `7656` presets) and the active interface chosen from netkeep (`wlp3s0` / `eno1`), in-app button + `ice.py` row.
- **Replay what BANKON recorded:** feed a bounded tcpdump capture (`ice_lan` captures) to `etherape -r`, so a drop or a
  burst seen in `/api/peerratio` / `/api/blockrace` can be replayed visually.
- **Cross-check, never replace:** EtherApe's per-host traffic against the Console's `.peermap` per-peer bytes and the
  Net Map / Geo Map comets — the same peer should be the same size in all three.
- **Honesty:** EtherApe needs pcap privileges (root via `pkexec`) and sees every host on the link, not only peers;
  label it as host-level evidence. Optional dependency (`apt install etherape`); I.C.E. degrades to its own views without it.

### Phase 1 — Policy & automation
Make the wall raise itself around danger.
- **Signing-session hooks** — BANKON tells blackICE when key generation / PSBT signing begins and
  ends; blackICE auto-AIRGAPs for the duration and restores after (opt-in, with a clear indicator).
- **Thermal auto-cool profiles** — target-temperature control loops (hold ≤ T °C) instead of a
  static cap; per-workload profiles (idle / IBD / signing). *(Shipped 2026-12-04 as the 🤖
  autonomous ladder: fan → room hook → CPU cap → ₿itcoin Core backoff, default OFF.)*
- **Scheduled & triggered airgap** — time windows, "airgap on lid-close", "airgap on screen-lock".
- **One-switch "wallet mode"** — RF-dark + thermally-pinned + node P2P quiet, in a single toggle.

### Phase 2 — Sensing & tamper-evidence
Know when the perimeter is breached.
- **Watchers** — detect radios being re-enabled, **USB device insertion**, new network interfaces,
  unexpected processes binding sockets, and thermal anomalies — during a sensitive operation.
- **Tamper log** — an append-only, timestamped local record of every perimeter event (raised /
  breached / restored), so you can prove the airgap held while you signed.
- **Live posture readout** — a single "perimeter: SECURE / DEGRADED / BREACHED" state in the Qt ICE
  tab and the launcher, driven by the watchers.

### Phase 3 — Active countermeasures (the "black")
Respond, don't just report.
- **Abort-on-breach** — if a radio comes up or a USB device appears *while a signing session is
  open*, blackICE hard-cuts all RF, signals BANKON to **abort the signature and lock**, and
  scrubs any in-memory secret it can reach.
- **Dead-man's switch** — a sensitive op that loses its "perimeter SECURE" heartbeat is torn down
  automatically.
- **Escalating response** — soft (warn) → firm (re-airgap + pause) → hard (abort + lock + wipe),
  configurable, always reversible for false positives.

### Phase 4 — Hardened airgap & attestation
Make "it was airgapped" verifiable, not just asserted.
- **Verified RF state** — cross-check `rfkill` against driver/hardware state; flag soft-blocks that
  a driver could silently lift; prefer/require hardware kill switches where present.
- **Attested signing window** — emit a signed, local attestation ("radios down from t₀ to t₁,
  no USB/network events, temp within bounds") bound to the PSBT that was signed.
- **Measured environment** — optional integration with measured boot / TPM to anchor the posture.

### Phase 5 — Signing-enclave mode
The machine becomes an air-gapped signer.
- **Enclave posture** — RF permanently down; the host accepts **PSBTs only via QR or file** and
  returns signatures the same way — never over a network. BANKON's offline client is the software
  half; blackICE enforces the hardware half.
- **Two-machine BANKON** — an online watch-only node/Console pairs with an offline blackICE enclave
  that only ever sees unsigned PSBTs and emits signed ones.

### Non-goals (kept out on purpose)
No cloud, no telemetry, no "phone-home" — ever. blackICE never becomes custodial, never handles
keys itself, and never does anything it can't cleanly undo. Every countermeasure has an off switch
and a false-positive path. The wall protects *you*; it never locks you out of your own coins.

---

*See also: [security.md](security.md) · [architecture.md](architecture.md) · [Console AIRGAP / node control → server.md](server.md) · [QT ICE tab → QTbankonQT.md](QTbankonQT.md).*

### Evidence table — every row names its address or source (2026-12-11)
The 📜 Connectivity evidence table's **addr / peer** column was blank ("—") or a bare peer number on most rows: half
the trail is per-minute traffic samples (no peer), and Core's `disconnecting peer=N` line carries only the number.
Now: rows are **newest first**; a **filter** (peers — default · samples · all, remembered) picks what to show; a
disconnect's address is looked up by peer number from earlier trail events and the live peer list; samples say what
they measure ("node total · 14 in", "Wi-Fi link · sample"). Fixed column widths (no resize-to-contents on 400 rows).
Some disconnects stay without an address: connections that open and close between two polls (feelers, probes,
short inbound attempts) are never in the live list, and Core writes peer IPs to `debug.log` only with `logips=1`.
They are labelled "short-lived — Core logs IPs only with logips=1". Turning `logips=1` on would name them all — and
put every peer IP in `debug.log` (see [log-monitoring.md](log-monitoring.md) §8 on removing networking information);
that trade is yours.

### 🖤 blackICE — opens the I.C.E. overview (2026-12-11)
Turning **🖤 blackICE** on applies the high-contrast light theme **and opens the 🖤 blackICE tab first**: I.C.E.'s
quick metrics at a glance, one verdict on top (● ALL CLEAR · ● WATCH · ● ACT). Off = back to the dark theme and the
tab you were on. Tiles (refreshed every 10 s, only while shown, all off the UI thread):

| tile | source | what it says |
|---|---|---|
| 🔗 link · 📻 radio · 📶 gateway | netkeep `link_state`, `iw link`, gateway ping | iface/SSID/band/power-save · signal dBm + PHY rates · gateway avg/max ms, loss |
| ⛔ Wi-Fi drops 24 h | wpa_supplicant journal | disconnect **events** (one drop writes ~3 lines — 141 lines = 46 events on 2026-12-11), time since the last, the main reason |
| 🕸 peers · 🧅 networks · 🌐 reachability · ⏱ latency | Core RPC | out/in · by network · clearnet vs Tor/I2P inbound + IPv6 route · median ping out/in |
| ⇅ bandwidth · ⛓ chain tip · 🏁 announce → tip | `getnettotals` deltas · `getblockchaininfo` · Console block race | live ▼/▲ · height, block age, in step · last block's connect time and first announcer |
| 🔁 netkeep · 🌡 CPU · 🛡 wall · 📜 evidence | systemd user unit · /sys thermal · shield/AIRGAP · .history | watchdog state · temperature · countermeasures · trail size + last peer event |

**Contrast and transparency:** dark ink on #f4f4ef (green #00663a · amber #7a4f00 · red #a1001d · blue #004b82, all
≥ 7:1), black 2 px outlines; frosted tiles — a white veil over the slightly see-through window, tinted ~8 % by each
tile's state. Pure stylesheet colour: no blur, no graphics effect (the HD 3000 heat rule).
**First reading (2026-12-11 09:10 UTC): ● ACT** — 46 Wi-Fi drops in 24 h (inactivity timeouts) on a −72…−74 dBm signal,
CPU 81–82 °C; peers 18 out · 17 in, chain in step, announce → tip 0–1 s. Clearnet inbound 0 (all 17 inbound via
Tor/I2P — the router forward is still pending).

### 📡 Net Log — data back in view (2026-12-11)
The Net Log held its events but showed mostly "—": routine Wi-Fi link samples (~2 a minute) were merged into the table
and, in a long-running app, filled the newest rows the table scrolls to; disconnect lines carry only `peer=N`. Now
routine samples stay out (link *changes* stay in), a disconnect borrows role/transport/client/network/address from
that peer's own connect or inbound event, never-logged short-lived peers are labelled as such, and column widths are
fixed (render 49 → 23 ms on 92 rows). Measured after: address column 0 blank of 87 rows.
