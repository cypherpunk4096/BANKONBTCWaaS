# ICE extensions — the template for every modular BANKON module

**One file, one job, Qt-free.** An extension is a single Python file in `bankon-qt/extensions/`.
The 🧊 ICE tab discovers it, renders it with one generic panel, runs it as a CLI, and the standalone
`~/ICE` tool can import the same file. Nothing in the Qt monolith changes when you add one.

```
bankon-qt/
  services/ice_ext.py          ← the contract + discovery + default CLI (read this first)
  extensions/_panel.py         ← ExtPanel: the ONE Qt renderer for every extension
  extensions/_template.py      ← copy me
  extensions/dns.py            ← example: dnsguard (resolvers, seed resolution)
  extensions/financialmind.py  ← example: integration with FinancialMind.rs (egress · THOT/IPFS · Anvil)
```

## The contract (`services/ice_ext.py`)

| name | required | what |
|---|---|---|
| `KEY` | ✓ | slug; `.history` kind becomes `ice-<KEY>` |
| `TITLE` | ✓ | one-line panel header |
| `probe() -> dict` | ✓ | facts only · unprivileged · bounded (< 2 s) · never raises · unknown = `None`, never a fabricated 0 |
| `render(state) -> str` | | one honest monospace line; `state["_fmt"]` carries the shell's `fmt_bytes/fmt_rate/fmt_secs/fmt_temp` so the line honours **Σ actual / Σ sci** |
| `level(state) -> "ok"\|"warn"\|"alert"\|"off"` | | the line's colour |
| `ACTIONS = [(label, fn, tooltip, needs_root)]` | | single tasks, one button each; `fn()` returns a status string; every click is `.history` evidence |
| `TOOLS = [...]` | | rows merged into the ICE tool shelf (same 7-tuple as `ice_tools.TOOLS`) |
| `EVERY` | | probe period (s) while the tab is visible; default 5 |
| `ORDER` | | panel order; default 100 |
| `DOC` | | where the operator reads more |
| `main(argv)` | | optional CLI; otherwise `ice_ext.cli` gives `--status` and `--do <action>` for free |

Rules of the house (docs/ICE.md §5): local-first, nothing leaves the host; mutations escalate with
`pkexec`; every action is evidence; honest unknowns; **ICE has precedence** — an extension reports,
starts, stops; it never fights the wall (pause yourself under AIRGAP / the hard gate like netkeep does).

## Make one

```bash
cp bankon-qt/extensions/_template.py bankon-qt/extensions/mything.py
$EDITOR bankon-qt/extensions/mything.py        # KEY · TITLE · probe · render · ACTIONS · TOOLS
python3 bankon-qt/extensions/mything.py --status   # works before any UI exists
python3 bankon-qt/extensions/mything.py --do "▶"   # run an action from the CLI
```
Restart the Qt console: the panel appears in the 🧊 ICE tab in `ORDER` position; its `TOOLS` rows
appear on the tool shelf; its evidence lands in `~/.bankon/.history` as `ice-mything`.

## Example 1 — dnsguard (`extensions/dns.py`)
Probe: the resolvers systemd-resolved (or resolv.conf) uses per link, whether a Core DNS seed
resolves, whether a **LAN** resolver sees every name the wallet host asks (warn), `onlynet=onion`
awareness (n/a). Actions: resolve the seed · flush caches. Tools: `dig +short <seed> @<gw>`, `resolvectl status`.

## Example 2 — FinancialMind integration (`extensions/financialmind.py`)
[FinancialMind.rs](https://github.com/codephreak/financialmind) is the intelligence layer: Tauri +
Rust backend, TypeScript UI, DeFiLlama/CoinGecko/CoinMarketCap feeds, 18-dp forecasting, THOT memory
on IPFS. From the wall's point of view it is **egress-heavy** and has three local surfaces. The
extension is ICE's honest view of it — not a driver:

- **probe**: installed (`FMIND_ROOT`, default `~/financialmind`) · version (README) · running
  (Vite UI `127.0.0.1:5174`, Tauri/Vite processes) · Anvil EVM `127.0.0.1:8545` (+ `eth_blockNumber`)
  · THOT/IPFS API `127.0.0.1:5001` (swarm peer count, recursive pin count via Kubo RPC) · whether the
  IPFS **swarm :4001 listens on all interfaces** (alert — an exposure the LAN forensics would also flag)
  · AIRGAP state (running while RF-dark = warn: its feeds are dark by design) · the external hosts it
  talks to.
- **actions**: ▶ start (`fmind.sh`) · ■ stop (before key operations) · 🌐 egress check (DNS-only
  resolution of each host, nothing fetched) · 🧠 THOT/IPFS id.
- **tools**: `ipfs swarm peers | wc -l` · `cast block-number --rpc-url 127.0.0.1:8545` ·
  `ss -tnp | grep tauri|vite`.
- **what it deliberately does not do**: call FinancialMind's Tauri commands (they are in-process
  `invoke` handlers, not a network API) or fetch prices itself. If FinancialMind later exports its
  18-dp BTC forecast as a file or local endpoint, the same extension reads it into `.pricehistory`
  with one more `probe` key — that is the whole change.

## Beyond ICE — the same shape for any module
`services/*.py` (Qt-free, one job, CLI) + a thin Qt frame (or `ExtPanel`) + a row in a data table
is how `ice_netkeep`, `ice_lan`, `ice_tools`, `price_service` and `geoip_service` are built. The
Console (`bankon-console/server.mjs`) follows the same rule per endpoint: one route, one truth,
cached-vs-live stated. New work starts from the template, not from the monolith.


### Shipped examples

- `extensions/reach.py` — inbound reachability (every path), consumer mode, Tor diagnostics, self-tests.
- `extensions/tunnel.py` — the reverse SSH tunnel as a service: unit state, prove from outside, restart, remove (`docs/reversetunnel.md`).
- `extensions/financialmind.py`, `extensions/dns.py` — integration and DNS guard examples.
