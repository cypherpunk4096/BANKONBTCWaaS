// server.mjs — BANKON Wallet-as-a-Service API (non-custodial).
//
// Hard rule enforced below: the API REFUSES any request that carries private
// material. The node imports descriptors WATCH-ONLY (disable_private_keys), so
// it is structurally incapable of spending. Signing happens on the client.
//
import express from 'express';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { rpc } from './rpc.mjs';
import { anchorHash, verifyAnchor } from './anchor.mjs';
import { collectOnce, stats, DATABASE_URL } from './node-collector.mjs';
import { addWallet, listWallets, getWallet } from './registry.mjs';
import { apiAuth, rateLimit } from '../shared/security.mjs';
import { swapRouter } from './swap.mjs';
import * as ens from '../shared/ens.mjs';     // the EVM connector: bankon.eth + ENS (public data, never a key)
import { execFile as _execFile } from 'node:child_process';

const __dir = dirname(fileURLToPath(import.meta.url));
const app = express();
app.set('trust proxy', true);
app.use(express.json({ limit: '64kb' }));
app.get('/shared/navmenu.js', (req, res) => res.sendFile(join(__dir, '..', 'shared', 'navmenu.js')));   // the single-point menu, one file only
app.use(express.static(join(__dir, 'public')));
// Serve the repo docs (read-only) so the in-UI FAQ can link to the detailed guides.
app.use('/docs', express.static(join(__dir, '..', 'docs'), { extensions: ['md'] }));
app.use(rateLimit());                 // generous; backstops abuse
app.use('/api', apiAuth());           // off unless BANKON_API_TOKEN is set

const PORT = process.env.BANKON_PORT || 8088;
const PRIVATE_FIELDS = ['mnemonic', 'xprv', 'seed', 'privkey', 'wif', 'passphrase'];

// Defensive non-custodial guard: reject anything that looks like a secret.
function rejectPrivate(req, res, next) {
  const flat = JSON.stringify(req.body || {}).toLowerCase();
  for (const f of PRIVATE_FIELDS) {
    if (flat.includes(`"${f}"`)) {
      return res.status(400).json({ error: `BANKON is non-custodial: never send "${f}". Keep it on your device.` });
    }
  }
  next();
}
app.use(rejectPrivate);

const ok = (res, data) => res.json({ ok: true, ...data });
const fail = (res, e) => res.status(502).json({ ok: false, error: String(e.message || e) });

// Register a wallet from its PUBLIC descriptor bundle (watch-only import).
app.post('/api/wallet', async (req, res) => {
  try {
    const { type, fingerprint, xpub, external, internal, label, owner } = req.body;
    if (!external || !internal) return res.status(400).json({ error: 'missing descriptor (external/internal)' });
    const name = label || `bankon_${fingerprint}_${type}`;

    // Watch-only descriptor wallet: disable_private_keys=true, blank=true, descriptors=true.
    await rpc('createwallet', [name, true, true, '', false, true, true]).catch(e => {
      if (!/already exists/i.test(e.message)) throw e;
    });

    // Ask Core to canonicalise + checksum each descriptor (public operation).
    const withChecksum = async d => (await rpc('getdescriptorinfo', [d])).descriptor;
    const ext = await withChecksum(external);
    const int = await withChecksum(internal);

    await rpc('importdescriptors', [[
      { desc: ext, timestamp: 'now', active: true, internal: false, range: [0, 100] },
      { desc: int, timestamp: 'now', active: true, internal: true,  range: [0, 100] },
    ]], name);

    const address = await rpc('getnewaddress', ['', type === 'taproot' ? 'bech32m' : type === 'legacy' ? 'legacy' : 'bech32'], name);

    // Record public metadata in the registry (multi-user via optional owner).
    const record = addWallet({
      id: name, type, fingerprint, xpub, external, internal,
      owner: owner || null, label: label || null,
      firstAddress: address, createdAt: new Date().toISOString(),
    });
    ok(res, { wallet: name, walletId: name, watchOnly: true, firstAddress: address, record });
  } catch (e) { fail(res, e); }
});

// Register an N-of-M multisig watch-only wallet from cosigner PUBLIC keys.
// keys: [{ xpub, fingerprint, path }]  (path e.g. "48'/0'/0'/2'"). Each cosigner
// signs the PSBT with the offline client; combine the partials via combinepsbt.
app.post('/api/wallet/multisig', async (req, res) => {
  try {
    const { threshold, keys, label, owner } = req.body;
    if (!Array.isArray(keys) || keys.length < 2) return res.status(400).json({ error: 'need >= 2 cosigner keys' });
    if (!threshold || threshold < 1 || threshold > keys.length) return res.status(400).json({ error: 'invalid threshold' });
    for (const k of keys) if (!k.xpub || !k.fingerprint || !k.path) return res.status(400).json({ error: 'each key needs {xpub, fingerprint, path}' });

    const branch = b => keys.map(k => `[${k.fingerprint}/${k.path}]${k.xpub}/${b}/*`).join(',');
    const external = `wsh(sortedmulti(${threshold},${branch(0)}))`;
    const internal = `wsh(sortedmulti(${threshold},${branch(1)}))`;
    const name = label || `bankon_ms_${threshold}of${keys.length}_${keys[0].fingerprint}`;

    await rpc('createwallet', [name, true, true, '', false, true, true]).catch(e => { if (!/already exists/i.test(e.message)) throw e; });
    const wc = async d => (await rpc('getdescriptorinfo', [d])).descriptor;
    const ext = await wc(external), int = await wc(internal);
    await rpc('importdescriptors', [[
      { desc: ext, timestamp: 'now', active: true, internal: false, range: [0, 100] },
      { desc: int, timestamp: 'now', active: true, internal: true,  range: [0, 100] },
    ]], name);
    const address = await rpc('getnewaddress', ['', 'bech32'], name);

    const record = addWallet({
      id: name, type: 'multisig', threshold, cosigners: keys.length,
      external, internal, owner: owner || null, label: label || null,
      firstAddress: address, createdAt: new Date().toISOString(),
    });
    ok(res, { wallet: name, walletId: name, watchOnly: true, threshold, cosigners: keys.length, firstAddress: address, record });
  } catch (e) { fail(res, e); }
});

// Registry: list wallets (optionally by owner) and fetch one. Public metadata only.
app.get('/api/wallets', (req, res) => ok(res, { wallets: listWallets(req.query.owner) }));
app.get('/api/wallets/:id', (req, res) => {
  const w = getWallet(req.params.id);
  return w ? ok(res, { wallet: w }) : res.status(404).json({ ok: false, error: 'not found' });
});

// Fee estimation → sat/vB tiers (fast/medium/slow) + mempool floor.
app.get('/api/fees', async (req, res) => {
  const toSatVb = btcPerKvb => (btcPerKvb ? Math.max(1, Math.round(btcPerKvb * 1e5)) : null);
  const targets = { fast: 1, medium: 3, slow: 6 };
  // Parallel so the endpoint returns within one timeout window even mid-IBD.
  const entries = await Promise.all(Object.entries(targets).map(async ([tier, blocks]) => {
    try { return [tier, toSatVb((await rpc('estimatesmartfee', [blocks]))?.feerate)]; }
    catch { return [tier, null]; }
  }));
  const fees = Object.fromEntries(entries);
  try { fees.minRelay = toSatVb((await rpc('getmempoolinfo'))?.mempoolminfee); } catch {}
  const haveData = ['fast', 'medium', 'slow'].some(k => fees[k]);
  ok(res, { fees, unit: 'sat/vB', note: haveData ? null : 'no estimate yet (node still syncing) — defaults applied client-side' });
});

app.get('/api/wallet/:name/balance', async (req, res) => {
  try { ok(res, { balances: await rpc('getbalances', [], req.params.name) }); }
  catch (e) { fail(res, e); }
});

app.get('/api/wallet/:name/receive', async (req, res) => {
  try { ok(res, { address: await rpc('getnewaddress', [''], req.params.name) }); }
  catch (e) { fail(res, e); }
});

// BIP21 payment request — a shareable "bitcoin:" URI carrying amount / label / message. Bitcoin
// Core does NOT produce this (it only hands you a bare address); formatting a payment request is a
// wallet-layer job. A fresh receive address is used unless ?address= is supplied — and with an
// explicit address this needs no node, so it works standalone / air-gapped.
function bip21(address, { amount, label, message } = {}) {
  if (!address || typeof address !== 'string') throw new Error('address required');
  const p = new URLSearchParams();
  if (amount != null && amount !== '') {
    const a = Number(amount);
    if (!Number.isFinite(a) || a < 0) throw new Error('amount must be a non-negative number of BTC');
    p.set('amount', a.toFixed(8).replace(/\.?0+$/, ''));   // BTC, trailing zeros trimmed
  }
  if (label) p.set('label', String(label).slice(0, 200));
  if (message) p.set('message', String(message).slice(0, 500));
  const qs = p.toString().replace(/\+/g, '%20');           // BIP21 prefers %20 over +
  return `bitcoin:${address}${qs ? '?' + qs : ''}`;
}
app.get('/api/wallet/:name/payment-request', async (req, res) => {
  try {
    const { amount, label, message } = req.query;
    let address = req.query.address;
    if (!address) address = await rpc('getnewaddress', [label ? String(label) : ''], req.params.name);
    const uri = bip21(address, { amount, label, message });
    ok(res, { address, uri, bip21: uri,
      request: { amount: amount ?? null, label: label ?? null, message: message ?? null } });
  } catch (e) { fail(res, e); }
});

// RECEIVE FROM QR — render the BIP21 payment request as a scannable QR (SVG, self-contained).
// Uses the system `qrencode` (libqrencode). ?format=svg (default) | txt (ASCII) | uri (just the string).
function qrSvg(text) {
  return new Promise((resolve, reject) => {
    _execFile('qrencode', ['-o', '-', '-t', 'SVG', '-m', '2', '-l', 'M', text],
      { maxBuffer: 1 << 20 }, (err, stdout) => err ? reject(err) : resolve(stdout));
  });
}
function qrAscii(text) {
  return new Promise((resolve, reject) => {
    _execFile('qrencode', ['-o', '-', '-t', 'ANSIUTF8', '-m', '1', '-l', 'M', text],
      { maxBuffer: 1 << 20 }, (err, stdout) => err ? reject(err) : resolve(stdout));
  });
}
app.get('/api/wallet/:name/qr', async (req, res) => {
  try {
    const { amount, label, message, format } = req.query;
    let address = req.query.address;
    if (!address) address = await rpc('getnewaddress', [label ? String(label) : ''], req.params.name);
    const uri = bip21(address, { amount, label, message });
    const fmt = String(format || 'svg').toLowerCase();
    if (fmt === 'uri') return ok(res, { address, uri });
    if (fmt === 'txt') { try { return ok(res, { address, uri, ascii: await qrAscii(uri) }); }
      catch { return fail(res, new Error('qrencode not installed (apt install qrencode)')); } }
    try {
      const svg = await qrSvg(uri);
      res.type('image/svg+xml').set('Cache-Control', 'no-store').send(svg);
    } catch { fail(res, new Error('qrencode not installed (apt install qrencode)')); }
  } catch (e) { fail(res, e); }
});

app.get('/api/wallet/:name/history', async (req, res) => {
  const n = Math.min(Number(req.query.n) || 20, 100);
  try { ok(res, { txs: await rpc('listtransactions', ['*', n, 0], req.params.name) }); }
  catch (e) { fail(res, e); }
});

// VERIFIED — verify a RECEIVED Bitcoin payment against the local node and return a proof-grade
// record. Cleanly separates two things the user asked to keep distinct:
//   • node validation  — is the node itself trustworthy? (pruned or archival, both fully validate;
//                         `chainAccuracyPct` = verificationprogress = how much of the chain is verified)
//   • payment VERIFIED  — is THIS tx confirmed in a block? (status + confirmations + the block tx)
// The returned `record` is what the client stores in the ICE `.history` for later minting / proof.
app.get('/api/wallet/:name/verify', async (req, res) => {
  const txid = req.query.txid;
  const minConf = Math.max(1, Number(req.query.minConf) || 1);
  if (!txid) return res.status(400).json({ error: 'need ?txid=' });
  try {
    const [gt, chain] = await Promise.all([
      rpc('gettransaction', [txid, null, true], req.params.name),   // watch-only wallet tx + decoded
      rpc('getblockchaininfo'),
    ]);
    const conf = gt.confirmations || 0;
    const received = (gt.details || []).filter(d => d.category === 'receive');
    const amountBtc = received.reduce((s, d) => s + (d.amount || 0), 0);
    // node validation context — pruned validates identically to archival; accuracy = verified fraction
    const chainAccuracyPct = +(100 * (chain.verificationprogress ?? 0)).toFixed(6);
    const nodeValidation = chain.pruned
      ? `pruned node (prune=${chain.pruneheight != null ? 'active' : '?'}) — full validation, identical accuracy to archival`
      : 'archival node — full validation';
    // payment verdict
    let status = 'UNCONFIRMED';
    if (conf >= minConf && conf >= 6) status = 'VERIFIED';
    else if (conf >= minConf) status = 'CONFIRMING';
    else if (conf >= 1) status = 'CONFIRMING';
    else if (gt.inMempool || gt['in-active-chain'] === false) status = 'PENDING';
    const verified = status === 'VERIFIED';
    // proof-grade record for .history / minting: the block-anchored transaction
    const record = {
      kind: 'verified-payment', status, txid,
      amountBtc, confirmations: conf,
      blockhash: gt.blockhash || null, blockheight: gt.blockheight ?? null, blocktime: gt.blocktime ?? null,
      addresses: received.map(d => d.address).filter(Boolean),
      // the raw block transaction — the thing you mint/anchor as proof of receipt
      rawtx: gt.hex || null,
      nodeValidation, chainAccuracyPct,
    };
    ok(res, {
      status, verified, confirmations: conf, minConf,
      payment: { amountBtc, addresses: record.addresses, txid,
                 block: gt.blockhash ? { hash: gt.blockhash, height: gt.blockheight, time: gt.blocktime } : null },
      nodeValidation, chainAccuracyPct,
      note: verified
        ? 'VERIFIED — confirmed in a block by your own fully-validating node. record is proof-grade (mint/anchor).'
        : `${status} — ${conf}/${minConf}+ confirmations (need 6 for VERIFIED). node has validated ${chainAccuracyPct}% of the chain.`,
      record,   // ← store this in ICE .history for minting / further proof functions
    });
  } catch (e) { fail(res, e); }
});

// Build an UNSIGNED PSBT for the client to sign offline. Server never signs.
app.post('/api/wallet/:name/send', async (req, res) => {
  try {
    let { to, amountBtc, feeRate } = req.body;
    if (!to || !amountBtc) return res.status(400).json({ error: 'need {to, amountBtc}' });
    let resolved = null;
    if (ens.isEnsName(to)) {                                   // send to a NAME: its ENSIP-9 Bitcoin record (coin type 0)
      const r = await ens.resolve(to);
      if (!r.btc?.address) return res.status(400).json({ error: `${r.name} has no Bitcoin address record on ENS (${r.error || 'coin type 0 unset'}) — ask the holder to set one, or paste an address` });
      resolved = { name: r.name, address: r.btc.address, source: r.source }; to = r.btc.address;
    }
    const opts = feeRate ? { fee_rate: feeRate } : {};
    const r = await rpc('walletcreatefundedpsbt', [[], [{ [to]: amountBtc }], 0, opts], req.params.name);
    ok(res, { psbt: r.psbt, fee: r.fee, to, resolved, note: 'Sign this PSBT on your device, then POST the signed tx hex to /api/broadcast.' });
  } catch (e) { fail(res, e); }
});

// ---- ENS — the EVM connector (shared/ens.mjs): bankon.eth and any name, read live, never a key ----
// Mainnet by default; `network=sepolia` for the ENSv2 prototype names (agenticplace/marketspace).
app.get('/api/ens/resolve', async (req, res) => {
  try {
    const r = await ens.resolve(req.query.name, req.query.network || 'mainnet');
    const ct = req.query.coinType != null ? Number(req.query.coinType) : null;
    ok(res, ct == null ? r : { ...r, address: ct === 60 ? r.eth : ct === 0 ? r.btc?.address ?? null : r.coins[ct] ?? null });
  } catch (e) { res.status(400).json({ ok: false, error: String(e.message || e) }); }
});
app.get('/api/ens/reverse', async (req, res) => {
  try { ok(res, await ens.reverse(req.query.address, req.query.network || 'mainnet')); }
  catch (e) { res.status(400).json({ ok: false, error: String(e.message || e) }); }
});
app.get('/api/ens/profile', async (req, res) => {
  try { ok(res, await ens.profile(req.query.name, req.query.network || 'mainnet')); }
  catch (e) { res.status(400).json({ ok: false, error: String(e.message || e) }); }
});
app.get('/api/ens/identity', async (req, res) => {           // BANKON's own name: bankon.eth
  try { ok(res, { ...(await ens.identity(req.query.network || 'mainnet')), ensName: ens.BANKON_ENS_NAME }); }
  catch (e) { res.status(502).json({ ok: false, error: String(e.message || e), ensName: ens.BANKON_ENS_NAME }); }
});

app.post('/api/broadcast', async (req, res) => {
  try {
    const { hex } = req.body;
    if (!hex) return res.status(400).json({ error: 'need {hex} of a fully-signed tx' });
    ok(res, { txid: await rpc('sendrawtransaction', [hex]) });
  } catch (e) { fail(res, e); }
});

// --- Canonical OP_RETURN anchor (Bitcoin-timestamped proof-of-existence) ---
// Anchor a 32-byte hash (or hash arbitrary data) to the chain. Needs a funded anchor
// wallet (BANKON_ANCHOR_WALLET); on mainnet that means full sync + funds.
app.post('/api/anchor', async (req, res) => {
  try {
    const { hash, data, feeRate, wallet } = req.body || {};
    const input = hash != null ? hash : data;
    if (input == null) return res.status(400).json({ error: 'provide "hash" (64-hex) or "data" to anchor' });
    ok(res, await anchorHash(input, { wallet, feeRate }));
  } catch (e) { fail(res, e); }
});

// Verify an anchor: does the tx's OP_RETURN equal the hash of the supplied data/hash?
app.post('/api/verify', async (req, res) => {
  try {
    const { txid, data, hash } = req.body || {};
    if (!txid) return res.status(400).json({ error: 'provide "txid"' });
    const input = hash != null ? hash : data;
    if (input == null) return res.status(400).json({ error: 'provide "data" or "hash" to check against' });
    ok(res, await verifyAnchor(txid, input));
  } catch (e) { fail(res, e); }
});

app.get('/api/health', async (req, res) => {
  try {
    const info = await rpc('getblockchaininfo');
    ok(res, { chain: info.chain, blocks: info.blocks, progress: info.verificationprogress, ibd: info.initialblockdownload });
  } catch (e) { fail(res, e); }
});

// --- POST-QUANTUM POC: Falcon (FN-DSA) wallet-creation option (experimental / CP2048-QR Tier-Q) ---
// Bridges to the bankon-vault pqc_falcon module (Python). HONEST: Bitcoin signing stays secp256k1;
// this mints a PQC identity key for the quantum-native path. The server NEVER returns the secret key
// (non-custodial): the /demo endpoint proves keygen+sign+verify and returns the PUBLIC key only.
import { execFile } from 'node:child_process';
const VAULT_PY = join(__dir, '..', 'bankon-vault');
function _pqcPy(code) {
  return new Promise((resolve) => {
    execFile('python3', ['-c', `import sys;sys.path.insert(0,${JSON.stringify(VAULT_PY)});` + code],
      { timeout: 20000 }, (err, stdout) => {
        try { resolve(JSON.parse(stdout.trim() || '{}')); }
        catch { resolve({ ok: false, error: (err && err.message) || 'pqc bridge failed' }); }
      });
  });
}
app.get('/api/pqc/falcon/status', async (req, res) => {
  ok(res, await _pqcPy('import json;from bankon_vault import pqc_falcon;print(json.dumps(pqc_falcon.status()))'));
});
app.post('/api/pqc/falcon/demo', async (req, res) => {
  const r = await _pqcPy(
    'import json;from bankon_vault import pqc_falcon as f\n' +
    'v="Falcon-512"\n' +
    'st=f.status()\n' +
    'if not f.available(v):\n print(json.dumps({"ok":False,**st}))\n' +
    'else:\n kp=f.generate(v);sig=f.sign(kp["secret_key"],b"BANKON PQC POC",v);' +
    'ver=f.verify(kp["public_key"],b"BANKON PQC POC",sig,v);' +
    'print(json.dumps({"ok":True,"variant":v,"tier":kp["tier"],"public_key":kp["public_key"][:64]+"…",' +
    '"public_key_bytes":len(kp["public_key"])//2,"signature_bytes":len(sig)//2,"verified":ver,"note":kp["note"]}))');
  ok(res, r);
});

// --- 🜚 Ordinals bridge (same contract as the Console's /api/ord): one POST → one bridge process,
// stdin JSON → stdout JSON. bankon-ord keeps its own fail-closed gates (ordinal/cardinal isolation,
// material-funds refusal, unknown-balance refusal, DRY-RUN unless confirm+approved). Loopback only.
import { spawn as _spawnOrd } from 'node:child_process';
import { existsSync as _existsOrd } from 'node:fs';
const ORD_DIR = join(__dir, '..', 'bankon-ord');
app.post('/api/ord', (req, res) => {
  if (!_existsOrd(join(ORD_DIR, 'bankon_ord', 'webbridge.py')))
    return res.json({ ok: false, error: 'bankon-ord module not found beside the WaaS' });
  const py = _spawnOrd('python3', ['-m', 'bankon_ord.webbridge'], { cwd: ORD_DIR });
  let out = '', err = '';
  const t = setTimeout(() => { try { py.kill('SIGKILL'); } catch {} }, 180_000);
  py.stdout.on('data', d => out += d);
  py.stderr.on('data', d => err += d);
  py.on('error', e => { clearTimeout(t); res.json({ ok: false, error: String(e.message) }); });
  py.on('close', (code) => {
    clearTimeout(t);
    if (res.headersSent) return;
    try { res.json(JSON.parse(out)); }
    catch { res.json({ ok: false, error: (err || out || `bridge exited ${code}`).slice(0, 600) }); }
  });
  py.stdin.end(JSON.stringify(req.body || {}));
});

// --- Node intelligence: collect live network into Postgres (pgvector + pgvectorscale) ---
// Collects from THIS single Bitcoin Core instance (addrman + peers), enriches with GeoIP,
// tracks uptime/version, embeds for vector search. Needs DATABASE_URL (your pgvectorscale DB).
let _collecting = false;
app.post('/api/nodes/collect', async (req, res) => {
  if (_collecting) return res.status(409).json({ ok: false, error: 'a collection pass is already running' });
  const dryRun = !DATABASE_URL || req.body?.dryRun === true;
  _collecting = true;
  try { ok(res, await collectOnce({ dryRun, limit: req.body?.limit || 5000 })); }
  catch (e) { fail(res, e); }
  finally { _collecting = false; }
});
app.get('/api/nodes/stats', async (req, res) => {
  if (!DATABASE_URL) return res.status(503).json({ ok: false, error: 'DATABASE_URL not set (no pgvectorscale DB configured)' });
  try { ok(res, await stats()); } catch (e) { fail(res, e); }
});

// Opt-in background collection loop (set BANKON_COLLECT_MS, e.g. 600000 = 10 min).
const COLLECT_MS = Number(process.env.BANKON_COLLECT_MS) || 0;
if (COLLECT_MS && DATABASE_URL) {
  const tick = async () => {
    if (_collecting) return; _collecting = true;
    try { const r = await collectOnce({}); console.log(`[collector] upserted ${r.collected} nodes (${r.geocoded} geocoded)`); }
    catch (e) { console.error('[collector]', e.message); }
    finally { _collecting = false; }
  };
  setInterval(tick, COLLECT_MS); setTimeout(tick, 5000);
  console.log(`BANKON node collector: every ${COLLECT_MS / 1000}s → ${DATABASE_URL.replace(/:[^:@/]+@/, ':***@')}`);
}

// atomic-swap (Bitcoin leg) routes — additive, built from Core primitives, non-custodial
app.use(swapRouter());

app.listen(PORT, '127.0.0.1', () =>
  console.log(`BANKON WaaS API on http://127.0.0.1:${PORT}  (non-custodial; node holds watch-only descriptors only)`));
