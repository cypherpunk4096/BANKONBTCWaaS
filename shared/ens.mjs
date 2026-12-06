// shared/ens.mjs — the EVM CONNECTOR for BANKON: bankon.eth and ENS, from plain JSON-RPC.
//
// One module, zero dependencies (its own Keccak-256, namehash, DNS-encoding, bech32/base58), used by
// the BTC WaaS (send to `name.eth`, the bankon.eth identity) and the BANKON.ETH twin — never by the
// launcher or the console. It never signs, never holds a key: ENS is PUBLIC data read with eth_call.
//
// Aligned with agenticplace/marketspace (the EVM prototype): every read goes through the ENS
// **Universal Resolver** proxy 0xeEeEEEeE14D718C2B47D9923Deab1335E144EeEe — the same address on
// Ethereum mainnet and Sepolia — so ENSv1 names (bankon.eth today), ENSv2 names (the Sepolia copy of
// bankon.eth with agenticplace.bankon.eth · agent8004.bankon.eth · inft.bankon.eth) and wildcard
// names all resolve the same way. Mainnet is the default network; Sepolia is offered because the
// prototype's names live there. Off-chain (CCIP-Read) names are reported as such, never faked.
//
//   import { resolve, reverse, profile, identity, isEnsName } from '../shared/ens.mjs';
//   await resolve('bankon.eth')                  → { name, network, resolver, eth, btc:{address,scriptPubKey}, texts, source }
//   await resolve('inft.bankon.eth', 'sepolia')
//   await reverse('0x…')                         → { address, name, verified }   (forward-checked)
//   await profile('agent-8004.agenticplace.eth', 'sepolia')   → ENSIP-5 + ENSIP-26 records (marketspace's shape)
//   await identity()                             → resolve(BANKON_ENS_NAME || 'bankon.eth')
//
// RPC per network: ENS_RPC_URL / ENS_RPC_URL_SEPOLIA ('off' disables); else the local ETH_RPC_URL when
// its chainId matches; else the documented public endpoints. Every answer carries its `source`.
import { createHash } from 'node:crypto';

export const UNIVERSAL_RESOLVER = '0xeEeEEEeE14D718C2B47D9923Deab1335E144EeEe';
export const NETWORKS = {
  mainnet: { chainId: '0x1', rpc: 'https://ethereum-rpc.publicnode.com', env: 'ENS_RPC_URL' },
  sepolia: { chainId: '0xaa36a7', rpc: 'https://ethereum-sepolia-rpc.publicnode.com', env: 'ENS_RPC_URL_SEPOLIA' },
};
export const BANKON_ENS_NAME = process.env.BANKON_ENS_NAME || 'bankon.eth';
export const COIN = { btc: 0, eth: 60 };                       // SLIP-44 coin types (ENSIP-9)
export const PROFILE_KEYS = ['alias', 'description', 'avatar', 'url', 'agent-context',
                             'agent-endpoint[web]', 'agent-endpoint[mcp]', 'agent-endpoint[a2a]'];   // marketspace's profile
export const TEXT_KEYS = ['url', 'description', 'avatar', 'email', 'com.github', 'com.twitter', 'org.telegram',
                          'com.bankon.waas', 'com.bankon.console', 'com.bankon.onion', 'com.bankon.i2p'];

// ── Keccak-256 (Keccak-f[1600], Ethereum's pre-standard padding) ─────────────────────────────────
const RC = [0x1n, 0x8082n, 0x800000000000808an, 0x8000000080008000n, 0x808bn, 0x80000001n, 0x8000000080008081n,
            0x8000000000008009n, 0x8an, 0x88n, 0x80008009n, 0x8000000an, 0x8000808bn, 0x800000000000008bn,
            0x8000000000008089n, 0x8000000000008003n, 0x8000000000008002n, 0x8000000000000080n, 0x800an,
            0x800000008000000an, 0x8000000080008081n, 0x8000000000008080n, 0x80000001n, 0x8000000080008008n];
const ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]];
const M64 = (1n << 64n) - 1n;
const rotl = (v, n) => n === 0 ? v : ((v << BigInt(n)) | (v >> BigInt(64 - n))) & M64;
function keccakF(A) {
  for (let r = 0; r < 24; r++) {
    const C = [0, 1, 2, 3, 4].map(x => A[x] ^ A[x + 5] ^ A[x + 10] ^ A[x + 15] ^ A[x + 20]);
    const D = [0, 1, 2, 3, 4].map(x => C[(x + 4) % 5] ^ rotl(C[(x + 1) % 5], 1));
    for (let i = 0; i < 25; i++) A[i] ^= D[i % 5];
    const B = new Array(25);
    for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) B[y + 5 * ((2 * x + 3 * y) % 5)] = rotl(A[x + 5 * y], ROT[x][y]);
    for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) A[x + 5 * y] = B[x + 5 * y] ^ ((~B[(x + 1) % 5 + 5 * y] & M64) & B[(x + 2) % 5 + 5 * y]);
    A[0] ^= RC[r];
  }
}
export function keccak256(bytes) {
  bytes = typeof bytes === 'string' ? new TextEncoder().encode(bytes) : bytes;
  const rate = 136, A = new Array(25).fill(0n);
  const padded = new Uint8Array(Math.ceil((bytes.length + 1) / rate) * rate); padded.set(bytes);
  padded[bytes.length] ^= 0x01; padded[padded.length - 1] ^= 0x80;
  for (let off = 0; off < padded.length; off += rate) {
    for (let i = 0; i < rate / 8; i++) { let lane = 0n; for (let b = 7; b >= 0; b--) lane = (lane << 8n) | BigInt(padded[off + i * 8 + b]); A[i] ^= lane; }
    keccakF(A);
  }
  const out = new Uint8Array(32);
  for (let i = 0; i < 4; i++) { let lane = A[i]; for (let b = 0; b < 8; b++) { out[i * 8 + b] = Number(lane & 0xffn); lane >>= 8n; } }
  return out;
}
const hex = b => '0x' + Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
const unhex = h => Uint8Array.from((h.startsWith('0x') ? h.slice(2) : h).match(/.{2}/g) || [], x => parseInt(x, 16));
const cat = (...arrs) => { const n = arrs.reduce((a, b) => a + b.length, 0), o = new Uint8Array(n); let p = 0; for (const a of arrs) { o.set(a, p); p += a.length; } return o; };
const selector = sig => hex(keccak256(sig)).slice(0, 10);     // computed, never typed by hand

// ── names: EIP-137 namehash, DNS encoding (what the Universal Resolver takes) ─────────────────────
export const normalize = name => String(name || '').trim().toLowerCase().replace(/\.$/, '');
export function namehash(name) {
  let node = new Uint8Array(32);
  for (const label of normalize(name).split('.').filter(Boolean).reverse()) node = keccak256(cat(node, keccak256(label)));
  return hex(node);
}
export function dnsEncode(name) {
  const parts = normalize(name).split('.').filter(Boolean);
  const out = [];
  for (const p of parts) { const b = new TextEncoder().encode(p); if (b.length > 63) throw new Error('label too long'); out.push(b.length, ...b); }
  out.push(0); return Uint8Array.from(out);
}

// ── Bitcoin address encoders: ENSIP-9 stores BTC as a scriptPubKey ────────────────────────────────
const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
function base58check(payload) {
  const sha2 = b => new Uint8Array(createHash('sha256').update(b).digest());
  const data = cat(payload, sha2(sha2(payload)).slice(0, 4));
  let n = 0n; for (const b of data) n = n * 256n + BigInt(b);
  let s = ''; while (n > 0n) { s = B58[Number(n % 58n)] + s; n /= 58n; }
  for (const b of data) { if (b !== 0) break; s = '1' + s; }
  return s;
}
const BECH = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l';
function bech32Polymod(values) {
  const G = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]; let chk = 1;
  for (const v of values) { const top = chk >>> 25; chk = ((chk & 0x1ffffff) << 5) ^ v; for (let i = 0; i < 5; i++) if ((top >>> i) & 1) chk ^= G[i]; }
  return chk >>> 0;
}
function bech32Encode(hrp, data, m) {                       // m = 1 (bech32) · 0x2bc830a3 (bech32m)
  const hrpx = [...hrp].map(c => c.charCodeAt(0) >> 5).concat([0], [...hrp].map(c => c.charCodeAt(0) & 31));
  const pm = bech32Polymod(hrpx.concat(data, [0, 0, 0, 0, 0, 0])) ^ m;
  const chk = [0, 1, 2, 3, 4, 5].map(i => (pm >>> (5 * (5 - i))) & 31);
  return hrp + '1' + data.concat(chk).map(d => BECH[d]).join('');
}
function toWords(bytes) {
  const out = []; let acc = 0, bits = 0;
  for (const b of bytes) { acc = (acc << 8) | b; bits += 8; while (bits >= 5) { bits -= 5; out.push((acc >>> bits) & 31); } }
  if (bits > 0) out.push((acc << (5 - bits)) & 31);
  return out;
}
export function scriptPubKeyToAddress(spk, hrp = 'bc') {
  const b = typeof spk === 'string' ? unhex(spk) : spk;
  if (b.length === 25 && b[0] === 0x76 && b[1] === 0xa9 && b[2] === 0x14 && b[23] === 0x88 && b[24] === 0xac) return base58check(cat(Uint8Array.of(0x00), b.slice(3, 23)));
  if (b.length === 23 && b[0] === 0xa9 && b[1] === 0x14 && b[22] === 0x87) return base58check(cat(Uint8Array.of(0x05), b.slice(2, 22)));
  if (b.length >= 4 && (b[0] === 0x00 || (b[0] >= 0x51 && b[0] <= 0x60)) && b[1] === b.length - 2) {
    const ver = b[0] === 0x00 ? 0 : b[0] - 0x50;
    return bech32Encode(hrp, [ver].concat(toWords(b.slice(2))), ver === 0 ? 1 : 0x2bc830a3);
  }
  return null;
}

// ── JSON-RPC: which Ethereum answers, per network ─────────────────────────────────────────────────
const _rpc = {};
async function call(url, method, params, timeout = 15000) {
  const res = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }), signal: AbortSignal.timeout(timeout) });
  const j = await res.json();
  if (j.error) { const e = new Error(`${method}: ${j.error.message}`); e.data = j.error.data; throw e; }
  return j.result;
}
export function network(raw) {
  const n = String(raw || 'mainnet').toLowerCase();
  if (['mainnet', 'ethereum', '1', '0x1'].includes(n)) return 'mainnet';
  if (['sepolia', '11155111', '0xaa36a7'].includes(n)) return 'sepolia';
  throw new Error(`ENS names are resolved on mainnet or sepolia, not ${raw}`);
}
export async function endpoint(net = 'mainnet') {
  net = network(net);
  if (_rpc[net]) return _rpc[net];
  const cfg = NETWORKS[net], forced = process.env[cfg.env];
  if (forced === 'off' || process.env.ENS_RPC_URL === 'off') throw new Error('ENS disabled (ENS_RPC_URL=off)');
  if (forced) return (_rpc[net] = { url: forced.replace(/\/$/, ''), source: cfg.env });
  const local = (process.env.ETH_RPC_URL || 'http://127.0.0.1:8545').replace(/\/$/, '');
  try { if (await call(local, 'eth_chainId', [], 2500) === cfg.chainId) return (_rpc[net] = { url: local, source: `local ${net} node` }); } catch {}
  return (_rpc[net] = { url: cfg.rpc, source: `public ${net} RPC (${cfg.rpc}) — set ${cfg.env} to choose your own, or =off` });
}

// ── the Universal Resolver: resolve(bytes name, bytes data) → (bytes result, address resolver) ──
const SEL = { resolve: selector('resolve(bytes,bytes)'), reverse: selector('reverse(bytes,uint256)'),
              addr: selector('addr(bytes32)'), addrCoin: selector('addr(bytes32,uint256)'),
              text: selector('text(bytes32,string)'), contenthash: selector('contenthash(bytes32)') };
const word = h => (h.startsWith('0x') ? h.slice(2) : h).padStart(64, '0');
const bytesArg = b => word(b.length.toString(16)) + hex(b).slice(2).padEnd(Math.ceil(b.length / 32) * 64, '0');
const strArg = s => bytesArg(new TextEncoder().encode(s));
const decAddress = w => (!w || /^0*$/.test(w)) ? null : '0x' + w.slice(-40);
function decDyn(r, off = 0) {                                  // ABI dynamic bytes at `off` → hex (no 0x) or null
  const h = r.startsWith('0x') ? r.slice(2) : r;
  const len = parseInt(h.slice(off, off + 64), 16) * 2;
  return len ? h.slice(off + 64, off + 64 + len) : null;
}
const decInner = r => r ? decDyn(r, parseInt(r.slice(0, 64), 16) * 2) : null;   // resolver's own (bytes)/(string) return: offset, then length
const isOffchain = e => /OffchainLookup|0x556f1830/i.test(String(e?.message || '') + String(e?.data || ''));

async function urResolve(name, data, net) {
  const { url } = await endpoint(net);
  const dns = dnsEncode(name);                                 // head: two offsets · name (len + padded) · data
  const calldata = SEL.resolve + word('40') + word((0x60 + Math.ceil(dns.length / 32) * 32).toString(16)) + bytesArg(dns) + bytesArg(unhex(data));
  const r = await call(url, 'eth_call', [{ to: UNIVERSAL_RESOLVER, data: calldata }, 'latest']);
  const h = r.slice(2);
  const resOff = parseInt(h.slice(0, 64), 16) * 2;
  return { result: decDyn(h, resOff), resolver: decAddress(h.slice(64, 128)) };
}
const CACHE = new Map(); const TTL = 10 * 60 * 1000;
const cached = async (k, fn) => { const c = CACHE.get(k); if (c && Date.now() - c.t < TTL) return c.v; const v = await fn(); CACHE.set(k, { t: Date.now(), v }); return v; };

/** Forward-resolve: ETH address, BTC address (ENSIP-9 coin type 0), text records, contenthash. */
export async function resolve(name, net = 'mainnet', { texts = TEXT_KEYS, coinTypes = [COIN.btc] } = {}) {
  name = normalize(name); net = network(net);
  if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(name)) throw new Error(`not an ENS name: ${name}`);
  return cached(`r:${net}:${name}:${texts.join()}:${coinTypes.join()}`, async () => {
    const node = namehash(name), { source } = await endpoint(net);
    const out = { name, network: net, node, resolver: null, eth: null, btc: null, coins: {}, texts: {}, contenthash: null, source, offchain: false };
    const one = async (data) => { try { return await urResolve(name, data, net); } catch (e) { if (isOffchain(e)) out.offchain = true; else out.rpcError = out.rpcError || String(e.message).slice(0, 160); return null; } };
    const a = await one(SEL.addr + word(node));
    if (a) { out.resolver = a.resolver; out.eth = a.result ? decAddress(a.result) : null; }
    for (const ct of coinTypes) {
      const c = await one(SEL.addrCoin + word(node) + word(ct.toString(16)));
      const spk = c?.result ? decInner(c.result) : null;
      if (spk) { out.coins[ct] = '0x' + spk; if (ct === COIN.btc) out.btc = { scriptPubKey: '0x' + spk, address: scriptPubKeyToAddress(spk) }; }
    }
    for (const k of texts) {
      const t = await one(SEL.text + word(node) + word('40') + strArg(k));
      const v = t?.result ? decInner(t.result) : null;
      if (v) out.texts[k] = new TextDecoder().decode(unhex(v));
    }
    const ch = await one(SEL.contenthash + word(node)); const chv = ch?.result ? decInner(ch.result) : null;
    if (chv) out.contenthash = '0x' + chv;
    if (!out.resolver && !out.eth) out.error = out.offchain ? 'off-chain name (CCIP-Read) — this connector reads on-chain records only' : 'no resolver or no records for this name';
    return out;
  });
}

/** What a name says about itself — marketspace's profile shape (ENSIP-5 + ENSIP-26). */
export async function profile(name, net = 'mainnet') {
  const r = await resolve(name, net, { texts: PROFILE_KEYS, coinTypes: [] });
  const t = r.texts;
  return { name: r.name, network: r.network, address: r.eth, alias: t['alias'] || null, description: t['description'] || null,
           avatar: /^https:\/\//.test(t['avatar'] || '') ? t['avatar'] : null, url: t['url'] || null, context: t['agent-context'] || null,
           endpoints: { web: t['agent-endpoint[web]'] || null, mcp: t['agent-endpoint[mcp]'] || null, a2a: t['agent-endpoint[a2a]'] || null },
           resolver: r.resolver, source: r.source, error: r.error };
}

/** Reverse-resolve an address → its primary name, forward-checked (a reverse record alone proves nothing). */
export async function reverse(address, net = 'mainnet') {
  address = String(address || '').trim(); net = network(net);
  if (!/^0x[0-9a-fA-F]{40}$/.test(address)) throw new Error('not an EVM address');
  return cached(`v:${net}:${address.toLowerCase()}`, async () => {
    const { url } = await endpoint(net);
    const data = SEL.reverse + word('40') + word('3c') + bytesArg(unhex(address));   // reverse(bytes addr, uint256 coinType=60)
    let name = null;
    try {
      const r = await call(url, 'eth_call', [{ to: UNIVERSAL_RESOLVER, data }, 'latest']);
      const h = r.slice(2); const off = parseInt(h.slice(0, 64), 16) * 2; const s = decDyn(h, off);
      name = s ? new TextDecoder().decode(unhex(s)) : null;
    } catch (e) { if (!/revert|execution/i.test(e.message)) throw e; }
    if (!name) return { address, network: net, name: null, verified: false };
    let fwd = null; try { fwd = (await resolve(name, net, { texts: [], coinTypes: [] })).eth; } catch {}
    return { address, network: net, name, verified: !!fwd && fwd.toLowerCase() === address.toLowerCase() };
  });
}

/** BANKON's own identity: bankon.eth (BANKON_ENS_NAME) — BTC + ETH addresses and records. */
export const identity = (net = 'mainnet') => resolve(BANKON_ENS_NAME, net);
export const isEnsName = s => /^[a-z0-9-]+(\.[a-z0-9-]+)*\.eth$/i.test(String(s || '').trim());

// ── self-test + CLI: node shared/ens.mjs [selftest | resolve <name> [net] | reverse <addr> [net] | profile <name> [net] | identity]
if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const [cmd, arg, net] = process.argv.slice(2);
  const toHex = b => hex(b).slice(2);
  if (!cmd || cmd === 'selftest') {
    const ok = (c, m) => { if (!c) { console.error('FAIL', m); process.exit(1); } };
    ok(toHex(keccak256('')) === 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470', 'keccak empty');
    ok(toHex(keccak256('abc')) === '4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45', 'keccak abc');
    ok(namehash('') === '0x' + '0'.repeat(64), 'namehash root');
    ok(namehash('eth') === '0x93cdeb708b7545dc668eb9280176169d1c33cfd8ed6f04690a0bcc88a93fc4ae', 'namehash eth');
    ok(namehash('foo.eth') === '0xde9b09fd7c5f901e23a3f19fecc54828e9c848539801e86591bd9801b019f84f', 'namehash foo.eth');
    ok(hex(dnsEncode('bankon.eth')) === '0x0662616e6b6f6e0365746800', 'dns encode');
    ok(SEL.resolve === '0x9061b923' && SEL.addr === '0x3b3b57de' && SEL.addrCoin === '0xf1cb7e06' && SEL.text === '0x59d1d43c', 'selectors');
    ok(scriptPubKeyToAddress('0014751e76e8199196d454941c45d1b3a323f1433bd6') === 'bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4', 'bech32 v0');
    ok(scriptPubKeyToAddress('76a914' + '00'.repeat(20) + '88ac') === '1111111111111111111114oLvT2', 'base58 p2pkh');
    ok(scriptPubKeyToAddress('5120' + 'ab'.repeat(32)).startsWith('bc1p'), 'bech32m v1');
    console.log('ens selftest ok'); process.exit(0);
  }
  const run = cmd === 'resolve' ? resolve(arg, net) : cmd === 'reverse' ? reverse(arg, net) : cmd === 'profile' ? profile(arg, net) : identity(net);
  run.then(r => console.log(JSON.stringify(r, null, 2))).catch(e => { console.error('✗', e.message); process.exit(1); });
}
