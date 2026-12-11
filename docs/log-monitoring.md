# Log monitoring — reading Bitcoin Core's logs with ₿ANKON

How to watch a running node through its logs: where each log lives, the rules that keep reading it safe, what each
₿ANKON surface shows, how to read the lines you will see most, and what the incidents of December 2026 taught.
The vocabulary of every net-category line is in [reference/core-net-activity.md](reference/core-net-activity.md).

## 1 · The logs and where they live

| log | where | what is in it | bound |
|---|---|---|---|
| **debug.log** | `~/.bitcoin/debug.log` (on SOLID) | Core's own log; with `debug=net` every message to and from every peer | the Console trims it above 1 GB, keeping the newest 64 MB as `debug.log.1` |
| **debug.log.1** | beside it | the newest 64 MB kept at the last trim | replaced at each trim |
| **journald** | `journalctl --user -u bitcoind` | only Core's start/stop since `printtoconsole=0` (it used to mirror every line: 3.5 M lines/day) | cap with `bankon-core-resources.py journal-cap 512` (root) |
| **Console journal** | `journalctl --user -u bankon-console` | the Console's banner, discovery, hygiene trims, favourite re-adds | journald |
| **netkeep journal** | `journalctl --user -u bankon-ice-netkeep` | link samples, drops, roams, degraded / quality-ok edges, reconnect rungs | journald |
| **Console histories** | `bankon-console/.peerhistory`, `.peermap`, `.feehistory`, `.monhistory`, `node-book.json` | per-minute peer efficiency, the per-peer network map, fees, memory, the node book | 2–10 MB each, rotated; git-ignored |
| **Qt evidence trail** | `~/.bankon/.history*` | connectivity events and per-minute bandwidth samples | 5 MB × 20; **wiped on app exit** when I.C.E. *auto-wipe on exit* is on |

## 2 · Rules that keep reading safe

- **Never scan `debug.log` whole.** It reached 8.4 GB on this host. A whole-file `grep` per poll once piled up 4,600
  processes in disk wait, pushed the load to 4,600 and stalled the node (2026-12-04). Every BANKON reader takes a
  **bounded tail**: the Console's `lastLogLines` reads at most 32 MB, its search reads the last 256 MB, the Qt panels
  read 250 lines.
- **Read from the end and follow.** For live watching, `tail -n0 -F` follows the file across trims, and
  `grep --line-buffered` keeps every line flowing.
- **Filter the chatter out.** With `debug=net` most lines are `received:` / `sending` / `got inv` / `Requesting wtx`;
  they are relay, not news.
- **The disk is shared with validation.** On the spinning SOLID disk (random-read ceiling about 75 reads/s), any heavy
  read competes with Core. Keep reads small.

## 3 · Where to look in ₿ANKON

| surface | what it gives you |
|---|---|
| **Overview → log panel** | the live tail, plus the **🩺 diagnostics row** under the buttons: tip and how long ago, the peer that announced it first, announce → connected tip (green ≤ 15 s · orange ≤ 60 s · red beyond), peers out · in, transactions relayed in the window, warnings / unreachable dials / handshake drops. **⧉ Copy · ⬇ Save · ⬇ Export ▾** (1k · 20k · 200k lines) · **sizes ▾** (bytes as logged · KiB · kB) |
| **Logs tab** | the tail with filters (all · peers · blocks · warnings), **whole-file search** (bounded, server-side), runtime **verbosity** (Core's `logging` RPC, no restart), export, sizes ▾ |
| **📡 Net Log tab** | connection events as a table (role, transport, client, network, reason), **peer filter** (address or `#id`) |
| **Geo Map** | right-click a peer → its Logs search or its Net Log events |
| **₿TC.oracle** | network speed (tip vs headers), connection efficiency in/out, fastest peer to a new block, settings compared |
| **Console (web, :8090)** | Logs tab with search, export and the **🧹 Hygiene** accordion (trim · shred net activity · shred on exit) |

Console endpoints (all bounded): `GET /api/node/log?lines=N` · `GET /api/log/search?q=…` · `GET /api/log/export?lines=N`
· `GET /api/blockrace` · `GET /api/peerratio` · `GET /api/hygiene` · `GET /api/node/book`. Details in [server.md](server.md).

## 4 · A live watch from the terminal

The filter used through December 2026: tip updates, first-header announcers, warnings, errors and unreachable dials,
one short line each.

```bash
tail -n0 -F ~/.bitcoin/debug.log \
 | grep --line-buffered -aE "UpdateTip|Saw new (cmpctblock )?header|\[warning\]|\[error\]|Error|error:|Corrupt|Shutdown|Network is unreachable|misbehav|Disk space|No space" \
 | gawk '/\[net\] (received|sending)/ { next } { print; fflush() }'
```

**Keep a single `grep` in a live pipe.** A second `grep` stage (for example `grep -v` to drop chatter) holds the last
line it read until more input arrives, even with `--line-buffered`. Tested 2026-12-10: the `UpdateTip` that follows a
header by under a second sat in the second grep until the next block's header, ten minutes later. Do the exclusion
in `awk` with `next` and `fflush()` instead.

**Overlap watches that expire.** A watch that runs for a fixed time leaves a gap between one ending and the next
starting; on 2026-12-10 block 979,595 fell into such a gap. Start each watch by re-reading a bounded tail and showing
only lines newer than a few minutes ago:

```bash
SINCE=$(date -u -d '-3 min' +%Y-%m-%dT%H:%M:%SZ)
tail -c 8000000 -F ~/.bitcoin/debug.log | grep --line-buffered -aE "UpdateTip|Saw new" \
 | gawk -v since="$SINCE" '$1 < since { next } { print; fflush() }'
```

Healthy output is a pair of lines roughly every ten minutes: `Saw new header … peer=N`, then `UpdateTip … height=…`
within a few seconds.

## 5 · Reading the lines you will see

| line | meaning | act? |
|---|---|---|
| `Saw new header hash=… height=H peer=N` | peer N was the first to announce block H | no — the block race counts these |
| `UpdateTip: new best=… height=H … tx=T … progress=…` | block H connected; `tx` is cumulative (the difference = txs in the block) | watch the gap after the header: seconds is healthy |
| `got inv: wtx … new peer=N` / `have` | a peer offers a transaction; `have` = already in the mempool, not fetched twice | no |
| `Requesting wtx … ` / `sending getdata` | the node asks for transactions it lacks | no |
| `timeout of inflight wtx … from peer=N` | a requested transaction did not arrive in time; Core asks another peer | no, unless constant (a stalled node) |
| `received getdata … sending tx` | the node is serving transactions to a peer (relay) | no |
| `socket no message in first 60 seconds … disconnecting` | a new peer's handshake did not complete in 60 s | **if in bursts aligned with UpdateTip**: validation is holding the chain lock (a slow disk) |
| `socket send error … Network is unreachable (101)` | the route or source address vanished under a live connection | check IPv6 temporary-address rotation, then Wi-Fi drops (§6) |
| `connect() to … failed: Network is unreachable (101)` | a dial with no route at all | many per minute = the link is down |
| `connection attempt to … timed out` with `lastseen=600hrs` | dialling a stale address-book entry | no — the book refreshes itself |
| `pcp: Timeout … Giving up after 3 tries` | the router refuses port mapping | set `natpmp=0` (applied here) |
| `[warning] banlist.dat ignored …` | a 22.x-format ban list | rename it (done: `banlist.dat.v22.bak`) |
| `Verifying blocks…` / `Loading … mempool transactions` | start-up; RPC answers `-28` and stalls until done (≈ 30 min for a 76 MB mempool on SOLID) | wait |

## 6 · What the December 2026 incidents taught

- **4 peers (12-09):** the logs showed ~26,000 `connect() … Network is unreachable` over two days. Cause: ethernet with
  no carrier, Wi-Fi with powersave on dropping every few minutes, and the netkeep watchdog crash-looping on every drop.
  Read the link (`ip -br link`, NetworkManager journal, netkeep journal) before blaming Core.
- **More peers did not speed the node up (12-09):** the log showed blocks already downloaded but connecting at 2–3 min
  each, and bursts of 60-second handshake drops at each UpdateTip. Cause: the UTXO database on a spinning disk at its
  random-read ceiling. The diagnostic: `/proc/diskstats` busy % near 100 while synced.
- **IPv6 drops (12-10):** three IPv6 peers lost within a minute with `socket send error … unreachable` while both
  routes stayed up. Cause: the kernel retired its temporary IPv6 address. Fix: prefer the stable address
  (`ipv6.ip6-privacy 1`).
- **Recovery reads as relief:** after each fix the watch returned to a header and a tip every ten minutes, connected in
  about a second (`Saw new header … 06:18:14` → `UpdateTip … 06:18:15`).

Full write-ups: [operations.md](operations.md) (incidents, hygiene, peer efficiency), [ICE.md](ICE.md) (netkeep,
Wi-Fi handlers, IPv6).

## 7 · Precision and privacy

- **Time precision.** Core writes whole seconds unless `bitcoin.conf` has `logtimemicros=1`, so log-derived durations
  are whole seconds. Local measurements (monotonic clocks, nanosecond CPU counters) are finer; right-click the Σ button
  for seconds · ms · µs.
- **Privacy.** `debug=net` records the addresses of every peer. Bound it (the Console trims it), and shred it when that
  matters: the Console's **🔥 shred network activity + log**, or **shred on exit** for the network-detail logs (coreutils
  `shred`, off by default). The Qt evidence trail is wiped on exit when *auto-wipe on exit* is on.

## 8 · Best practice — removing networking information (delete by default, shred as the option)

Networking information here means **who this node talked to**: peer addresses and ports, when, how much, over which
network. It is in `debug.log` (with `debug=net`), the Console's `.peermap*`, `.peerhistory`, `node-census.json` and
`node-book.json`, and the Qt evidence trail `~/.bankon/.history*`. Core's own `peers.dat` and `anchors.dat` hold
addresses too; Core needs them to reconnect, so BANKON never removes them.

**The sane default is bounded retention, then plain delete** — not shredding everything all the time:

| store | default | why |
|---|---|---|
| `debug.log` | **trimmed** above 1 GB to the newest 64 MB (`debug.log.1`) | Core never shrinks it while `debug=net` is on |
| Console network-detail logs | **keep, bounded** (2–10 MB each) | the 48 h peer history and the node book are what the comparisons and the fast-peer updater read; deleting them at every restart throws the measurement away |
| Qt evidence trail | **delete on exit** (I.C.E. *auto-wipe on exit*) | it is a convenience record; the Console keeps the measurements |

**Options, three choices** (Console → Logs → 🧹 Hygiene, or `POST /api/hygiene/shred-on-exit {mode}`):

- **keep** — bounded, the default.
- **delete on exit** — plain unlink of the network-detail logs when the Console stops. Fast; the data is gone from the
  filesystem, but its blocks stay on the disk until overwritten.
- **shred on exit** — coreutils `shred -u -z -n 3` (Debian's own tool): overwrite passes, a zero pass, then unlink.
- One-off, any time: **🔥 shred network activity + log** (the Console, the Qt I.C.E. evidence panel, the GTK ICE row) — it
  also rotates the net lines out of `debug.log` and shreds them.

**What shred can and cannot promise** (from the coreutils `shred(1)` manual): overwriting in place is effective on a
spinning disk with a filesystem that writes data in place — the SOLID drive is a spinning ext4 disk, so it applies there.
It is **not** guaranteed on journaling modes that journal data, on copy-on-write or log-structured filesystems (btrfs,
ZFS), on compressed filesystems, or on **SSDs and flash**, whose wear-levelling writes new blocks elsewhere and leaves the
old ones until the drive erases them. On those, the honest tools are full-disk encryption (destroying the key) or the
drive's own secure-erase. The live `debug.log` is held open by bitcoind, so it is **truncated, never shredded**: its old
blocks remain until the filesystem reuses them.

**Recommended routine:** leave the defaults (bounded, delete Qt on exit); when the record itself is sensitive — before
lending or selling the disk, after a sensitive session — run **🔥 shred network activity + log** once; if you never want
the Console's network detail to outlive a session, set **delete on exit** (or **shred on exit** on the spinning disk).

## 9 · What a healthy synced node looks like — the overnight watch, 2026-12-10 → 11
Measured from the live watch above (§4), blocks 979,517 → 979,657, 134 of them with both a first-header and an
UpdateTip line seen:

| measure | value |
|---|---|
| header → connected tip | median **0 s** (same second) · 90 % within **2 s** · 120 of 134 within 1 s |
| slower blocks | 4 over 5 s (8, 16, 30 s and one more) — validation pauses on the spinning disk, not the network; the log goes fully silent while Core holds the chain lock |
| first announcers | peer 296 (`dnsseed.bluematt.me`, manual seed, IPv6) 78 · peer 167 34 · peer 1310 (an outbound peer Core found itself) 7 · 1705 4 · 297 3 · 42, 106 (promoted), 143 2 each |
| gaps | the longest wait for a block was 52 min (979,527 → 979,528) — network luck; blocks = headers throughout, so the node was never behind |
| events worth a look | one IPv6 drop of the top announcer (04:23:07, back at 04:23:08); one failed IPv6 dial; no warnings or errors |

**How to read it:** the gap between the header line and the UpdateTip line is the node's own speed; the time between
blocks is the network's. A long silence with blocks = headers is healthy. A header with no UpdateTip for more than a
minute, or a silent log with peers dropping, is the node — look at the disk first (§6).

**Note:** the Console's `/api/blockrace` reads the same bounded log tail, so with `debug=net` it remembers well under an
hour of blocks (3 on 2026-12-11). For a longer record keep the live watch's output, as above.
