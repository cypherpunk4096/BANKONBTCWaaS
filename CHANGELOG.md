# Changelog

All notable changes to the BANKON tools monorepo. Component versions are independent:
**bankon-vault** (`bankon_vault.core.VAULT_VERSION`), **bankon-ord** (`bankon_ord.__version__`),
**bankonOS installer** (`bankonos/install.sh`).

## 2026-12-06 — bounded logs · host throttle · the Geo Map and price as modules · the chart desk

- **Logs clean up after themselves.** The Console rotates `debug.log` above 1 GB (newest 64 MB kept
  as `debug.log.1`, live file truncated in place), `GET /api/hygiene`, ✂ trim, 🔥 **shred network
  activity + log** (Qt I.C.E., GTK ICE, web Logs tab). `printtoconsole=0` stops the `-nodaemon`
  journald mirror (was 3.5 M lines/day, 4.1 GB); `bankon-core-resources.py journal-cap` caps it.
- **Processing power.** `bankon-core-resources.py cpu` (intel_powerclamp idle injection, cpufreq cap,
  live MHz, bitcoind's own share) + `cpu set 60|80|100`; `/api/system` carries `throttle` + `core`;
  Qt Overview tiles show it and open their **three choices** on click.
- **Modules:** `geomap.py` (the world node explorer with a host contract) and `pricecard.py`
  (one shared feed; toolbar 🪙 chip, drag it onto any tab to pin a card). Geo Map: zoom 0.6–8× with
  level of detail, flat-map zoom + pan, motion-mapping API, 5 s live flow so comets follow actual
  traffic, 🌐 +globe extracts the world as a resizable ball.
- **Chart desk** (`chartdesk.py` + `ta.py`): 💾 runway · 🪙 ₿ price (every CoinGecko free-tier
  option) · ⛽ fees · 🕸 network, with EMA ribbon, Bollinger, volume, MACD, RSI, crosshair readout,
  wheel zoom, drag pan. Export menu = last 1k / 20k / 200k lines, labelled.
- **⛓ keep ₿itcoin Core running when ₿ANKON closes** — explicit option (default ON); `bankon stop --core`.
- **Docs:** quantum posture — continued CP2048-QR compliance stated honestly (docs/security.md).
- **2026-12-09 incident:** netkeep crash-loop fixed (autoconnect alive through drops); Wi-Fi powersave off;
  bitcoind unit stops by signal; Peers·load evidence de-starved + efficiency vs average; why more peers did not
  help (spinning-disk seek ceiling, 97 % busy at 74 reads/s) documented; natpmp=0; dial level 3 queued.
- **🔬 Single-connection test (₿TC.oracle):** 1 in · 1 out — speed, ping, busiest messages, great-circle bearing + distance, all at 18 dp (mpmath; GeoIP radius stated).
- **Launcher docking:** double-click the title = small mode docked + directions; drag-and-drop to footer · under (full width, widen to the screen edge) · left · right · top; ⇲ diagonal corner resize.
- **Launcher ↔ console:** sticky ⚓ DOCK (follows moves/resizes, drag away to undock, remembered); 🖥 + console on the brightness↔blackness slider (opacity floor 40 %); readable right-click menus; live bankon.log with its age; one launcher and one console at a time; the app keeps its own successful-boot record (boot/last-good-boot.log, 5 kept).
- **🖤 blackICE opens the I.C.E. overview:** 15 high-contrast frosted tiles (link, radio, gateway, drops as events, peers, networks, reachability, latency, bandwidth, tip, announce→tip, netkeep, CPU, wall, evidence) + one verdict.
- **📡 Net Log shows its data:** routine link samples out, disconnects filled from the peer's own connect event, fixed widths.
- **I.C.E. evidence table:** every row names its address or source (disconnects looked up by peer number, samples labelled), newest first, peers · samples · all filter.
- **Flat map: drag to move with wrap** east–west (true) and north–south (marked repeat); zoom + position kept across refreshes; double-click = whole world.
- **docs/log-monitoring.md §9:** what a healthy synced node looks like — the overnight watch (134 blocks: median 0 s header→tip, 90 % ≤ 2 s; first announcers).
- **₿locks tab: all requested blocks** (was 4 — the log tail held under an hour with debug=net); Console fills by cached header walk-back.
- **Geo Map — direction colours:** dots and arcs blue = dialled out, violet = dialled in; comets stay orange = data IN, green = data OUT; verified 33/33 against Core.
- **Geo Map — every connection shown** (flat map was 20/24, globe 8/24; now all, with a ✓ shown N of N line); **🌐 allnodes** Bitnodes-style census (off by default), connected peers ringed over the cloud; live-watch filter fix (a second grep held lines).
- **Geo Map:** ₿ price and 🏠 node cards fold to one line and dock into the top menu (own row, dynamic width, fields drop by priority); GEOmap.oracle accordion; **flatearth shows every connection** (Tor/I2P band was off-scene) and a **📜 scroll** style; sharper button shading.
- **docs/log-monitoring.md:** where every log lives, safe bounded reads, each surface, a live watch, the common lines explained, the incidents, and best practice for removing networking information. Console exit option is now **keep (default) · delete · shred**; the node book counts as network detail.
- **mempool accordion:** click opens · first double-click folds · double-click folded / hold / ⤴ → back to its tab; lowercase title.
- **Chart desk:** peek zoom (hold · two-finger · pinch, springs back after release); paints 7× faster (decimation, cosmetic pens, cached layer — crosshair no longer stalls the app). **Time precision** setting: s · ms · µs.
- **Mempool docks into the Node tab** (⤴ / double-click / hold returns it to its tab; double-click / hold its tab name docks it). **Oracle:** ₿ price on the hour (change, range, σ) from the shared feed; 🌍 GEOmap.oracle option.
- **Chart desk, TradingView quality:** lightweight-charts techniques re-implemented (ticks, weighted time axis, candle geometry, crisp pixels, axis-label crosshair, last-value line, right offset, persistent legend); studies only on price and only with enough data; page dropdown; network page from the Console's peer history.
- **CPU in nanoseconds** (schedstat, all threads, 18 dp) in the resource tool, the Console and the Overview. **Geo Map price isolation** (lazy price client).
- **Note:** offscreen test runs had been closing a full app instance, and its 'auto-wipe on exit' deleted ~/.bankon/.history; tests now use a scratch history dir.
- **📒 Node book:** every connected node recorded (store 4096), preferred list = fastest N following maxconnections, last-256 view, first-block wins, seed hostnames keyed by real IP; updater top-ups prefer it; Qt dialog.
- **Overview log panel:** 🩺 diagnostics row (tip, first announcer, announce→tip, peers, tx relay, warnings) under the buttons; depth buttons that flash their own result; log sizes as bytes / KiB / kB (also on the Logs tab).
- **Chart desk:** volume / MACD / RSI panes readable at a glance — headers with live coloured values, scales, direction-coloured volume, named MACD crossover, shaded RSI zones, more height; ⤢ pop-out window in sync.
- **Measurement accuracy:** rate units up to tera in three choices (binary · decimal · bits); disk-monitoring accuracy
  audit (statvfs · psutil · df · du · size_on_disk vs blk/rev · kernel I/O, relative error to 18 dp); ₿ precision
  converter (exact Decimal, up to 18 dp, last digit: half up · as is · truncate); 18-dp core rounds half up.
- **Promoted peers persist:** favourites keeper re-adds them after a Core restart; peers 42 and 106 promoted by IP.
- **Install:** `bankon-qt/requirements.txt` declares the six optional modules the app already used; both installers install them.
- **I.C.E. Wi-Fi handlers:** survey (per-AP, per-band), steer (band lock, reversible), roam events, confirmed
  degraded/ok edges (two samples); "Auto Range" locked to the stronger 2.4 GHz radio.
- **☰ single-point accordion menu** (GNOME-style, search + one-open sections, Ctrl+K): `navmenu.py` in the Qt app,
  `shared/navmenu.js` on the Console and the WaaS. **₿TC.oracle** shows the block race and the per-setting comparison.
  Loopback rate limit raised 10× (a second local client was getting 429s).
- **Console: peer efficiency every minute** (`/api/peerratio`, settings compared), **block race** (`/api/blockrace` —
  first announcer per block, connect time, tx/s), bounded **network map** log, **shred on exit** option (coreutils);
  peer **trial** runner (five arms, manual start) and a 🌐 global profile — 256 stays the live maximum.
- **₿TC.oracle — network speed & connection efficiency:** tip vs headers + connect rate, in/out split, per-peer
  rates and ping by direction, block data by direction, efficiency, optimal in : out (reciprocity).
- **Geo Map, third iteration:** press-and-hold inflates into the world, double-click deflates (animated),
  click centres on a node, auto-spin slows with zoom; right-click a peer → its Logs (whole-file search for
  the host) or its Net Log events (new peer filter on the Net Log tab).
- **Geo Map, second iteration:** ☀ real sun (day/night on globe + flat map, refreshed per minute),
  zoom toward the cursor, double-click dive, visible-window rendering at zoom (crisp + cool), finer arcs
  when close, pinch/twist gestures, latency-paced comets with burst flashes.
- **ENS — the EVM connector** (`shared/ens.mjs`, zero dependencies: own Keccak/namehash/DNS-encoding/bech32):
  `bankon.eth` and any name through the ENS Universal Resolver (mainnet + Sepolia, ENSv1/v2/wildcard, CCIP-Read
  reported honestly), aligned with agenticplace/marketspace; `/api/ens/resolve|reverse|profile|identity` on the
  BTC WaaS and the ETH twin; send to `name.eth` via the ENSIP-9 Bitcoin record; DEXY's toll quote names the
  treasury it resolves live. The WaaS stays its own module — the launcher and console never touch it.
- **Wallet types, accurately distinguished** (WaaS UI + docs/wallets.md + bankon-algo README): which
  key is on-chain and when — hash-protected `bc1q` / `1…` vs Taproot's key-from-funding vs P2WSH's
  hidden script; where Algorand (address = Ed25519 key, rekeying, Falcon state proofs) meets ₿itcoin;
  Falcon → HAWK and the other birds, each with its real standardisation status.

## 2026-10-28 — inbound without router admin: 🚇 reverse tunnel as a service · WaaS service onion · I2P

- **🚇 Tunnel page + `extensions/tunnel.py`** (`ice_reach.tunnel_setup/state/selftest/remove`): a
  reverse SSH tunnel to any host you hold a key for, kept by the systemd user unit
  `bankon-ice-tunnel.service` (`ssh -NT -R 0.0.0.0:<port>:127.0.0.1:8333`, ExitOnForwardFailure,
  keepalives, Restart=always), `externalip` written so Core advertises the endpoint, **🧪 prove from
  outside** (a Tor exit dials the endpoint; a control dial to our own peer decides what a failure
  means). `docs/reversetunnel.md`.
- **WaaS service onion** (🧅 Tor page): publish the WaaS API :8088 (+ optional Console :8090) as a
  v3 hidden service so clients reach the service with no router; refused while the API has no
  `BANKON_API_TOKEN` unless forced; service self-test dials every published port through tor.
- **I2P**: enabled and live on this host (`i2psam` in bitcoin.conf; the Ubuntu `i2pd 2.39.0` package
  segfaults at start, i2pd 3.0.0 from the project PPA fixed it; Core published its `.b32.i2p`
  destination 2026-10-29 03:57 UTC). The row speaks SAM HELLO itself and quotes i2pd's console.
  The I2P row's truth is now a `.b32.i2p` local address (Core's `reachable:i2p` is config, not a
  live SAM session). `docs/tor.md` and `docs/I2P.md` explain both networks with Core source links.
- **⇄ Clearnet self-test** generalised (`_outside_dial`) and reused by the tunnel proof.
- **I2P install step** everywhere it belongs: `enable_i2p` adds `ppa:purplei2p/i2pd` on apt systems
  before installing i2pd; bankonOS installer gains the `reach` component (tor + i2pd); the ICE
  installer gains `--reach`; `docs/I2P.md` §6 lists all three.

## 2026-10-27 — 🔌 ICE Connections: reachability as options · Tor onion enabled · Wi-Fi setup · diagnostics

- **Inbound reachability** (`services/ice_reach.py`, `extensions/reach.py`): every path probed
  honestly — IPv4 router forward (verify only), IPv6 pinhole (verify only), PCP/NAT-PMP (Core's own
  attempts from debug.log + a gateway probe), UPnP (Core ≥ v29 has none), **Tor onion service**
  (one-click enable: tor, ControlPort with hashed password, bitcoin.conf, Core restart via the user
  unit), **I2P** (i2pd + SAM), ufw 8333/tcp, rented endpoint (documented). **Onion self-test** dials
  our own .onion through Tor's SOCKS — inbound proof without outside help.
- **Enabled and proven on this host**: tor installed, ControlPort 9051, `listenonion=1 · torcontrol ·
  onion=` in bitcoin.conf, Core restarted; Core published its .onion, `networks.onion.reachable=true`,
  self-test connected. The Rogers gateway answers neither UPnP nor NAT-PMP, so IPv4 inbound still
  needs the router forward; Tor inbound does not.
- **🔌 Connections dialog** (`bankon-qt/ice_connections.py`, button in the ICE tab): 📶 Wi-Fi scan
  (SSID · BSSID · ch · signal · security · in use), connect (passphrase never logged), saved-profile
  hygiene (autoconnect, priority, retries ∞, power-save off, **BSSID pin**, forget) · 🌐 Reachability
  table with one button per actionable path · ⇶ manual peers (addnode add / onetry / remove) ·
  🩺 Diagnostics (link · gateway · route · internet · DNS · MTU · PHY · errors · drops 24 h from ping,
  ip, getent, iw; copy as text) + netkeep verify. Every action is `.history` evidence.
- **🔇 Consumer mode** toggle (Reachability page + `reach` panel): take, don't serve — `listen=0`,
  `ufw deny 8333/tcp`, inbound peers disconnected; OFF restores listen + allow. Honest about what is
  applied now vs after a Core restart.
- **⇄ Clearnet self-test** (Reachability page + `reach` panel): dial our own public IPv4/IPv6 `:8333`
  from a Tor exit, with a control dial to one of our outbound peers through the same path so a
  timeout is a conclusive router verdict, not a hedge. The IPv4-forward row now counts inbound
  peers **per network** (an onion inbound no longer shows the forward as "working") and names our
  public address as peers report it (`addrlocal`). First run: IPv4 and IPv6 dropped, onion works.
- **🧅 Tor page**: Tor ON/OFF and diagnostics from Tor's control port (bootstrap, liveness,
  circuits, traffic, version, onion address, onion peers in/out, bitcoin.conf lines, log tail) +
  onion self-test. Net Map tags onion/i2p peers (Core shows inbound onion peers as 127.0.0.1:port).
- **First inbound peer arrived 2026-10-27 14:43 over Tor** (`127.0.0.1:53994 onion inbound v2`),
  verified on Overview (19 · 18 out · 1 in), Net Log (inbound row, onion) and Net Map (orange ring).
  `debug=net` persisted in bitcoin.conf so the Console's log parser survives restarts.
- netkeep gains `wifi_connect · profile_set · profile_up/down/delete · profile_detail · diagnostics`.
- **Net Map flow regression fixed**: the audit's "never learn a rate from a cached sample" rule froze
  the comets because the Console rate-limits pollers and most replies arrive flagged cached. Rates
  now update whenever a sample is genuinely new (byte counts moved; getnettotals by its own
  `timemillis`), and an identical re-served sample keeps the last rate instead of resetting the clock.

## 2026-10-26 — Qt shell: one display format (actual ⇄ scientific) · one temperature · link-aware ⇅

- **Σ actual / Σ sci** toolbar switch (`DISPLAY["mode"]`, persisted `display/fmt`): every number the
  shell shows — the ⇅ chip, the banner's right-hand diagnostics (docks top or bottom), Overview,
  Control, 🧊 ICE, 📡 Net Log — renders either as **actual** (human units, binary bytes labelled
  honestly KiB/MiB/GiB, 1-dp temperature) or **scientific** (the exact integer the kernel/RPC
  returned, grouped, with an ≈ e-notation companion; B/s, bit/s, seconds; 3-dp temperature).
  Formatters `fmt_bytes · fmt_rate · fmt_bits · fmt_secs · fmt_temp` beside `human_dt`.
- **One temperature.** `Main.poll_sys` is the single sampler: the hottest `/sys/class/thermal` zone
  at millidegree resolution, zone named, pushed at the same instant to Overview, Control, the
  toolbar, the banner and 🧊 ICE (which no longer races it with its own 2 s read). The Console
  contributes cpu/load/mem only; Console down ≠ blind.
- **⇅ chip = two truths, labelled.** NODE (Core's `getnettotals`: live Δ, Σ since node start,
  uptime) and LINK (ICE netkeep: live B/s from kernel counters, PHY Mbit/s + dBm, session time since
  NM activation, session volume). The `KB/s` label (was 1024-based) is gone; the tooltip lists every
  row in both notations with its source. `.history` `net` samples carry the link fields too.
- **ICE netkeep measures:** session time · volume · throughput (+peaks) · PHY rate · signal ·
  errors/drops; one `sample`/min in `.history`; `drop` events carry the session totals.
- **Display-accuracy audit applied** (ultracode: 9 auditors → 165 findings → 9 serial fixers, ~150
  edits across every tab): binary units labelled honestly everywhere (KiB/MiB/GiB, KiB/s — no more
  "KB" on 1024-based numbers in Overview, Blocks, Indexes, Network, Net Map, Oracle, Control), exact
  sat amounts via btc18 instead of float repr ('1e-05 ₿' gone), Decimal where dec18/pct18 exist
  (sync %, fee rates, HHI, block intervals), cached data marked '(cached)' on the banner and the Net
  Log live-peer count, the Net Log 'time (UTC)' column labelled and ICE link rows converted to UTC,
  '—' instead of fabricated zeros (signal, PHY rate, pings, heights of -1), the SPINTRADE board's
  ValueError on a '—' fallback fixed, median computed as a true median, and the Σ toggle re-rendering
  the visible tab, the ICE netkeep line and the Overview cards at once.
- **Net Map layout**: two shells instead of one symmetric circle — fast peers (ping ≤ median) on a
  wide outer ellipse, slow peers on an inner one rotated half a spoke, every other node stepped a
  notch outward, inner labels under the node, outer labels outward: addresses and client strings
  have room to read. The legend states the median.
- **WaaS pairs board exact** (`bankon-waas/pairs.mjs`): asks and the min-relay floor are sat/vB to
  3 dp (no float×1e5 round, no floor to 1), `lastBlockUsed` is floored vB with the exact
  `lastBlockWeight` beside it, unknowns are `null`. `bankon-ord` isolation error quotes exact sats
  and 8-dp BTC.
- **Net Log**: new `refused` kind (Core dropped an inbound: banned / discouraged / full).
- **ICE extensions — the template** (`docs/ICE-EXTENSIONS.md`): one Qt-free file in
  `bankon-qt/extensions/` = one panel in the 🧊 ICE tab + a CLI + evidence. Contract and discovery in
  `services/ice_ext.py` (KEY · TITLE · probe · render · level · ACTIONS · TOOLS · EVERY · ORDER),
  one generic renderer `extensions/_panel.py` (ExtPanel), `extensions/_template.py` to copy, and two
  built examples: `dns.py` (dnsguard — resolvers per link, Core-seed resolution, LAN-resolver warning)
  and `financialmind.py` (integration with FinancialMind.rs: running state, Vite/Anvil/THOT-IPFS
  surfaces, swarm exposure alert, AIRGAP awareness, egress host check, start/stop).
- **Core v31 source → display contract** (`docs/reference/core-net-activity.md`): the exact
  `strprintf` formats Core emits for node activity (connect / inbound accepted / refused / disconnect
  reasons / failed dials / feeler / anchor / local / v2 transport / PCP) and every `getpeerinfo` field.
  Console `/api/netactivity` corrected to them: inbound regex was `accepted connection` and could
  **never** match v31's `connection from … accepted`; timed-out dials now `failed`; new kinds
  `refused` (banned / discouraged / full); connection types `addr-fetch` + `private-broadcast`
  (new in v31); transport `detecting`; `mapped_as` captured.
- Host firewall: `ufw allow 8333/tcp` (v4 + v6) added and logged as ICE evidence — the second wall
  behind the router forward; Rogers Ignite gateway answers neither UPnP nor NAT-PMP/PCP (Core's
  own PCP attempts time out in debug.log), so the forward must be set in the Ignite app.
- Audited: peers "18 (18 out · 0 in)" is correct — Core listens on :8333 (IPv4 + IPv6) but the
  host sits behind the router's NAT with no port-forward/UPnP, so no inbound reaches it.

## 2026-10-08 — 🧊 ICE netkeep: persistent LAN link · Wi-Fi HARD GATE · LAN forensics (kismet/nmap, sober)

The laptop's Wi-Fi kept dropping (journal: `iwlwifi` + power-save → `inactivity timeout`,
`4-way handshake timeout`). ICE grows three **modular, Qt-free extensions** under
`bankon-qt/services/` — each a single file, each one job — surfaced in the Qt 🧊 I.C.E. tab, the
standalone `~/ICE` tool, a CLI and a headless unit. See docs/ICE.md §B2 and §F.

- `ice_netkeep.py` — **watchdog** (gateway `ping -c 3 -W 3` every N s with loss/RTT; a slow link
  is `degraded`, never re-dialed — a drop needs total silence, longer while NetworkManager still
  holds the link; drops logged to `.history` with the 802.11 reason), **systematic retry** (backoff 5 s ×2 → 60 s + jitter; ladder profile → device →
  radio → opt-in driver reload), **verification after restore** (gateway · internet · DNS · Tor
  SOCKS if `bitcoin.conf` uses it · Core P2P via `getnetworkinfo`), one-button fixes
  (`⚡ power-save OFF` persisted via NM drop-in + profile; `♾ autoconnect ∞`), **📌 persist** as a
  systemd *user* unit (the Qt panel observes while it acts), and the **🚧 Wi-Fi HARD GATE**:
  `modprobe -r` the driver chain so the interface ceases to exist; plan shown, modules remembered,
  `🔌 up` reloads them. Watchdog pauses under AIRGAP / the gate — ICE has precedence.
- `ice_lan.py` — **survey** (BSSIDs in range; evil-twin vs mesh sibling on our SSID), **census**
  (ARP table + remembered baseline → *NEW device*), **exposure** (`ss`: RPC/ZMQ on the LAN = alert),
  **posture** SECURE / DEGRADED / RISK with plain findings and one-line advice.
- `ice_tools.py` — the **tool shelf**: a data table of one-job tools with exact snippets
  (ifconfig · ping · wavemon · kismet · iw · arp-scan · nmap · tcpdump · tshark · etherape ·
  darkstat · ssh · sftp · ipfs · opensnitch · ufw); found/missing, ⬇ install, ▶ run as itself.
- Qt: `IceNetKeep` + `IceLanForensics` panels; **EtherApe** launcher gains an interface picker and
  BPF presets (`LAN non-₿` = subnet and not 8333); netkeep link events ride the **📡 Net Log**
  (kind `link`); LAN posture on **Net Map → 🔬 Advanced → 🧊 ICE · LAN**.
- `~/ICE/ice.py` (standalone, GPLv3): a compact netkeep row — link line, ↻ reconnect,
  ⚡ power-save OFF, ✔ verify, 🚧/🔌 hard gate — via the same `ice_netkeep.py`.

Verified offscreen (PySide6): link line, posture, verify (incl. 18 live Core peers), EtherApe
presets, Net Log merge, Advanced page; watchdog ladder simulated drop → profile → device → radio →
restored → verified.

## 2026-07-17 — ⚱ BANKON toll: golden-ratio tollkeeper for bridge/facilitation/mint (dexy 1.1.0)

An on-chain toll leg for the DEXY module: **every BANKON facilitation** — bridge services, the
asset-escrow facilitator, and any minter / minter factory — pays the **golden ratio of its own
gas fee**, to 18-decimal precision, on top of gas, held in the BANKON treasury (bankon.eth).

- `toll = gasFee × φ/10` where φ = `1.618033988749894848` (exact to 18 dp). Worked example
  from the spec: a **0.0001 ETH** gas fee tolls `0.000016180339887498 ETH` (`16180339887498` wei).
- `contracts/BankonToll.sol` — reusable tollkeeper base: `PHI_E18`/`PHI_DIV` constants,
  `tollOnGasFee()`/`previewToll()`, the `tolled` modifier, `_collectToll()` (forwards toll →
  immutable `bankonTreasury`, refunds excess). Any contract adopts the toll with `is BankonToll`
  + one `tolled` keyword.
- `contracts/BankonFacilitator.sol` — escrow that **holds the client's asset** (native ETH or
  ERC-20) through the transfer and tolls the treasury; `nonReentrant`.
- `contracts/BankonMinter.sol` — example ERC-20 minter (`tolled` mint) + `BankonMinterFactory`
  (`tolled` deploy), so the toll is inescapable across the minter-factory hierarchy.
- `facilitator.mjs` + `GET /api/dexy/facilitator/quote` — off-chain 18-dp mirror to quote the
  toll before sending. Apache-2.0, Solidity 0.8.26, no proxy / no admin key (cypherpunk2048).

Verified: `forge test` — 6/6 (exact φ/10 math incl. the 0.0001-ETH example, facilitator holds &
releases native + ERC-20 and tolls the treasury, underpaid toll reverts, minter + factory tolled);
`test-dexy-offline.mjs` — 30/30 (adds 7 toll checks asserting the JS mirror equals the Solidity math).

## 2026-07-15 — ⟲ DEXY: sovereign-custody BTC liquidity mover (dexy 1.0.0)

The `dexy/` tool-drop becomes a first-class BANKON module on **:8091** (opt-in: `bankon dexy`),
built for one outcome: Bitcoin liquidity moving from CEX custody and between DEX venues into
**self-custody** — native BTC landing at addresses whose keys the user holds (WaaS BTC
Standard), **never wrapped BTC**, never a server-side key.

- **CEX→DEX projection** (`/api/dexy/project`): DeFiLlama proof-of-reserve (Binance ≈ $38.7B on
  the BTC chain) vs live native-BTC DEX depth (THORNode + Chainflip) → a tranche/day withdrawal
  schedule bounded by a daily absorption limit — the liquidity move as a schedule, not a hope.
- **Native-BTC accumulation** (`/api/dexy/quote`, `/api/dexy/plan`): parallel quotes across
  THORChain (dual-node inbound cross-check — May-2026 vault-poisoning defense, kept verbatim),
  Maya, Chainflip (plain HTTP, zero SDK deps) + MetaMask as a quote-only oracle; greedy tranche
  split under `maxSlipBps`. Venues pay the **user's address directly**; the user executes each
  leg from their own wallet. `DEXY_STRICT_CUSTODY=1` refuses destinations not in the WaaS registry.
- **Modular reuse, nothing overwritten**: `/api/pairs` is `pairsRouter()` imported from
  bankon-waas unmodified (chain-native, SPINTRADE drop-in); the trustless BTC HTLC leg is
  `swapRouter()` unmodified; same `rejectPrivate` non-custodial guard.
- **DEX→DEX (EVM)**: ARRBY flash-loan arbitrage kit vendored (`dexy/vendor/arrby/`), console at
  `/arrby`, backend proxied at `/api/dexy/arrby/*` — quote-only server-side, execution in the
  user's own browser wallet.
- **Included ecosystem**: all seven tool archives extracted under `dexy/vendor/` (originals kept
  in `vendor/_archives/`) with Phase-2+ attach points catalogued in `dexy/docs/INTEGRATIONS.md`
  (x402 rails, vault-multichain, drawbridge, logo-registry/SpintradeDesk, fulmen Lightning,
  sBTC clean-room — bridge-out only, never a custody end state).
- Registered everywhere a module lives: `bankon dexy`, `bankon.sh` component, `bankon.env.example`
  block, `systemd/bankon-dexy.service`, `installers.md`, `docs/api.md`, `docs/proposals/dexy.md`.

Verified: `dexy/test/test-dexy-offline.mjs` — 23/23 checks (projector math, PoR fixtures, venue
quotes, greedy planner) with zero network; `dexy/test/test-dexy-regtest.sh` — PASS on an isolated
regtest node (chain-native pairs at the regtest tip, projection, sovereign quote gate 400s a
missing/invalid destination, HTLC funding accepted watch-only, `privkey` body rejected 400).

## 2026-07-14 — 🜚 Ordinals everywhere: WaaS tab + Qt full interaction (waas 0.2.0)

Ordinals now has a tab on **every BANKON surface**, all riding the one shared webbridge and the
one set of fail-closed gates:

- **WaaS (:8088)** grows a real tab bar — **₿ Wallet | 🜚 Ordinals**. The Ordinals tab covers
  the WaaS's remit: an **honest custody note** (ord wallets are descriptor wallets inside YOUR
  Bitcoin Core — self-custody on your node, a different model from browser-minted WaaS keys),
  readiness check, **create ordinal wallet** (live isolation badge while typing, mnemonic
  shown once with a SAVE warning), receive address, and view-existing (balance, inscriptions,
  outputs). Deep interaction links to the Console 🜚 tab. Server: same `POST /api/ord` bridge
  endpoint as the Console (loopback, 180 s cap).
- **Qt console**: the 🜚 Ordinals tab is upgraded from read-only to **full gated interaction**
  matching the web — create/receive, inscribe (with file picker), rune etch/mint, send; the
  same two-step protocol (Dry-run → single armed **⚠ BROADCAST** button + a Qt confirm
  dialog), timestamped feedback with the bridge receipt. Reads stay in-process; mutations go
  through the shared webbridge subprocess, so gating/receipts are byte-identical across Qt,
  web Console and CLI. Node-RPC surface remains read-only.
- Verified: WaaS endpoint + tab markup on a throwaway port, then the live :8088 restart;
  Qt offscreen smoke (widgets, mutation bodies, real bridge dry-run etch).

## 2026-07-14 — BANKON Console: 🜚 Ordinals tab (full interaction) + bankon-ord webbridge

The web Console (:8090) gains a complete **🜚 Ordinals** tab — handling, creation and viewing of
existing, with extensive feedback throughout:

- **Diagnostics**: readiness cards (module version, ord installed/version, Core
  reachable/version, cookie, inscribe-capable, network, ord-server URL) + the ord docs' notes +
  the guardrail list in force. Verified live against the mainnet node: ord 0.27.1, Core v31,
  inscribe-capable.
- **Viewing existing**: wallet inspector (live ordinal/cardinal isolation badge while typing,
  balance cards, inscriptions list, outputs) + inscription-id / outpoint / sat lookups.
- **Creation & handling**: create wallet, receive, inscribe, rune etch (dry-run returns the
  batchfile verbatim for review), rune mint, send. **Every mutation is two-step**: dry-run
  (gate verdict + exact command shown) → explicit "⚠ BROADCAST (irreversible — spends a fee)"
  click. The same fail-closed gates as the CLI: ordinal-wallet isolation, ≥0.1 BTC refusal,
  unknown balance fails closed.
- **Extensive feedback**: a timestamped log records every call — ✓/✗, elapsed ms, error reason,
  expandable raw JSON receipt (live receipts echo the gate payload and balance seen).
- Plumbing: `POST /api/ord` (loopback console, optional token auth, 180 s cap) spawns
  `bankon_ord/webbridge.py` — one JSON request on stdin → one JSON reply on stdout, so Node
  never links Python and the module stays isolated. Bridge + endpoint + UI all smoke-tested
  over HTTP (status, gate refusal, dry-run etch batchfile) before the live console restart.

## 2026-07-14 — bankon-ord 0.3.0-alpha: LIVE inscribe/send verified + deploy choice

The last feasible ledger item for ord — **the live mutation flow, executed for real** (regtest:
reproducible, zero sync, and it ran BESIDE the live mainnet node without touching it — separate
ports and a /tmp datadir; the external-drive blockchain was never involved).

- **Live integration test** (`tests/test_live_regtest.py`, self-skipping without ord/bitcoind):
  throwaway regtest bitcoind → `ord server` → create ordinal wallet → fund →
  **`inscribe_gated(dry_run=False)`** → confirm → list → **`send_gated(dry_run=False)`** →
  confirm → cardinal-wallet refusal verified **on the live path**. First live run:
  inscription `32a60420…272f111bi0`, send txid `c66b6e67…2b2bfa77` — the whole gated write
  path is real now, not just dry-run.
- **`OrdCli(server_url=…)`**: modern ord (≥ 0.18) wallet commands need a running `ord server`;
  wallet subcommands now splice `--server-url` automatically.
- **Deploy choice in install.sh**: `ORD_SOURCE=source | binary | fork | auto`. Auto prefers a
  **source build** when cargo exists, because the official prebuilt is linked against
  glibc ≥ 2.38 and simply won't run on stable hosts (verified: it hard-fails on this
  glibc-2.35 machine; the cargo build of ord 0.27.1 runs perfectly). The binary path checks
  the host glibc BEFORE installing and says why it refuses.
- Bug found BY the live test: `_core_ok` ignored the `BANKON_BTC_DATADIR` override that the
  rest of the module honors — preflight reported an unreachable Core on custom datadirs. Fixed.

## 2026-07-14 — bankon-vault 1.7.0

**BIP-322 spec coverage complete: 10/10 generated full-variant types** — the two time-lock
types land via template matching, still with no script interpreter.

- The canonical hodl script `OP_IF <pk1> OP_ELSE <n> CLTV/CSV OP_DROP <pk2> OP_ENDIF
  OP_CHECKSIG` is recognized in both p2wsh (ECDSA) and **p2tr script-path** form (tapscript
  leaf + BIP-341 control-block verification: TapLeaf/TapBranch merkle fold, x-only tweak must
  reproduce the address's output key; `ext_flag=1` script-path sighash).
- The IF branch verifies against pk1 with no time condition; the ELSE branch **enforces real
  BIP-65/BIP-112 semantics** before any signature check: CLTV needs locktime ≥ n, matching
  time/height type, sequence ≠ 0xFFFFFFFF; CSV needs tx v2+, disable flag clear, matching type
  bits, masked value ≥ n. Nine unit checks pin those rules; both spec vectors verify and both
  reject a tampered message.
- Scoreboard against `bip-0322/generated-test-vectors.json`: **full 10/10 · simple 4/4 ·
  basic 6/6 · error 0/28 leaked**. What remains refused is refused for stated reasons:
  proof-of-funds payloads (UTXO-set context) and scripts outside the covered templates.

Vault suite: 22 tests; monorepo total 72.

## 2026-07-14 — bankon-vault 1.6.0

**BIP-322 FULL variant** — the payload is the complete `to_sign` transaction (any
version/locktime/sequence), whose single input must spend the virtual `to_spend` for
(message, address).

- `verify_message_bip322_full()`: **8 of the spec's 10 generated full-variant types verify** —
  p2pkh (legacy scriptSig + legacy sighash), p2wpkh, p2sh-p2wpkh, p2tr key-path,
  p2wsh K-of-N, p2sh-p2wsh K-of-N, and legacy p2sh K-of-N multisig. All **28 error vectors**
  from `generated-test-vectors.json` rejected; the 4 simple-variant generated vectors still
  verify (regression). Honest refusals, stated in SECURITY.md: time-locked scripts (arbitrary
  script evaluation) and proof-of-funds payloads with extra inputs (need UTXO-set context).
- `sign_message_bip322(variant="full")` — emit the full-variant payload for wpkh/tr.
- Internals: the simple/full paths now share one `_bip322_verify_input()` (the sighash is
  computed over the *provided* tx in full mode, the canonical one in simple mode); new
  fail-closed scriptSig push parser (`_script_pushes` — any non-push opcode → None).
- Unified `verify_message` dispatch: address + witness payload → simple, then full fallback.

Vault suite: 21 tests; monorepo total 71.

## 2026-07-13 — bankon-qt: optional 🜚 Ordinals tab (ord 0.2.1-alpha)

The ord README's "optional Qt panel" item, delivered inside the read-only contract:

- New `OrdinalsTab` in bankon-qt — toolbar checkbox **🜚 Ordinals**, default OFF, lazy
  build/destroy exactly like the Geo Map toggle ("default off = nothing running"); inserts
  before RPC Console.
- **Read-only only**: preflight (honest readiness report), wallet balance / inscriptions /
  outputs, all off the UI thread (FnWorker). Every mutating action (inscribe/send/etch/mint)
  stays in bankon-ord's gated CLI — the tab says so on its face.
- Live **isolation badge** while typing a wallet name (🜚 ordinal / ⛔ cardinal via
  `is_ordinal_wallet`), so the ordinal-vs-cardinal rule is visible before anything is queried.
- Degrades honestly: missing bankon-ord module → status says so; missing `ord` binary → the
  preflight report says so. Verified offscreen: tab construction, badge logic, module wiring,
  preflight report, and Main-window toggle insert/remove.

## 2026-07-13 — bankon-vault 1.5.0

**BIP-322 for p2wsh K-of-N multisig** — closes the "needs a script interpreter" gap for the case
that matters: the standard multisig template doesn't need one; its CHECKMULTISIG semantics
(ordered signatures, exactly K, all SIGHASH_ALL, script must hash to the address) are applied
directly.

- `verify_message_bip322` grows a p2wsh branch — verified against the spec's 3-of-3 vector from
  `bip-0322/basic-test-vectors.json` (valid → address; wrong message / wrong address → None).
- **Cosigner flow**: `bip322_multisig_partial()` (each signer contributes one sig over the
  virtual-tx sighash) + `bip322_multisig_assemble()` (matches sigs to pubkeys, orders them per
  CHECKMULTISIG, drops junk, refuses below quorum). Round-trip proven with our own 2-of-3:
  partials supplied in the wrong order assemble correctly and verify through the unified
  `verify_message` dispatch; under-quorum assembly raises.
- Remaining (documented): BIP-322 *full* variant and truly arbitrary scripts.

Vault suite: 19 tests; monorepo total 69.

## 2026-07-13 — bankon-vault 1.4.0 · bankon-ord 0.2.0-alpha

### bankon-vault 1.4.0 — master re-key / custody rotation

`BankonVault.rekey(new_overseer)` — rotate the vault master to ANY new overseer, **two-phase and
verified**: every entry is decrypted, re-encrypted under the new key, and round-trip byte-compared
*in memory*; only then is the store written (atomic write-tmp→fsync→rename) and the RAM key
swapped. A failure at any point — bad evidence, same-master no-op, verification mismatch, disk
refusal — leaves the vault exactly as it was, old custody intact.

This completes the hybrid-PQC story: `bankon-vault pqc enroll` then **`bankon-vault rekey
--hybrid`** migrates an *existing* classical vault into ML-KEM hybrid custody (previously enroll
only worked for new vaults). Plain `rekey` rotates to a new passphrase. Tests: rotation works and
old custody stops decrypting; fail-closed matrix (same master, locked vault) leaves everything
readable; enroll→rekey→hybrid-unlock proven end-to-end (`test_rekey_into_hybrid_custody`).

### bankon-ord 0.2.0-alpha — gated rune etch/mint

- `OrdCli.mint_gated()` (`ord wallet mint`) and `OrdCli.etch_gated()` (modern batchfile etching
  via `ord wallet batch` — the YAML is generated and, in dry-run, returned verbatim so a human
  reviews EXACTLY what would be etched before a sat moves). Both run the same fail-closed
  `guard_mutation` gates as inscribe/send: ordinal wallet only, no material funds, known balance,
  human approval; `divisibility` bounded to the runes consensus range (0–38).
- `validate_rune_name()`: A–Z with `•` spacers (`.` accepted as alias), 1–26 letters, no
  leading/trailing/double spacers — typos and shell-adjacent garbage are rejected before any fee
  is spent.

Monorepo: 67 tests green (44 vault-module · 14 ord · 9 blackICE).

## 2026-07-13 — bankon-vault 1.3.0

**CP2048-QR roadmap complete** — the post-quantum items SECURITY.md promised are now code:

- **Hybrid-PQC custody** (`pqc_hybrid.py`, `HybridPQCOverseer`): the vault master becomes
  `HKDF-SHA512(classical_material ‖ ML-KEM-768 shared secret)` (FIPS 203). Wraps ANY inner
  overseer; never weaker than the classical layer alone. Enrollment (`bankon-vault pqc enroll`)
  stores only public artifacts (`.pqc.json`: KEM ciphertext + ungrindable ss-commitment); the
  decapsulation key goes to the operator, offline. Wrong key fails EARLY at the commitment
  (defeats ML-KEM implicit rejection); classical-only unlock of a hybrid vault fails; missing
  `.pqc.json` refuses rather than silently degrading.
- **ML-DSA (FIPS 204) identity + post-quantum quorum** (`pqc_mldsa.py`):
  `make_verifier()` plugs into `PolicyEngine(verify_sig=…)` — N-of-M signing approval can be
  collected from ML-DSA keys, making the *authorization* layer post-quantum while BTC signing
  stays secp256k1 (consensus-frozen, honestly declared).
- **Tier-Q chain adapter** (`chains/pqc.py`, `MLDSAAdapter`): PQ identity keys minted/stored/
  used through the normal chain-agnostic vault flow; `sign_psbt` refuses with the honest reason.
- Design note recorded: PQC *signatures* (Falcon/ML-DSA) are randomized and cannot replace the
  deterministic signature-as-IKM trick — a KEM is the correct primitive for PQ custody, which is
  exactly what the roadmap specified.
- Backends: pure-Python `kyber-py`/`dilithium-py` (POC-grade, installed opportunistically by
  install.sh and in CI) or `liboqs`; `bankon-vault pqc status` reports the truth; every module
  degrades honestly. New `tests/test_pqc.py` (6 tests, self-skipping without backends):
  hybrid roundtrip, fail-closed matrix, ML-DSA sign/verify/tamper, PQ quorum through the real
  PolicyEngine, adapter identity + refusal. Monorepo total: 62 tests.

## 2026-07-13 — bankon-vault 1.2.0

**BIP-322 generic signed messages ('simple' variant)** — message signing/verification for
**taproot key-path** and native segwit, the address types BIP-137 cannot cover. The message is
committed to the spec's virtual `to_spend`/`to_sign` transaction pair; the signature is the
serialized witness stack.

- `BitcoinAdapter.sign_message_bip322(secret, msg, path, kind)` — `wpkh` (BIP-143 ECDSA + pubkey
  witness) and `tr` (BIP-341 key-path Schnorr, SIGHASH_DEFAULT, taproot-tweaked key).
- `BitcoinAdapter.verify_message_bip322(msg, sig, address)` — p2wpkh (pubkey must hash to the
  address) and p2tr key-path (64- or 65-byte Schnorr); every malformed input returns None.
- `verify_message` dispatch: pinned pubkey → BSM-ECDSA; address + 65-byte compact → BIP-137
  recovery; address + anything else → BIP-322. `make_verifier` therefore gates on taproot
  addresses with zero call-site changes.

**Byte-exact against the spec** (`bitcoin/bips` `bip-0322/basic-test-vectors.json`): tagged
message hash, `to_spend`/`to_sign` txids, all p2wpkh + p2tr valid signatures verify, and all
error vectors (bad base64, empty witness, wrong message, wrong address) are rejected — pinned in
`test_bip322_spec_vectors` / `test_bip322_sign_roundtrip_and_dispatch`. Vault suite: 15 tests;
monorepo total 56. Remaining roadmap: BIP-322 *full* variant / arbitrary-script (p2wsh multisig)
verification.

## 2026-07-13 — bankon-vault 1.1.0

**BIP-137 recoverable message signatures** — gating can now pin an **address alone**, closing the
top documented limitation ("verify by pinned pubkey only"). embit's low-level
`secp256k1.ecdsa_sign_recoverable` / `ecdsa_recover` made this possible without new dependencies.

- `BitcoinAdapter.sign_message_compact(secret, msg, path, kind)` → the 65-byte base64 format
  Bitcoin Core's `signmessage` emits; header byte carries recid + address type
  (p2pkh / p2sh-p2wpkh / p2wpkh; taproot correctly refused — that needs BIP-322).
- `BitcoinAdapter.recover_address(msg, sig)` → recovers the signer's pubkey from the compact
  signature and derives the header-declared address type.
- `verify_message(msg, sig, expected)` now dispatches: hex pubkey → raw BSM-ECDSA verify
  (unchanged); anything else is an ADDRESS and the signature must be BIP-137 compact — the
  recovered address must match exactly (fail-closed on tamper, wrong address, malformed sig).
- `make_verifier(pinned)` accepts a pubkey or an address → plugs into `WalletSignatureOverseer`.

**Interoperability proven both directions against Bitcoin Core v31** (throwaway regtest):
a Core-produced `signmessage` signature recovers to the right address here, and our compact
signature returns `true` from Core's `verifymessage`. Both vectors are pinned in the test suite
(`test_bip137_kat_and_core_interop`, `test_bip137_address_pinning_all_kinds_and_fail_closed`).
Vault suite: 13 tests; monorepo total 54.

## 2026-07-13 — bankon-vault 1.0.1 · bankon-ord 0.1.1-alpha · bankonOS 2.0.0

Adversarial-audit release. Three independent audit passes over the vault, ord, and shell
layers; every confirmed defect fixed **with a regression test**. Full suite green:
vault 11 · policy 11 · ceremony 6 · multisig 3 · ord 12 · blackICE 9 = **52 tests**,
plus `deploy.sh --verify` (10 checks) and POSIX `sh -n` across all installers.

### bankon-vault 1.0.1

Security fixes:
- **CRITICAL — `decode_psbt` hid outputs from the gate** (`chains/btc.py`). Empty PSBT
  output-metadata objects compare equal, so `tx.outputs.index(o)` collapsed every output
  onto `vout[0]` — hidden outputs were invisible to policy and human review (consent
  bypass). Now iterates `tx.tx.vout` by position. Regression: `test_decode_shows_all_outputs`.
- **HIGH — oracle nonce was not payload-bound** (`api.py`). A challenge nonce could be
  redeemed against a *different* (entry_id, PSBT) — the binding was claimed in a comment
  but not implemented. `_NONCES` now stores `(expiry, payload_sha256)`; `/sign` recomputes
  and constant-time-compares the payload hash; `_prune` updated for the tuple value.
  Regression: `test_oracle_rejects_payload_swap` (rebinding rejected, happy path works,
  replay still blocked).
- `PolicyEngine.max_fee_sats` now **fails closed when the fee is unknown** (`fee=None`
  previously passed a fee-capped policy).
- `unlock()` zeroizes + `munlock`s the **old** master key before installing a new one
  (re-unlock no longer leaked the prior key in RAM or left pages pinned).
- `destroy(force=True)` Python fallback now chmods read-only files before shredding.
- `retrieve()` no longer loses a valid decrypt if the post-read metadata save hits a
  full/read-only disk.

Docs: README/SECURITY updated to state what is actually shipped (PolicyEngine,
Shamir K-of-N ceremony) and the real test count.

### bankon-ord 0.1.1-alpha

- **Wallet isolation hardened** (`isolation.py`): ordinal markers now match as **token
  prefixes**, not substrings — `landlord`, `wordpress`, `accord`, `password` no longer
  qualify as ordinal wallets, while `ordinals`/`inscriptions` plurals still do.
  Regression: `test_isolation_rejects_cardinal_substrings`.
- **`guard_mutation` fails closed on unknown balance** (a balance-fetch hiccup can no
  longer wave a hot wallet through); explicit `allow_unknown_balance=True` to override.
  Regression: `test_guard_fails_closed_on_unknown_balance`.
- `ord_cli.py`: `inscription()` no longer calls `list` with a non-outpoint arg; new
  `output()` method for outpoint lookups.

### bankonOS 2.0.0 (fixes)

- `deploy.sh --help` works (usage() defined before the arg loop, exits 0).
- `COINS=` values are character-validated (shell-injection rejected).
- `--log` flag parsing no longer aborts under `set -e` in `deploy.sh` / `install.sh`.
- Enclave apkovl tar is built with `--numeric-owner --owner=0 --group=0` (was uid 1000).
- `.gitignore` covers `_stage/`, `_lb/`, `*.apkovl.tar.gz` build artifacts repo-wide.

### Verified not-bugs (audited, confirmed sound)

HKDF salt reuse (correct domain separation), GCM nonce handling, Shamir GF(2⁸) table
indexing, mlock ctypes usage, testnet cookie subdir, oracle loopback binding.
