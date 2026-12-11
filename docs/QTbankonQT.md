# BANKON QT — Complete Reference

The native desktop face of BANKON: a **PySide6 / Qt Widgets** diagnostics & node-control app for a
running Bitcoin Core — *"the agnostic face of Bitcoin Core."* This document is the authoritative
reference for the **shipped** app (`bankon-qt/`) and reviews the four aspirational `docs/qt/` guides
against what is actually built, so the design intent and the implementation gap are explicit.

> **One-line truth:** BANKON QT is a Qt **Widgets** app under **software rendering** (Intel HD 3000),
> reading one Bitcoin Core instance, resilient during IBD. The `docs/qt/` guides describe a future
> **Qt Quick 3D** chain-agnostic globe; this app implements their *hardware-independent* substance
> today and defers the GPU/multi-chain parts. See [§7](#7-review-of-the-docsqt-guides).

---

## 1. Run it

```bash
~/bankon-tools/bankon qt          # or: ~/bankon-tools/bankon-qt.sh
```
First run installs **PySide6** (~150 MB, one-time). The launcher forces **software rendering** with
`QT_OPENGL=software` because the Intel HD 3000 GL driver black-screens — the same reason the node
itself runs headless. Requires a `DISPLAY`.

> **HD 3000 gotcha:** use **only** `QT_OPENGL=software`. Adding `LIBGL_ALWAYS_SOFTWARE=1` or
> `QT_XCB_FORCE_SOFTWARE_OPENGL=1` forces a GL path that hangs — the process runs but **no window
> appears**. `QT_OPENGL=software` alone loads fast.

Manual launch:
```bash
cd ~/bankon-tools/bankon-qt
QT_OPENGL=software python3 bankon_qt.py
```

---

## 2. Architecture (as built) — MVVM service layer in Qt Widgets

The app follows the master guide's **MVVM service-layer discipline** without QML: a clean data layer
(`services/`) and chain abstraction (`adapters/`) under thin widget **views** (`bankon_qt.py`).

```
bankon-qt/
  bankon_qt.py            # views + Main window, toolbar, timers, ZMQ wiring
  geomap.py               # 🌍 the world node explorer as ONE module (globe · flat · flat-earth · advanced) — host contract via bind()
  pricecard.py            # 🪙 PriceFeed · PriceCard · PriceChip — public price, zero node coupling, droppable into any Qt project
  services/
    rpc_service.py        # rpc() → Console cache (resilient) w/ direct-node fallback; rpc_cached, synctip, fetch_json, flag
    zmq_service.py        # ZmqService(QThread): subscribes hashblock → block(hash,seq) signal (push refresh)
    geoip_service.py      # GeoLite2 City+ASN readers: geolocate(ip), asn(ip), WORLD outlines
    geodesy.py            # WGS84 constants, geodetic_to_ecef, great_circle_points (slerp arcs)
    network_view.py       # known_nodes(): whole network from getnodeaddresses (addrman), geolocated
  adapters/
    base.py               # ChainAdapter ABC (health_check, get_height, get_balance, build_tx, broadcast_tx, anchor, verify_anchor)
    bitcoin_core.py       # BitcoinCoreAdapter (CAIP-2 bip122:…) over rpc_service + WaaS
```

**Why Widgets, not QML:** the guides recommend Qt Quick 3D for its GPU scene graph. Under software
rendering on the HD 3000 that scene graph *regresses*, so Widgets is the pragmatic choice here; the
MVVM separation the guides actually care about is adopted regardless. QML/3D is the GPU-host target
(see [roadmap.md](roadmap.md)).

---

## 3. Data flow & IBD resilience

The node spends long stretches lock-bound during IBD, so the app never depends on a single live RPC:

- **Cache-routed RPC** — `rpc()` calls the **Console** proxy (`:8090/api/rpc`), which serves
  last-known cache instantly and is **concurrency-limited** so it can't flood the node's work queue;
  if the Console is down it falls back to the node directly (cookie auth).
- **Sync from the log** — the gauge reads `/api/synctip` (a tail of `debug.log` `UpdateTip`), which is
  always current with **no RPC**, plus a "+N blocks since last refresh" delta.
- **ZMQ push** — `ZmqService` subscribes to `zmqpubhashblock` (tcp://127.0.0.1:28332); each new block
  triggers `do_refresh()`, so updates are event-driven and the rate timer is a fallback heartbeat.
- **Off the UI thread** — every RPC/HTTP call runs in a `QThread` worker (`spawn` for RPC,
  `spawn_fn` for arbitrary fetches); results marshal back via queued signals. The UI never blocks.
- **Central refresh** — `Main.do_refresh()` drives the active tab from the timer / ↻ button / ZMQ /
  tab-switch and stamps `↻ HH:MM:SS · every <rate>`.

---

## 4. The tabs

**☰ ₿ANKON — the single tab point.** One toolbar button (or **Ctrl+K**) opens every view as an accordion in the style
of the GNOME applications menu: a search line that filters across all sections (Enter opens the first match, Esc
closes), then **📊 Main events · diagnostics · 🧪 Advanced · 🧰 Tools** — one section open at a time, remembered. The
sections are read live from the two tab rows, so a tab dragged or moved between rows moves in the menu too. It is a
module (`navmenu.py`, `NavMenuButton(groups_fn)`), and its web twin `shared/navmenu.js` (`BankonNav.mount`) is mounted
on the Console and the WaaS, so the whole dApp shares one way in.

Tabs are **drag-and-drop re-orderable** — grab a tab and drop it where you want it; the
chosen order **persists across sessions** (QSettings), and tabs a saved order doesn't
know keep their default place.

The **🛠 Admin** toolbar button opens the **ADMIN popup** — every toolbar toggle (Geo Map,
SPINTRADE, invert, blackICE, refresh rate, thermal pause) as two-way mirrors, plus admin
actions (refresh-all, open Console/WaaS, clear RPC cache, wipe `.history` with confirm,
reset saved layout) and a **🧊 I.C.E — the tool** section: open the console's ICE tab or
launch the full standalone controller (`~/ICE/ice.py`). **🖤 blackICE is the high-contrast THEME plus a
read-only I.C.E. overview tab (quick metrics); 🧊 I.C.E is the tool** — the thermal wall + RF kill-switch (AIRGAP) + forensics; per
`ICE.md` the admin only *links* to it, every ICE action executes in ICE itself. The popup
**auto-opens at startup when it was open last time** (default on, remembered), docked
beside the globe. It follows the ₿ANKON launcher's window choreography: **⚓ DOCK**
parks it (**geo map** — its birth dock, console right/left/banner, **launcher right/left**
— the GTK launcher is found cross-process via wmctrl, screen corners, or open space) and
**📞 CALL console** summons the console window to the popup's display — the windows find
each other even across multiple displays. The popup **begins life docked on the geo map**
(the geo display's corner when the tab is up, the tab area otherwise) and can then be
moved as preference. Resizable; drag the **⠿ grip** and drop it — on the geo display,
near a console or launcher edge, or in a screen corner it snaps to that dock, anywhere
else it claims that open space — and both the dock choice and exact position are
remembered across sessions.

| Tab | What it shows |
|-----|---------------|
| **Overview** | Live sync gauge (log-based, candle-green ramp ≥51%→99%, **100 % VERIFIED in candle green**), twelve reflowing stat tiles: chain · height · headers · verify % · peers · mempool · size on disk · IBD · **CPU % · ₿ core** (host busy + bitcoind's own share from `/proc`, % of one core) · **memory % · ₿ core** (host + bitcoind RSS) · load / temp · **processing power** (what the kernel leaves: 100 % − `intel_powerclamp` idle injection × the cpufreq cap, live GHz of max — orange when throttled, red when ≥30 % idle-injected). **Entering a display opens its tweaks** — a click on *processing power* offers three CPU caps (❄ cool 60 % · ⚖ balanced 80 % · 🔥 full 100 %, the default; `cpufreq scaling_max_freq` via polkit), a click on *CPU % · ₿ core* offers three live Core dial levels (🐢 quiet · ⚖ balanced · 🔥 full) that never write `bitcoin.conf`. Datadir card in ₿ orange (amber = low, red = full) with the log-scale disk runway beside the file list; the log panel's **⬇ Export ▾** menu offers the last 1,000 / 20,000 / 200,000 lines, each labelled with what you get (rotated segment + live file). The datadir card's chart is the **chart desk** (`chartdesk.py`, a module): pages **💾 runway** (the disk projection) · **🪙 ₿ price** · **⛽ fees** (the Console's 5-min fee log) · **🕸 network** (BANKON's per-minute net samples). The price page's chooser exposes **everything the CoinGecko free tier offers**: price / candles (OHLC) / 24 h volume / market cap, spans 24 h → max, and every quote currency it supports (USD first, sats and BTC included), cached an hour on disk and shared by every BANKON process so the free tier is never hammered (a 429 backs off 75 s and says so). Studies at the TradingView bar, in-house QPainter: **〰 EMA ribbon · ◫ Bollinger · ▮ volume · ⫽ MACD · ⟋ RSI** — click to show, right-click for its **three** sane settings (fast / standard / slow …). Hover = crosshair + a readout of every value at that instant; wheel = zoom in time around the cursor; drag = pan; double-click = whole span. It repaints only on input or data, never on a timer |
| **Node** | Node state (running/booting/validating/stopped), Start/Stop, live `debug.log` stream, "what/how/where Bitcoin Core is doing" |
| **Network** | Peer table (addr, subver, direction, ping, height) |
| **Net Map** | EtherApe-style on a deep-space backdrop (radial vignette, starfield of addrman nodes): our node is a glowing **₿ emblem** at the centre, connected peers ride two **orbits** (outer = fast ping ≤ median, inner = slow; the orbit aspect follows the pane), linked by **curved glow lanes** — in and out bow apart like a lens, width ∝ share of bytes, crispness = link quality. Nodes are lit spheres with a **halo ∝ traffic** (blue→green→orange), ring = inbound / ★ favourite, labels on dark plates with the privacy net coloured (🧅 onion purple · 🌀 i2p teal · ipv6 blue); a legend chip sits in the view. Traffic animates as **comets** — bright head, fading tail laid against the direction of travel (orange streams IN, green OUT), **brightness = link quality** (measured ping) |
| **Geo Map** | **A module** (`geomap.py`) — include/remove it with the toolbar 🌍 toggle, or drop it into another project (see its docstring; public network data only, never a key). The **whole known network** (addrman, geolocated) as a density layer + connected peers with **great-circle arcs** + **ASN/org** colour & tooltips; EPSG:4326 plate carrée; disclosures (arcs inferred, geo approximate). **🎯 accuracy** toggle draws each address's GeoLite2 `accuracy_radius` circle (globe + flat + flatearth, tier in tooltip, median in caption); legend tallies peers **by country / speed (ping) / uptime**; **🕐 tz** picks UTC (default) / local / fixed offset for every stamp; **🪙 ₿ price** is an OPT-IN CoinGecko free-tier poll (casual, once an hour) drawn completely in-house as an overlay with each price **marked on the hour** — off = zero external contact. The feed is **one `PriceFeed`** shared by the map's card, the **toolbar 🪙 chip** (click = on/off) and any card you pin: **drag the chip onto a tab** (its page or its name in either tab row) and a price card lives there — move it, resize it, right-click to remove; placements are remembered. The whole thing is `pricecard.py`: public data, no node, no wallet, never a key — safe to share and to drop into any Qt project (`python3 pricecard.py` is a demo). Packet flow rides the great-circle arcs as **comets** whose tails bend with the sphere (heading adapts to the projected angle; brightness = link quality) and now **follows the actual activity**: a 5 s `getpeerinfo` poll while the map (or an extracted world) is on screen re-drives every comet in place from monotonic byte deltas (a sample whose counters did not move is the console's cache and is skipped, so comets never flicker to zero; a light EMA keeps the variance and damps the jitter). **Level of detail** — the global view names only what matters (hovered, ★, medals, live flow) and draws UTC meridians every 30°; **zoom in** (wheel, `+`/`−`, 0.6–8×) and addresses appear past 1.6×, place lines past 2.6×, every UTC hour named at the equator past 2×, and the 🏙 cities past 2.2×; the texture is resampled finer as you get close. The flat map zooms the same way (wheel, drag to pan) with UTC hour names and city labels as scale-free items that thin out at the global scale. **Motion mapping**: every input lands on `GlobeWidget.motion(spin, tilt, zoom, fling)` with the mouse/keyboard gains in one `MOTION` table — the place a touch, gyro or gamepad mapping goes. **🌐 +globe extracts the world as a ball** in its own window: drag to spin, wheel to zoom into the cities, arrows to turn, Home to re-centre on your node, resize the window to resize the world — same live data, same LOD. **Second iteration:** **☀ the real sun** — day and night from the UTC clock (declination + equation of time, ≈ ½°): the globe's lit hemisphere with a soft twilight terminator, the flat map's night shade and ☀ subsolar point, refreshed every minute (toggle, on by default); **zoom toward the cursor** — wheeling over a country dives into that country, **double-click a node** to centre on it at 4×, double-click empty globe for the whole world; **only the visible window is rendered** when zoomed (up to one sample per screen pixel, capped at a million, instead of a stretched 1024² disc) so deep zoom stays crisp and cool on the HD 3000; great circles go from 36 to 120 samples past 2.5×; **pinch** zooms and twist spins (Qt gesture → the same `motion()` API); comets **pace by measured latency** (a 50 ms link zips, a 600 ms link crawls) and a **real burst** (rate more than doubled, above 2 KiB/s) swells the head for a few seconds then decays. **Third iteration — into the spinning globe:** **press and hold** inflates the world toward the point under your hand (≈ 2× a second, up to 8×); **double-click deflates** it back to the whole world, animated, keeping the view; a plain click on a node centres on it; the auto-spin slows the deeper you look (÷ zoom^0.7) so the ground does not fly past; **right-click a peer** → **📜 Logs** (the Logs tab searches the whole debug.log for that peer's host) · **📡 Net Log** (the table narrowed to that peer's connection events) · 🎯 centre — the same menu in the extracted 🌐 world. Every globe point (peers **and** our node) answers **on hover** with its actual data — ip · location · ±km accuracy · speed (ping + live ▼/▲ B/s) · traffic · uptime · direction (gold ring on the hovered point). The **🏠 local node overlay** (top-left, in-house QPainter) shows this machine's node **prominently** from actual data — NODE (height · sync % · agent) / NET (peers · live ▼/▲ totals · our address) / BLOCKS (tip · age · headers), each line a toggle — with the **time in the chosen timezone** riding its header. The **📡 feed** toggle fills the globe's right flank with local-node output — live connection activity (from this node's log, geolocated) over a **🧾 transactions** feed (mempool Δ + connected blocks with tx counts); the **left flank stays clear for the 🛠 admin's geo-map dock**. The **🏆 marks** toggle reuses what the Network / Net Map tabs already know, on this display: ★ promoted (addnode) peers get the gold ring, the measured-fastest nodes (`/api/node/fastnodes` score/ping) wear 🥇🥈🥉 medals (rank + score + measured ms join the hover card, along with the peer's agent), and `listbanned` addresses appear as red ✖ at their geolocation. **🔬 Advanced** is ₿ANKON network science from this node's live data: **🩺 network health** (country/ASN Herfindahl concentration → plain eclipse-risk verdicts, transport mix, ping distribution) and **📏 latency vs distance** (geodesic distance → light-in-fiber RTT bound vs measured ping → per-link efficiency %) — no external calls |
| **₿TC.oracle — block race & settings** | From the Console (always measuring): **fastest to a new block** (the peer that announced the most of the last 24 blocks first, from Core's own *Saw new header … peer=N*; tooltip ranks ten) · **block → connected tip** (median seconds from first announcement to connected tip) · **transactions / block · per s** · **settings compared** (`/api/peerratio` buckets per `maxconnections` / trial arm: out : in, ↓/↑, cost × the average) |
| **₿TC.oracle — network speed & connection efficiency** | Six readings from this node's own RPC: **network speed** (headers − blocks: how far the tip lags what the network announced, and the measured connect rate per 10 min against the network's 1 — when blocks are downloaded but connect slowly the limit is validation, not peers) · **connections in / out** and their ratio · **per peer ↓/↑ by direction** (live byte deltas between samples) with median ping per direction · **block data by direction** (`bytesrecv_per_msg` block · cmpctblock · blocktxn · headers, per peer-hour) · **efficiency in vs out** (share of bytes that move the chain; how many inbound peers one outbound is worth to your chain) · **optimal in : out** — reciprocity from the evidence: outbound is fixed by Core at ≈ 10 + manual whatever `maxconnections` says, so the ratio is the inbound count whose upload equals what your outbound peers download |
| **Mempool** | size, vbytes, memory, min relay fee |
| **Blocks** | Live chain tip (cached) + avg blocktime + recent-blocks table (from `/api/recentblocks`) |
| **Indexes** | txindex height / tip / % (live), refresh-stamped |
| **RPC Console** | Run any read-only whitelisted RPC |

---

## 5. The network view (single instance, no external API)

Both maps source the network from **one Bitcoin Core instance** via `getnodeaddresses` — the node's
addrman, which *is* the `getaddr`-gossiped reachable set (the same mechanism Bitnodes crawls).
`services/network_view.py::known_nodes()` pulls it, geolocates each IP with GeoLite2 (City + ASN),
and caches ~3 min. This is deliberately **no third party** (bitnodes.io is unreliable/down). Edges
are *inferred* (Core exposes no peer-edge list) and IP geolocation is approximate — both disclosed
in-UI.

---

## 6. Theming

Multi-chain palette (Bitcoin orange, Polygon purple, Ethereum blue, cash green; Cardano-blue/Solana
accents), **BANKON corporate blue/grey**, an **electric-blue auric shimmer** on the outer periphery
(animated `QGraphicsDropShadowEffect`), and a **candle-green** sync gauge that ramps from dark
(<51%) to candle green (`#16C784`, ≥99%) and flips to **FULL NODE** at 100%.

---

## 7. Review of the `docs/qt` guides

The four guides in [`docs/qt/`](qt/) are **aspirational target architecture**. How BANKON QT relates:

| Guide | Implemented | Adapted | Deferred |
|-------|-------------|---------|----------|
| **Master Architect Guide** (RPC+ZMQ, ChainAdapter, OP_RETURN anchor, MVVM) | ZMQ push; `ChainAdapter`/`BitcoinCoreAdapter`; OP_RETURN anchor (`bankon-waas/anchor.mjs`, regtest-proven); MVVM service layer | QtWidgets instead of QML/Qt Quick | EVM/Foundry, Algorand/x402, DAIO, SATPAY adapters |
| **Engineering Reference** (QML house style, tooling, LGPL matrix) | Off-UI-thread threading discipline; dynamic-link posture | Licensing read as **GPLv3 (client crypto) + MIT (infra)**, not Apache-2.0 | `qmllint`/`qmlformat`/QML module tooling (N/A to Widgets) |
| **3D Globe Reference** (Qt Quick 3D, WGS84, geodesics, instancing) | WGS84 geodesy (`geodesy.py`), great-circle slerp arcs, GeoIP, ASN colour | Density layer rendered to a 2D pixmap (the "instancing for tens of thousands" idea on a software renderer) | The 3D Qt Quick 3D / QRhi globe (needs a GPU) |
| **Clean-house allchain Globe** (no Cesium/WebEngine/Tauri; span `allchainz`; 3-tier sources) | Clean-house affirmed (zero web engine); Tier-2 self-crawl via `getnodeaddresses` for Bitcoin | Single-chain today | `allchain` registry, GlobeNode/GlobeEdge, multi-chain layers, cross-chain arcs |

**Net:** the science and structure the guides insist on (WGS84, slerp arcs, MVVM, ZMQ, clean-house,
single-node sovereignty) are **in the app today**; the GPU 3D globe and multi-chain `allchainz`
expansion are the forward path, gated on a GPU-capable host and the proprietary `allchain` registry.

---

## 8. Environment & config

| Var | Default | Purpose |
|-----|---------|---------|
| `BANKON_CONSOLE_URL` | `http://127.0.0.1:8090` | Console cache the app routes RPC through |
| `BANKON_WAAS_URL` | `http://127.0.0.1:8088` | WaaS (Create-Wallet button, adapter anchor/broadcast) |
| `BITCOIN_RPC_URL` / `BITCOIN_COOKIE` | `:8332` / `~/.bitcoin/.cookie` | direct-node fallback |
| `BANKON_GEOIP` / `BANKON_GEOIP_ASN` | `../geoip/GeoLite2-*.mmdb` | GeoIP databases |
| ZMQ | `tcp://127.0.0.1:28332/3/5` | requires `zmqpub*` in `bitcoin.conf` (+ node restart) |

---

## 9. Troubleshooting

- **Black screen / GL crash** → use the launcher (software-rendering flags); never run raw `bitcoin-qt`-style GL here.
- **Tabs empty during IBD** → expected; the node is lock-bound. Data fills from cache/log as gaps open; the ↻ stamp confirms refreshes are firing.
- **Net/Geo Map sparse** → `getnodeaddresses` is starved during heavy IBD; it populates when the node has capacity (off-thread, never blocks the UI).
- **ZMQ chip shows `○`** → `zmqpub*` not in `bitcoin.conf` or node not restarted; the app falls back to timer/log refresh.
- **GeoIP "DB missing"** → ensure `geoip/GeoLite2-City.mmdb` (+ `GeoLite2-ASN.mmdb`) exist.

---

## 10. Latest updates (2026-07)

Tab-by-tab, the current shipped behaviour:

- **Net Log** — gained a **peer filter** (address substring or `#id`), the landing point of the Geo Map's right-click. Rewritten from a plain text stream into a **detail table** (backed by
  `GET /api/nethealth`-style enrichment in `/api/netactivity`): time · event (colour-coded) ·
  peer id · role (outbound-full-relay / block-relay-only / manual / inbound / feeler) ·
  transport (v1 grey / **v2 encrypted green**) · **client** (subver, e.g. `Satoshi:31.0.0`) ·
  peer height · network class (ipv4/ipv6/tor/i2p/cjdns) · address · **note** (fail/disconnect
  reason, column auto-hides when empty). A live **summary bar** (tallies, transport/network mix,
  local addresses) and a **kind filter** sit above it. Currently-connected peers are shown as
  fully-populated rows from `getpeerinfo`; a session address cache backfills disconnect lines.
- **Blocks** — the **txs** column is populated (per-block `nTx`, enriched server-side); columns
  hug their content with the **hash column** absorbing slack (full hash retained for the detail
  dialog); tx counts right-aligned.
- **BTC.oracle** — the mesh graph is now a **calibrated block-interval timeline**: whole-minute
  gridlines (faint 1-min minor, labelled 5-min major), the **10-minute protocol target** highlighted,
  y-axis anchored on the actual average (15-min baseline) so ~10-min intervals fill the height, and
  the **average measured to the second** (`avg 9m 43s`). Three new stat cards — **avg peer ping**
  (avg/min ms across peers), **network ↓/↑ rate**, **network total ↓/↑** — from `/api/nethealth`.
  The **Quiet / Normal / Verbose / Scientific** verbosity now actually drives the measurement log
  (Quiet = id · Normal = +txs/interval · Verbose = +mined-time/hash · Scientific = +tx/s and async
  `getblockstats` economics), the log **seeds recent blocks on open** (no more waiting for a new
  block), and changing level re-logs the latest block immediately.
- **Indexes** — added an **on-disk size** column (background `du`), per-index **tooltips** describing
  what each enables, **total index disk** in the header, and an **Export UTXO snapshot** control
  (`dumptxoutset latest` → `POST /api/index/export-utxo`) with an explicit note that the raw indexes
  are node-local and non-portable — a UTXO snapshot is the shareable artifact (`loadtxoutset`).
- **Window sizing** — the main window sizes to **92 % of the screen it opens on** (centred, clamped
  to the display), so it is usable on any monitor without manual resizing.

---

*See also: [Console server reference](server.md) · [QT roadmap](roadmap.md) · [the four design guides](qt/) · [Console](console.md) · [Architecture](architecture.md) · [NAV](NAV.md).*


## 11. Measurement accuracy (2026-12-10)

- **Rate units — three choices, up to tera.** Click the ⇅ chip in the toolbar: **binary** KiB/s · MiB/s · GiB/s · TiB/s
  (default — the kernel and RPC count in 2^10), **decimal** kB/s · MB/s · GB/s · TB/s (how disks and ISPs label), or
  **bits** kb/s · Mb/s · Gb/s · Tb/s (how links are sold). Sizes follow the byte choice (TiB / TB). One switch, every
  surface — the Geo Map, I.C.E. pages and chart desk receive the same formatters. Σ scientific still shows the exact integer.
- **Disk monitoring — accuracy audit** (`services/hd_audit.py`, Overview → datadir card → **🔎 Audit**, or
  `python3 -m services.hd_audit`): every disk number the UI shows checked against an independent reading on the same
  instant — device size, free and used space (UI's `df` vs `os.statvfs` vs psutil), chainstate / indexes / wallets
  (the UI's cached `du` vs a fresh one), and **Core's `size_on_disk` vs the blk + rev files on disk** — each with its
  tolerance, its reason, and a **relative error to 18 decimals (round half up)**; plus live I/O from the kernel's
  counters (reads/s, writes/s, MB/s, busy %). First run 2026-12-10: **7 of 7 within tolerance** (largest relative error
  0.0000066, free space moving while Core writes) — and the SOLID disk **94–100 % busy** while synced.
- **₿ precision converter** (☰ menu → Tools): BTC · mBTC · µBTC/bits · sat · msat · USD (live 🪙 price), exact
  `Decimal` (never float), any number of decimals up to **18**, and the **last digit** as a setting — **round half up**
  (default, …5 rounds up) · **as is** (enforces **18 digits of accuracy**: every result carries exactly 18 decimals,
  the digits as they are, never rounded — anything past the 18th is cut and flagged) · **truncate**. Flags amounts that are not a whole
  number of satoshis (below on-chain resolution). `services/precision.convert()` is the API; `python3 -m services.precision`
  self-tests it. The shared 18-dp core (`dec18`, `pct18`) now rounds **half up** at the 18th decimal too.

- **Chart desk — readable lower panes (2026-12-10).** VOLUME, MACD and RSI each have their own header with the latest
  values in their line colours, a right-hand scale and more height (each ≥ 64 px; the price never below a third).
  **Volume**: bars green when the price closed up, red when down; the latest value scaled (k/M/G/T) and *now × avg*.
  **MACD**: MACD (blue, thicker), signal (orange), histogram (green/red) with ± scale and zero line, and the crossover
  named — *bullish — MACD above signal* / *bearish — below*. **RSI**: shaded overbought (≥ 70, red) and oversold
  (≤ 30, green) zones, 30 · 50 · 70 scale, the latest value and its zone named. **⤢** opens the whole desk in a large
  window that follows the desk's series and study buttons.
- **Overview log panel (2026-12-10).** A **🩺 diagnostics row** directly under the buttons — what the log monitor watches,
  refreshed with the log: ⛓ tip and how long ago, the peer that announced it first, **announce → connected tip** time
  (green ≤ 15 s · orange ≤ 60 s · red beyond), peers out · in, transactions relayed in the visible window (↓ in · ↑ out,
  per minute), and warnings / errors / unreachable dials / handshake drops (green ✓ when there are none). The last tip and
  first-announcer are remembered between refreshes (250 lines of `debug=net` is only seconds) and fall back to the
  Console's block race. **Buttons with depth**: a raised gradient that visibly presses in, and each button answers for
  itself — *⧉ Copy* turns green and reads *✓ 250 lines*, *⬇ Save* reads *✓ saved* — for 1.6 s. **sizes ▾** on the log
  panel and the Logs tab: Core's *(1610562 bytes)* as logged (default), binary *(1.54 MiB)* or decimal *(1.61 MB)* —
  display only.
- **Chart desk at TradingView quality (2026-12-10)** — techniques read from tradingview/lightweight-charts (Apache-2.0) and
  re-implemented, credited in `chartdesk.py`: price-axis ticks from a power of ten divided by 2 · 2.5 · 2 in three rotations,
  ≥ 2.5 font-heights apart (rounded in the DISPLAYED unit — KiB/s, kB/s, kb/s); weighted time axis (year > month > day >
  hour; heaviest labels win, month/year bold); the optimal candle-width curve with wick parity, TradingView's own up/down
  colours; crisp pixel-aligned grid, wicks and crosshair; dashed crosshair with the price boxed on the price axis and the
  time boxed on the time axis; a dashed last-value line with its coloured axis label; a five-bar right offset; area fill
  under line series; a legend top-left that always shows the latest values and follows the cursor. **Studies only where
  they mean something**: MACD / RSI / ribbon / Bollinger appear on the price page only, and a study pane is drawn only
  when there are enough points for its maths (MACD slow + signal, RSI n + 1). Pages are one readable dropdown. The
  network page reads the Console's always-on peer history (not the Qt evidence trail, which is wiped on exit by design).
- **CPU to the nanosecond** — bitcoind's share is measured from `/proc/<pid>/task/*/schedstat` (ns on CPU, every thread)
  over a monotonic nanosecond clock, as an exact 18-decimal percentage (Σ scientific shows it; the tooltip gives the raw
  ns). The Console's `/api/system` `core` does the same with BigInt maths (`cpuPct18`, `hostPct18`, `cpu_ns`, `wall_ns`).
- **Price isolation from the Geo Map** — `pricecard.py` loads the price client only inside a fetch, so importing it for
  the 🪙 card's drawing (as the Geo Map does) never loads network code; the only fetcher is the shell's one PriceFeed.
- **⛽ mempool — accordion (2026-12-10):** single click on the docked panel's header **opens** it; the **first double-click folds it up**; a double-click while folded (or press-and-hold, or ⤴) sends it back to its own `mempool` tab. Fold state remembered. Lowercase title.
- **⛽ Mempool docks into the Node tab (default)** — the wide space right of the node's status and controls holds a framed
  Mempool panel (all eight readings, refreshed with the Node tab). **⤴ to its tab**, a double-click or a press-and-hold on
  the panel's header closes it back into its own Mempool tab in the menu bar; a double-click or press-and-hold on the
  Mempool tab name docks it again (a drag still reorders — moving the mouse cancels the hold). Remembered
  (`mempool/docked`). The mechanism is generic (`DockPanel`, `TwoRowTabs.on_tab_gesture`).
- **₿TC.oracle — ₿ price on the hour** — the last hourly mark, the change over the last hour, the 24 h low / high and the
  σ of hourly returns (18 decimals in Σ scientific), read from the shell's one PriceFeed: the oracle opens no connection.
- **🌍 GEOmap.oracle (option in the ₿TC.oracle)** — the Geo Map's 🔬 network science (country / ASN concentration and
  eclipse-risk verdicts, latency vs distance) embedded under the oracle, reading the Geo Map's live peers; off by default.
- **Chart desk — peek zoom (2026-12-10).** **Press and hold** zooms in steadily around the cursor; **two fingers** (touchpad
  two-finger scroll, or a pinch) zoom too; a quarter of a second after release the view **springs back** to the default,
  animated. The mouse wheel still zooms for keeps (TradingView behaviour); a press-and-drag still pans (moving cancels the
  hold); double-click resets.
- **Chart desk — speed on software rendering.** A paint took 1.34 s (two antialiased 2 px paths over 720 points), so every
  crosshair move cost over a second of CPU and starved the app's timers. Now: lines are thinned to ≤ 2 points per pixel
  column, drawn with a cosmetic 1 px antialiased pen (measured 1.8 ms vs 164 ms; bolder lines are two passes ½ px apart),
  the area fill is a plain polygon, and the chart is a cached layer — the crosshair redraws only itself over it. A full
  paint is ~0.19 s, a crosshair move a few ms.
- **Time precision (right-click Σ).** Durations in seconds (default — sane actual), milliseconds or microseconds. Local
  measurements are sub-second exact; log-derived times are whole seconds unless `bitcoin.conf` has `logtimemicros=1`.
- **Accordion cards → the top menu (2026-12-10).** The Geo Map's **🪙 ₿ price** and **🏠 ₿ANKON node** cards:
  double-click the title → **one line** (price · hour's change · time / clock · height · peers); double-click the line →
  it moves **into the top menu** (its own slim row under the toolbar, visible from Overview and every tab); single click
  on a one-line card → full card again; double-click it in the menu (or right-click → ↩) → back to its card on the map.
  The menu row takes the whole width and follows every resize: wider shows more fields, narrower drops the least
  important first (Core version, then sync, tip age, peers), then elides; a tall bar stacks the slots in rows. A card
  directly under the price card slides up when the price shrinks and back down when it grows. All remembered.
  **🌍 GEOmap.oracle** (inside ₿TC.oracle) is the same accordion: click opens · double-click folds · double-click folded → off.
- **Buttons — sharper outer shading:** a light top edge, a dark 3 px bottom edge and a three-stop gradient; pressing
  sinks the label 2 px.
- **flatearth — every connection, and the 📜 scroll.** The flat earth crops to the disc's square, and the strip of peers
  with no map position (Tor · I2P · CJDNS · unmapped) used to fall outside it — on this node that was 15 of 23 peers.
  They now have their own band under the disc, all of them, coloured by network (onion purple · i2p teal · cjdns
  orange) with counts. **📜 scroll** (default on) draws the disc as an old chart unrolled from a scroll: parchment with
  fibres and foxing, ink coasts and dashed borders, a degree-ruled rim, a cartouche, a compass rose and two rolled
  rods; arcs are red-brown ink. Off = the dark chart.
- **Every connection shown (2026-12-10).** Counted against Core: `getnetworkinfo` 25 · `getpeerinfo` 25 · Geo Map
  25 on the flat map, 25 on the flatearth, 25 on the globe (8 on the sphere + 17 in its band). Before: the flat map
  capped the no-position strip at 12 (4 missing) and the globe drew only the 8 located peers (16 missing). Inbound Tor
  arrives from 127.0.0.1 (the local Tor proxy) and is labelled onion. The info line reads "✓ shown N of N connections";
  the globe names peers on its far side.
- **🌐 allnodes** (was "world nodes", off by default): Bitnodes-style census of every node this node knows — by
  network, located vs without a position, de-duplicated by address-port. Connected peers keep their circles (ringed
  over the cloud) on the map and their ringed dots on the sphere. See [inspiration-bitnodes.md](inspiration-bitnodes.md).
- **Connection direction vs traffic direction (2026-12-11).** Two different truths, now two separate colour pairs.
  *Who dialled* — dots and arcs: **blue = ₿ANKON dialled out · violet = the peer dialled in** (dot size = traffic).
  *Which way the bytes flow right now* — the comets, unchanged everywhere in ₿ANKON: **orange = data IN · green = data
  OUT**. Before, a dot turned green once it had carried 1 MiB, hiding its direction, and orange meant both "inbound
  peer" and "data in". Peers without a map position: fill = direction, ring = network (onion amber · i2p teal · cjdns
  rose). The info line leads with "↗ out N · ↙ in M". Verified against `getpeerinfo`: 33 of 33 peers, 0 direction
  mismatches; live rates are per-peer byte-counter deltas every 5 s (sum matched Core's own hourly average).
- **Flat map — drag to move, with wrap (2026-12-11).** Drag anywhere to pan, at any zoom; the view wraps endlessly
  **east–west** (geographically true: the Pacific can sit in the middle, arcs run on across the date line) and
  **north–south** (a straight repeat — over a real pole you come down the opposite meridian — so both pole seams are
  marked "repeat, not geography"). The map is rendered once per redraw into the 8 tiles around it (measured 94 ms
  incl. tiles); the centre re-anchors onto the real map at each edge, so there is no jump. Comets and hover/click run
  on the real map. **Zoom and position now survive data refreshes** (before, every refresh re-fitted the view and left
  the zoom counter wrong). Wheel = zoom · drag = pan · double-click = whole world, centred. flatearth (a disc) pans
  within the disc, no wrap.
- **🖤 blackICE opens the I.C.E. overview (2026-12-11).** The toolbar's 🖤 blackICE switches to the high-contrast light
  theme and opens a 🖤 blackICE tab first — 15 frosted, state-tinted tiles (link · radio · gateway · Wi-Fi drops as
  events · peers · networks · reachability · latency · bandwidth · chain tip · announce→tip · netkeep · CPU · wall ·
  evidence) under one verdict (ALL CLEAR · WATCH · ACT). Off returns to the dark theme and the previous tab. Detail
  and sources: [ICE.md](ICE.md).
- **📡 Net Log shows its data (2026-12-11).** Routine Wi-Fi link samples no longer flood the table (link changes stay);
  disconnects borrow role/transport/client/network/address from the peer's own connect event; short-lived peers are
  labelled; fixed column widths (render 49 → 23 ms). See [ICE.md](ICE.md).
- **One ₿ANKON at a time (2026-12-11).** The app takes a lock (`$XDG_RUNTIME_DIR/bankon-qt-<uid>.lock`) and listens on
  a local socket; a second launch — desktop icon, launcher START, a script — brings the running window to the front and
  exits. The launcher does the same (flock). Found while testing: a copy started by the launcher's START and one started
  from a script were running side by side; the guard now makes that impossible on every route.
- **Its own boot record.** ~25 s after start, once the window is up and the node answers, the app writes
  `bankon-qt/boot/last-good-boot.log` (and `boot-<time>.log`, newest 5 kept): time, pid, commit, ready-in seconds, tab
  count, node height/headers, peers out/in, Console URL, and this boot's section of `bankon.log`. All off the UI
  thread; git-ignored.
- **`bankon.log` is always written.** `bankon-qt.sh` appends the app's output (unbuffered) to `bankon-qt/bankon.log`
  whenever it is not on a terminal, with a "▶ ₿ANKON started" header; bounded (over 5 MB → newest 1 MB).
- **🔬 Single-connection test — 1 in · 1 out (₿TC.oracle, 2026-12-11).** Measures one inbound and one outbound
  connection on their own over a window (default 20 s): ▼/▲ bytes per second from Core's per-peer counters, ping /
  mean / minimum, the busiest message types, and the great-circle **bearing** (initial azimuth from true north) and
  **distance** (haversine, 6,371.0088 km sphere) from this node to the peer — mpmath at 40 digits, every figure at
  **18 dp ROUND_HALF_UP**. It picks a geolocatable clearnet peer when one exists (so it has a bearing), then the lowest
  ping. **Precision ≠ accuracy:** the arithmetic is exact; positions are GeoLite2 (radius shown, e.g. ±5 km here,
  ±10 km for the peer); Core's ping arrives as a float (~17 significant digits); Tor/I2P peers have no position, so no
  bearing. Check: London → Paris = 148.1156…° · 343.5565… km. First run: outbound 66.182.198.25 (Fort Worth) — bearing
  131.344032717918434440°, 2,400.988283402481456326 km; inbound a Tor peer (all inbound is Tor/I2P until the router
  forward). Results: dialog + ⧉ copy JSON + a `single-conn` row in `.history`. CLI: `python3 -m services.single_conn 20`.
