# Bitcoin Core v31.0 — node activity signals, isolated for display

What the pinned Core ([cypherpunk4096/bitcoin @ v31.0](https://github.com/cypherpunk4096/bitcoin/releases/tag/v31.0))
actually emits about its own network activity, read from `src/net.cpp`, `src/net_processing.cpp`,
`src/netbase.cpp`, `src/node/connection_types.cpp` and `src/rpc/net.cpp`. This is the contract the
Console's `/api/netactivity` parser and the Qt **📡 Net Log** / **Net Map** / **Network** surfaces
display against. Two truths, as always: the **log** is events over time (needs `-debug=net`; BANKON
enables the `net` category at runtime), the **RPC** is the live set now.

## 1 · Vocabulary (connection_types.cpp)

| `connection_type` | meaning |
|---|---|
| `inbound` | they dialed us (needs a reachable :8333 — router forward + ufw allow) |
| `outbound-full-relay` | automatic, relays blocks + txs + addrs (8 slots) |
| `block-relay-only` | automatic, blocks only, no tx/addr relay (2 slots; eclipse resistance) |
| `manual` | `addnode` / `-connect` |
| `feeler` | short-lived probe of an addrman entry (disconnects after the handshake) |
| `addr-fetch` | one-shot address fetch (seednode / `-addrfetch`), disconnects after `addr` |
| `private-broadcast` | **new in v31** — Tor/I2P-only connections used to broadcast our own tx privately |

`transport_protocol_type`: `detecting` (handshake not finished) · `v1` (legacy) · `v2` (BIP324 encrypted).

## 2 · Log lines (exact `strprintf` formats)

| event | format (v31) | source |
|---|---|---|
| **connected** | `New %s peer connected: transport: %s, version: %d, blocks=%d peer=%d[ peeraddr=%s][ mapped_as=%d]` | net_processing.cpp:3829 |
| **inbound accepted** | `connection from %s accepted` | net.cpp:1859 |
| inbound refused | `connection from %s dropped: not accepting new connections` · `dropped (banned)` · `dropped (discouraged)` · `failed to find an eviction candidate - connection dropped (full)` | net.cpp:1782–1819 |
| **disconnect** | `<reason>, disconnecting peer=%d[ peeraddr=%s]` — `CNode::DisconnectMsg` | net.cpp:709 |
| disconnect reasons seen | `socket closed` · `socket recv error` · `socket send error` · `version handshake timeout` · `V2 handshake timeout` · `Network not active` · `feeler connection completed` · `addrfetch connection completed` · `selected <type> connection for eviction` · `Outbound peer has old chain, best known block = <hash>` · `peer using obsolete version` · `outbound peer headers chain has insufficient work` · `historical block serving limit reached` · `ping timeout` · `connected to self` | net.cpp / net_processing.cpp |
| **failed dial** | `connect() to %s failed: %s` · `connect() to %s failed after wait: %s` · **`connection attempt to %s timed out`** | netbase.cpp:609–638 |
| dial attempt | `trying %s connection (%s) to %s, lastseen=%.1fhrs` | net.cpp:393 |
| feeler / anchor | `Making feeler connection to %s` · `Trying to make an anchor connection to %s` | net.cpp:2879 / 2782 |
| version received | `receive version message: %s: version %d, blocks=%d, us=%s, txrelay=%d, peer=%d` | net_processing.cpp:3699 |
| local address | `AddLocal(%s,%i)` · `Advertising address %s to peer=%d` | net.cpp:290 / 263 |
| v2 transport | `start sending v2 handshake to peer=%d` · `retrying with v1 transport protocol for peer=%d` · `V2 transport error: …` | net.cpp |
| port mapping | `pcp: Retrying (n)` · `pcp: Timeout` · `pcp: Giving up after 3 tries` | pcp.cpp |
| misbehaviour | `Misbehaving: peer=%d <reason>` | net_processing.cpp:1901 |

Observed on this node over 48 h (shapes, counts): `New outbound-full-relay peer connected … v2` ×590,
`… v1` ×376, `New block-relay-only …` ×508, `New manual …` ×463, `Outbound peer has old chain …
disconnecting` ×55, `connect() to … failed after wait: No route to host (113)` ×51, `connect() to …
failed: Network is unreachable (101)` ×27 (IPv6 dials with no route). **Zero** `connection from …
accepted` — consistent with `connections_in = 0`.

## 3 · Live RPC (`getpeerinfo`, rpc/net.cpp) — per peer

`id addr addrbind addrlocal network mapped_as services servicesnames relaytxes last_inv_sequence
inv_to_send lastsend lastrecv last_transaction last_block bytessent bytesrecv conntime timeoffset
pingtime minping pingwait version subver inbound bip152_hb_to bip152_hb_from startingheight
presynced_headers synced_headers synced_blocks inflight[] addr_relay_enabled addr_processed
addr_rate_limited permissions[] minfeefilter bytessent_per_msg{} bytesrecv_per_msg{}
connection_type transport_protocol_type session_id`

The per-message byte maps (`bytesrecv_per_msg.block / headers / tx / cmpctblock / inv / addrv2 …`)
are the most direct **activity** signal Core offers: they say *what* each peer gave us, not just how much.
`getnettotals` gives the aggregate (`totalbytesrecv/sent`, `timemillis`, `uploadtarget`); `getnetworkinfo`
gives `connections / connections_in / connections_out`, `networkactive`, `networks[].reachable`,
`localaddresses[]`.

## 4 · Parser conformance (Console `/api/netactivity`) — corrected 2026-10-26

| signal | before | now |
|---|---|---|
| inbound accepted | regex `accepted connection` — **never matched** v31's `connection from … accepted` | `connection from .* accepted` |
| inbound refused | not classified | `inbound-dropped` (banned / discouraged / full / not accepting) |
| timed-out dial | `connection attempt to … timed out` not matched | classified `failed`, reason `timed out` |
| connection types | `outbound-full-relay|block-relay-only|manual|inbound|feeler` | + `addr-fetch` · `private-broadcast` |
| transport | `v1|v2` | + `detecting` |
| mapped_as | ignored | captured when `-asmap` is on |

## 5 · Display mapping

- **📡 Net Log** — one row per log event (`connected · inbound · disconnect · failed · feeler · local`
  + ICE `link` events), with role, transport, client (`subver`), peer height, network class, reason.
- **Net Map** — the live set (`getpeerinfo`): ring position by traffic, orange ring = inbound,
  v2 = encrypted marker; activity feed from the same events (`accepted` = blue).
- **Network tab** — the per-peer table (direction, conn type, transport, services, heights, in-flight,
  ping now/min, bytes, rates, `addnode` manual flag).
- **Overview / banner** — `connections` split `out · in` from `getnetworkinfo`.
