# Operations

## The launcher
```bash
bankon up           # detect (or START) Core → start WaaS + Console
bankon waas         # WaaS ONLY — wallet service standalone, decoupled from diagnostics
bankon console      # diagnostics Console ONLY, decoupled from the WaaS
bankon offline      # the fully air-gapped signer (no network; @scure vendored locally)
bankon status       # node sync %, peers, service health
bankon stop         # stop BANKON services (node keeps running)
bankon doctor       # environment checks (+ datadir location)
bankon datadir      # locate .bitcoin datadirs; adopt the largest if ~/.bitcoin is broken
bankon install-core # one-click verified Bitcoin Core v31 install
bankon qt           # native Qt diagnostics UI (also ensures Core is up first)
```

**Core auto-start.** `bankon up` and `bankon qt` now *start* Bitcoin Core if it isn't running
(they no longer just warn). Because the datadir lives on an external drive (`~/.bitcoin` is a
symlink), `start_core` first verifies the datadir is mounted, then launches `bitcoind` and waits
up to 90 s for RPC. It retries the launch a few times because the datadir `flock` can linger for a
few seconds after a previous `bitcoind` exits ("Cannot obtain a lock" on an immediate relaunch).

**Datadir discovery.** If `~/.bitcoin` is missing or a dangling symlink, `bankon datadir` (and the
`up`/`qt` startup path) searches `/media`, `/mnt`, `/run/media`, and `$HOME` for `.bitcoin`
directories, ranks them by chain size (counting `blocks/blk*.dat` files — fast even on a USB drive,
unlike `du` over ~800 GB), and adopts the **largest**, repairing the `~/.bitcoin` symlink to point
at it (it never clobbers a real directory).

**GTK launcher (the ₿UTTON).** `bankon-launcher.py` is a one-window GTK3 control: a big START
₿ANKON button (green, with an inner red Stop pill while running), a small Bitcoin-Core control
(start / graceful stop), an ICE control, a complete **Uninstall** (`bankon-uninstall.sh` — removes
the whole tree and desktop entries but never touches Core, the blockchain, or wallets), and live
**₿ANKON + Bitcoin Core log accordions** that fully reclaim window space when collapsed.

- **View modes** — a switcher row (`📱 S · 🖥 M · 📺 L · ⛶ full`) visible in *every* view, one
  layout per kind of device: **S mobile** = one thumb-wide column (≤ 390 px), 44 px tap targets,
  the essential buttons only (logs/tools hidden); **M desktop** = buttons, tools and the collapsed
  log accordions at natural size (launch default); **L television** = a 10-foot layout — type and
  targets scale with the screen height (1080p = 1×, 4K = 2×, a 768-px laptop ≈ 0.7×), both logs
  open, the window takes ~¾ of the screen, centred; **⛶ full** = true fullscreen on *whatever*
  device it lands on, borrowing S/M/L typography from the screen width (< 700 / < 1600 / ≥ 1600 px).
  The switcher stays in every view, so 📱/🖥/📺 always bring it back down.
- **Log tools** — each accordion has `⧉ Copy` (visible log → clipboard) and `S / M / ⛶` per-log
  sizes; a **🔅–🔆 opacity slider** fades both panels (transparency primary, brightness a minor
  augment; the log background is pinned dark so it can never white-out).
- **⚓ DOCK / 📞 CALL** — window choreography via `wmctrl`: DOCK sends the ₿UTTON beside the
  ₿ANKON (Overview) window; CALL moves the Overview to the ₿UTTON's position, raises it, opens
  the web Console, then docks the ₿UTTON alongside (starts ₿ANKON first if it isn't running).

## Run as background services (user systemd)
```bash
~/bankon-tools/systemd/install-units.sh
systemctl --user enable --now bitcoind.service
systemctl --user enable --now bankon-waas.service bankon-console.service
loginctl enable-linger $USER          # survive logout
journalctl --user -u bankon-waas -f   # logs
```
Note: `bitcoind.service` runs the node in the foreground (`-nodaemon`); don't also run
`bitcoind -daemon`.

## Health monitoring
```bash
bankon-monitor.sh                       # one-shot: node/peers/disk/sync-stall/services
systemctl --user enable --now bankon-monitor.timer   # every 15 min
```
Thresholds via env: `BANKON_MIN_PEERS` (3), `BANKON_MIN_DISK_GB` (5). Exit 1 + a `WARN:`
log line on any issue; detects a stalled tip across runs.

## Diagnostics
```bash
bankon-diag.sh           # scientific report: chain, index quality, block metrics
bankon-diag.sh --deep    # + verifychain + gettxoutsetinfo (heavy; avoid during IBD)
```
Or use the Console (http://127.0.0.1:8090) for the interactive version.

## Multi-node (full + pruned)
```bash
bankon-nodes.sh init-pruned     # write the pruned node config (RPC 8342 / P2P 8334)
bankon-nodes.sh start pruned    # begin its IBD (shares bandwidth/CPU with the full node)
bankon-nodes.sh status          # both nodes side by side
# Point the WaaS at the pruned node:
export BITCOIN_RPC_URL=http://127.0.0.1:8342
export BITCOIN_COOKIE=<pruned-datadir>/.cookie
```
The pruned node's datadir needs ~14 GB (chainstate ~12 GB + 2 GB blocks). On this host
the local disk must be freed first (see ROADMAP Phase 1).

## Prune-size control
```bash
bankon-node-mode.sh default            # show plan for prune=2048 (dry run)
bankon-node-mode.sh min|generous|full  # other tiers
bankon-node-mode.sh default --apply    # edit bitcoin.conf (backup made first)
```
`prune` is mutually exclusive with `txindex`. Full → pruned is in-place; pruned → full
needs a full redownload. Details + security analysis in [../PRUNING.md](../PRUNING.md).

## Events / webhooks
```bash
BANKON_WEBHOOKS="https://you.example/hook" node bankon-waas/events.mjs
```
Polls for new blocks and per-wallet transactions, POSTs JSON events. ZMQ is the
low-latency upgrade (enable `-zmqpubhashblock` and swap the poll for a subscriber).

## ⚙ Core resource dial (launcher slider · I.C.E. · CLI)

One dial decides how much of this machine ₿itcoin Core may use. It lives on the launcher as a
five-stop slider under the log-opacity slider, and the same backend is what I.C.E. turns when it
backs the node off for heat.

| stop | name | live, at once | written to `bitcoin.conf`, applied on restart |
|---|---|---|---|
| ⏸ | pause | 1 core · CPU 25 % · **network paused** | dbcache 300 · par 1 · 8 peers · mempool 50 MB · upload 20 MB/day · 4 RPC threads |
| 🐢 | quiet | 1 core · CPU 40 % | dbcache 450 · par 1 · 16 peers · mempool 100 MB · upload 200 MB/day |
| ⚖ | balanced | 2 cores · CPU 60 % | dbcache 1024 · par 2 · 40 peers · 8 RPC threads |
| 🚀 | normal | 3 cores · CPU 85 % | dbcache 2048 · par 3 · 80 peers · 16 RPC threads |
| 🔥 | full | all cores · no cap | **your own values** — the block is removed and the originals restored verbatim |

- **Live levers** need no restart and no root: CPU affinity (`taskset` over every bitcoind thread),
  `CPUQuota` on the user unit, and `setnetworkactive` at ⏸. The CPU quota needs the `cpu` cgroup
  controller delegated to your user slice, which Ubuntu does not do by default. One-time, as root:
  `pkexec ~/bankon-tools/bankon-core-resources.py enable-cgroup` (writes a `user@.service` drop-in
  so it survives reboots). Until then the dial shows `quota n/a` and relies on affinity.
- **Conf levers** are a managed block at the end of `bitcoin.conf`. ₿itcoin Core takes the *first*
  value of a repeated option, so your originals are moved into `# bankon-core-resources moved:`
  comments and put back when you slide to 🔥. `MemoryHigh` on the unit follows the dbcache.
  The launcher shows `↻ restart to apply conf` and an **↻ apply** button that restarts the node.
- **CLI:** `bankon-core-resources.py get | set N [--live-only] [--restart] | restart | enable-cgroup`.
  State: `~/.config/bankon/core-resources.json` (level, the original conf values, pending restart).
- **I.C.E.** only ever uses `--live-only`: autonomous backoff never rewrites `bitcoin.conf`.

Why this exists (2026-12-04): the console was spawning `grep UpdateTip debug.log | tail -1` on
every poll against a 7 GB log on a USB disk; 4,600 greps piled up in disk-wait, the load average
hit 4,600, the CPU sat at 95 °C under the kernel's idle injector and the node fell 230 blocks
behind. Every console log read is now a bounded in-process tail (`lastLogLines`, ≤ 32 MB), and
this dial is the operator's lever when the machine itself is the bottleneck.

### 🕸 Peer profiles (same tool)

```
bankon-core-resources.py peers                      # state: override · profiles · effective · pending
bankon-core-resources.py peers set 64               # or minimal | lean | default | wide | max | 1–512
bankon-core-resources.py peers set 8 --blocksonly   # hyper-efficient; blocks + own txs still work
bankon-core-resources.py peers default [--restart]  # back to your own maxconnections
```
Lowering disconnects the excess live (inbound first); raising takes a restart (`restart`). The override
is written into the managed block together with the dial level and wins over it. See docs/ICE.md §B4.

## 🧹 Logs — bounded by the Console, mirrored nowhere

*The full guide to reading the logs, and removing networking information, is [log-monitoring.md](log-monitoring.md).*

Two things made the logs grow without bound on this host (found 2026-12-05):

1. **`debug.log` is not bounded while `debug=net` is on.** Core's `shrinkdebugfile` only runs at
   startup and only *without* `-debug`; the file reached **8.4 GB**. The Console now rotates it:
   when it exceeds `BANKON_DEBUGLOG_MAX_MB` (1024) it keeps the newest `BANKON_DEBUGLOG_KEEP_MB`
   (64) as `debug.log.1` and truncates the live file in place — copytruncate, like logrotate;
   bitcoind's append descriptor keeps writing at the new end. Hourly check + one at startup. Every
   log reader (sync tip, exports, the Net Log) falls back to `debug.log.1` right after a trim.
2. **`bitcoind -nodaemon` also prints every line to stdout**, so journald held **4.1 GB** of
   duplicate log (3.5 M lines/day) on the root disk. `printtoconsole=0` is now in `bitcoin.conf`
   (applied by the Core restart of 2026-12-06 00:26 MST — the journal has received **zero**
   bitcoind lines since). Cap and vacuum the journal once, as root:
   ```bash
   pkexec ~/bankon-tools/bankon-core-resources.py journal-cap 512   # SystemMaxUse=512M drop-in + vacuum
   ```

`GET /api/hygiene` shows every bounded store; the Console's Logs tab has the **🧹 Hygiene**
accordion (✂ trim · 🔥 shred network activity), the Qt I.C.E. evidence panel and the GTK ICE
datadir row carry the same 🔥 shred.

## ⚙ Host CPU throttle — what the kernel is doing, and your three choices

`bankon-core-resources.py cpu` reports the host's processing power exactly as sysfs exposes it:
`intel_powerclamp` **idle injection %** (the thermal governor force-idling every core — this is
what reads as "100 % CPU" in `top` when the package is hot), the **cpufreq cap** and live MHz, and
bitcoind's own consumption from `/proc` (CPU % of one core / of the host, RSS, threads). The Qt
Overview's **processing power** tile shows it live; clicking the tile offers the three caps —
`cpu set 60 | 80 | 100` (cool · balanced · full, the default) via polkit, written to every core's
`scaling_max_freq`. The Core dial (above) is the lever for *bitcoind's* share; this is the lever for
the *machine*.

## ↻ Console restart — what the logs show (observed 2026-12-06)

```bash
systemctl --user stop bankon-console     # exit: "Stopping…", "Stopped…", "Consumed Ns CPU time" — SIGTERM, no error lines
systemctl --user start bankon-console    # startup: the banner line, then "[rageBTC] datadir discovery: N found in …ms"
journalctl --user -u bankon-console -o short-iso --since -10min
```

- **Exit** is immediate and silent: the unit is `Type=simple`, systemd sends SIGTERM, the process
  ends with `code=killed, signal=TERM`, port 8090 is released at once. No shutdown hook is needed —
  every store the console writes is append-only JSONL or a whole-file rewrite, so a kill mid-write
  loses at most one line.
- **Startup** prints one banner line, then the datadir discovery result (~15–20 s on this host: it
  probes external volumes). Cache warmers start immediately; the hygiene check runs 90 s in (it logs
  only when it rotates). A `[console] route … failed` or `unhandledRejection` line is the thing to
  look for — none appeared.
- **`/api/health` reads `busy`** for a while after a start that coincides with Core's own warm-up:
  Core answers `-28 Verifying blocks…` (HTTP 500), the rageRPC breaker backs off (18 s → 34 s …) and
  serves cache, and the pill flips to `running` when Core finishes. `/api/synctip` is log-based and
  answers immediately — including right after a debug.log trim (it reads `debug.log.1`).
- **Other user units are visible in the same journal.** The restart surfaced `algorand.service`
  crash-looping (restart counter 67,135: `/home/luvai/algorand-node/algod` does not exist) and
  `algorand-dashboard.service` failing — not BANKON, but a journal flood and a CPU tick every few
  seconds; `systemctl --user disable --now algorand algorand-dashboard` stops it.

## ⛓ Bitcoin Core keeps running when the UI is off (the option)

Keeping ₿itcoin Core up to date is part of the purpose of the diagnostics, so the node is **not**
tied to any BANKON surface: `bitcoind.service` is a user unit with `loginctl enable-linger` on, it
starts at boot and survives logout; `bankon stop`, closing the Qt app, the GTK ₿UTTON's STOP and
the Console's own restarts all leave it running. The choice is explicit:

- **Qt 🛠 Admin popup → "⛓ keep ₿itcoin Core running when ₿ANKON closes"** — ON by default
  (QSettings `core/keepalive`). OFF = closing the app runs `systemctl --user stop bitcoind`
  (RPC `stop` as the fallback).
- **CLI:** `bankon stop` keeps Core; `bankon stop --core` stops it as well.

## 🩺 Incident 2026-12-09 — 4 peers, Wi-Fi bouncing, ethernet dark, autoconnect dead

What the logs showed, and what was fixed:

- **Ethernet `eno1` had no carrier since the 2026-12-01 power-outage reboot** (`Link detected: no`,
  one carrier change since boot). Its NetworkManager profile already autoconnects; no software can
  raise a link with no electrical signal — reseat the cable or check the switch/router port, and NM
  brings it up by itself.
- **So the node rode Wi-Fi at −70 dBm across two mesh access points**, with powersave on: 33–51
  supplicant disconnects and ~150 DHCP losses a day on 12-07 and 12-08. Every loss removed the route,
  and the node logged ~26,000 `connect() … Network is unreachable` dials. Average peers fell from 31
  (12-07) to 16 (12-08) to under 1 (12-09). Fix: `802-11-wireless.powersave = disable` on the
  "Auto Range" connection (applies at its next reconnect).
- **I.C.E. netkeep — the autoconnect watchdog — was crash-looping**: `bool(...).startswith` on the
  link-DOWN path, so it died on every drop, exactly when it should retry (first crash 2026-12-05,
  33,039 restarts, each one appending a `service-start` event to `.history`). Fixed in
  `ice_netkeep.py`; it now stays up through drops and runs its reconnect ladder.
- **Core's RPC server was wedged** (`getnetworkinfo` > 60 s), and the unit's `ExecStop=bitcoin-cli stop`
  hung on it for the whole 10-minute stop timeout before systemd's SIGTERM did the clean shutdown.
  The unit now stops Core by signal (`KillSignal=SIGINT`, no ExecStop) — the same graceful shutdown,
  independent of RPC.
- **The Peers·load averages were starved**: the loader took the newest N records of every kind, and
  the failure/restart floods pushed the per-minute samples out. It now reads every segment, samples only.
- **maxconnections 256** applied at the operator's request (2026-12-09 21:23). Outbound stays Core's
  ~10 automatic + manual peers; the extra headroom is inbound. Peers·load now shows, per setting,
  **cost ×, peers × and efficiency against the long-run average (= 1.00)** and a live last-hour line —
  read 256 off that, not off a guess.

### Why more connections did not accelerate the node (the 21:23 restart's log)

Read from the startup log after the restart at 04:23:54Z (21:23 MST):

- **Blocks were already on disk; connecting them was the bottleneck.** The block file held heights up to
  979505 while the tip loaded at 979447 — about 55 blocks downloaded but not connected. Each then took
  **2–3 minutes** to connect (UpdateTip 04:27:21, 04:30:37, 04:32:12, 04:34:34, 04:38:20 …).
- **The SOLID drive is a spinning USB disk at its random-read ceiling**: measured **97 % busy at 74
  reads/s**, with bitcoind's validation thread in disk wait. The UTXO database (chainstate, 11 GB) is
  read at random for every input of every block and of every relayed transaction. More peers relay more
  transactions → more random reads → *slower*, not faster.
- **The network threads starved behind it.** From 04:25:20 to 04:34:34 nothing but UpdateTip was logged;
  then every peer was dropped in the same second with *"socket no message in first 60 seconds"* — the
  message handler could not answer its own handshakes while validation held the chain lock. RPC
  (`getnetworkinfo`, `getpeerinfo`) blocked for the same reason.
- **Stale address book after two days of dead links**: dials to entries last seen 112 h and 32,985 h ago
  timed out one by one; the DNS seeds wait 300 s by design. This refills by itself once the link holds.
- **Noise, removed:** the router refuses PCP/NAT-PMP (IPv4 *connection refused*, IPv6 *timeout ×3* per
  address, every 5 minutes) → `natpmp=0` (inbound comes via Tor, I2P and IPv6 anyway); the 22.x
  `banlist.dat` Core warns about → renamed `banlist.dat.v22.bak`.

**What was done:** resource dial queued at **level 3 (dbcache 2048, par 3)** for the next restart — more
of the UTXO set held in RAM means fewer seeks; live, Core's affinity rose to three cores. The node was
**not** restarted mid-catch-up: a restart throws the warm cache away and re-imports the 76 MB mempool.

**The structural fix is the operator's decision:** the internal SSD has 66 GB free and the chainstate
is 11 GB. Moving `chainstate/` alone to the SSD (symlinked from SOLID) would remove the seek ceiling
— but the standing rule is that `.bitcoin` lives entirely on SOLID (see the 2026-11-28 disk-full crash
loop for why). Until then, the honest answer to "256 peers?" on this hardware is that inbound peers cost
disk seeks this node does not have to spare; the BTC.oracle's **optimal in : out** reading shows the
reciprocity point from live numbers.

### The 05:08–05:14Z log — catch-up accelerating, and the churn that was left

- **Block connect time is falling as the cache warms:** 172 s → 130 → 187 → 98 per block just after
  start, then 49, 44, 40, 31 s (median 46 s over the last 19) as the in-memory UTXO cache grew from 2 MiB
  to 33 MiB. The tip moved from 979455 to 979479 in about 35 minutes and is closing the gap.
- **The batches of *"socket no message in first 60 seconds"* line up with UpdateTip** (05:11:34, 05:13:07):
  while a block connects, the message handler waits, so peers that arrived in that window miss the 60 s
  handshake and are dropped. Same cause as before; it shrinks as blocks get faster.
- **The *"timeout of inflight wtx … from peer=42"* lines** are transactions requested during a stall and not
  received in time; Core simply asks another peer (peer=39 in the next line). Harmless.
- **Nine DNS-seed hostnames were `addnode=`** ("so we never sit at 0 connections again"). Each resolved to one
  random node, held a manual slot (Core allows 8) and was re-dialled every minute — most of the
  *"trying … (manual) to seed.…"* / *"socket closed"* churn. Converted to `seednode=` (asked once for addresses;
  Core already queries the same seeds with `dns=1`). Backup `bitcoin.conf.bak-20261209221622`; revert by
  changing `seednode=` back to `addnode=`.
- **PCP lines at 05:11 are expected**: `natpmp=0` applies at the next restart, together with the dial's level 3
  (dbcache 2048, par 3) and the seednode change. No restart was forced mid-catch-up.

## 🏁 Peer efficiency, block race and the peer trial

- **Always measuring.** The Console samples `getpeerinfo` every minute (in/out counts, per-direction rates,
  chain-moving share, ping, reciprocal inbound count) into `.peerhistory` (≈ 2 MB, 48 h) and a compact
  per-peer **network map** into `.peermap` (≤ 5 MB + one rotated segment). Every sample is tagged with the
  configured `maxconnections` (and the trial arm, when one runs), so `GET /api/peerratio` compares settings
  on this node's real traffic. `GET /api/blockrace` names the peer that announced each block first and how
  long the node took to connect it (2026-12-10: 3–11 s once synced, 40–450 s during the catch-up).
- **What Core allows.** Outbound is ≈ min(10, maxconnections) automatic (8 full-relay + 2 block-relay) plus at
  most 8 manual (`addnode`); everything above that is inbound. "256 out" is not possible in stock Core.
- **The live maximum is 256**, with room to grow: the resource tool accepts any value up to 8192 and has a
  🌐 `global` profile (2048) — Core raises its own fd limit (hard limit 1,048,576 here); the growth is inbound.
- **The trial (manual start).** `bankon-core-resources.py peers trial start [--hours 6]` steps through five arms —
  256 · 64 · 4:1 out:in (`maxconnections 14`, ≈ 10 : 3) · minimal 1:1 (`21`, ≈ 10 : 10) · max outbound ≈ 18
  (256 + the 8 fastest measured peers via `addnode`) — restarting Core at each arm, then restores the operator's
  setting; `peers trial status | stop`. `systemd/bankon-peer-trial.{service,timer}` advance it every 10 min once
  installed (`cp systemd/bankon-peer-trial.* ~/.config/systemd/user/ && systemctl --user enable --now bankon-peer-trial.timer`).
  Not installed by default: it restarts the node once per arm (each restart re-imports the mempool, ~30 min of stalls).
- **Shred on exit (option, OFF by default).** Hygiene accordion → *🔥 shred the network-detail logs on exit*, or
  `POST /api/hygiene/shred-on-exit {on:true, passes:3}`: `.peermap*`, `.peerhistory` and `node-census.json` are
  destroyed with coreutils `shred -u -z -n 3` (Debian's own tool) only when the Console stops.

## 📒 The node book — fastest and most recent nodes (2026-12-10)

The Console records every node this node connects to (`node-book.json`, git-ignored): best and average ping, minutes
seen, first-block announcements, bytes received, how it was reached. **Capacity 4096** by default; full → the stalest,
then slowest, are evicted. The **preferred list** is the fastest N dialable nodes, N = `maxconnections` (256 now) unless
set — so it follows the preferred node count up and down. Seed-hostname peers are stored under the IP they actually
reached. The fast-preference updater (*/api/node/fastpref*, OFF by default — its rotation drops a peer each cycle)
tops up from this list first. Qt: ☰ → Tools → **📒 Node book** (fastest / recent, show N, preferred, store).

## 📶 Bandwidth and peer settings — assessment 2026-12-11 (26.5 h at maxconnections 256)
| measure | value |
|---|---|
| peers | 31 now: 18 out (8 full-relay · 2 block-relay · 8 manual) · 13 in; 6 h average 18 out · 15 in |
| traffic since start | 0.52 GiB received · 1.00 GiB sent → about 1.5 GiB/day |
| average rate | 5.7 KiB/s down · 11.0 KiB/s up (last hour 6.8 · 11.1) |
| who carries it | the top manual seed (petertodd) 26 % of bytes, mostly blocks and transactions *to* us; inbound peers 27 %, mostly data we serve them |
| efficiency (block bytes ÷ all bytes) | out 1.8 %, in ~0 % — normal for a synced node: almost all traffic is transaction relay |
| networks | onion 17 · ipv4 11 · i2p 2 · ipv6 1; Tor raises median ping (513 ms over 6 h) but the first announcers are clearnet peers |
| block arrival | header → connected tip in ≤ 1–2 s for almost every block; rare 8–30 s pauses are disk validation (chainstate on the spinning disk) |

**Reading.** 256 maximum connections cost little: inbound settled near 15, upload is about 1 GiB/day, and the cost relative
to the earlier setting is 1.05×. Upload is double download because the node serves its inbound (mostly Tor) peers —
that is the node contributing to the network. Seven inbound peers had sent under 200 KB in over an hour: listeners
or crawlers, harmless with 225 free slots.

**Settings.** Keep maxconnections 256. Optional, your decision: `maxuploadtarget` (for example 5000 MiB/day) caps what
inbound peers can pull over Wi-Fi — at today's ~1 GiB/day it would not bite. The structural speed-up remains
chainstate on the SSD (your rule keeps the datadir on SOLID). Reconnecting ethernet would steady the link.
**Watching it:** Console `/api/peerratio` (per-minute rates, efficiency, settings compared) · ₿TC.oracle network tiles.

### ₿locks tab showed 4 blocks (fixed 2026-12-11)
`/api/recentblocks` read recent blocks only from `UpdateTip` lines in a bounded tail of `debug.log`. With `debug=net`
that tail covers under an hour, so it held 4 blocks. It now fills to the requested count by walking back with
`getblockheader` from the oldest logged block — in-memory headers that already carry the tx count — cached by hash
(fetched once, 4,096 kept), at most 220 per request and stopped on the first RPC error. Measured: 100 blocks contiguous,
all tx counts, 0.12 s cold / 0.01 s warm; 200 (the maximum) contiguous. The response's `walked` field says how many
headers that request fetched.
