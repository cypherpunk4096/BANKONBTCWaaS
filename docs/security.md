# Security

## Non-custodial guarantees (enforced, not just promised)
1. **Keys are minted client-side.** `keygen.mjs` runs in the browser/offline file; the
   mnemonic and xprv never leave the device.
2. **The server rejects secrets.** Any request body containing
   `mnemonic|xprv|seed|privkey|wif|passphrase` → HTTP 400 (`server.mjs` `rejectPrivate`).
3. **The node cannot spend.** Wallets are imported with `disable_private_keys=true`
   (watch-only). The node builds **unsigned** PSBTs only.
4. **Signing is client-side.** `sign.mjs` / the in-page signer / the offline client
   produce the signed tx; the server only broadcasts the finalized hex.
5. **No secrets are logged.** The API servers log boot banners only — never request
   bodies. (Audited; the one mnemonic `console.log` is in keygen.mjs's local CLI demo,
   guarded by `import.meta.url`, never run by the server.)

## API authentication
Off by default for local use. To require auth, set a token:
```bash
BANKON_API_TOKEN=your-long-random-token node server.mjs
```
Then `/api/*` requires `Authorization: Bearer your-long-random-token` (constant-time
compared). Static UI assets remain public. Configured via `shared/security.mjs`.

## Rate limiting
`shared/security.mjs` applies a generous in-memory sliding-window limit (default 120
req/min per IP) to backstop abuse. Tune in code if exposing beyond localhost.

## Encrypted backups
```bash
bankon-backup.sh create   # AES-256 + PBKDF2 (200k iters) of the wallet registry
bankon-backup.sh restore <file.enc>
```
The registry holds **public** watch-only descriptors + metadata (no private keys);
encryption prevents a backup from leaking which addresses you own. **Your private
recovery phrases are not in scope here** — back those up yourself (write them down).

## Client-code integrity
The browser keygen/signer is auditable. For the strongest assurance use
`offline-client.html` — a single self-contained file you can inspect and run offline, so a
server can't ship tampered signing code. (For full air-gap, vendor the `@scure` libs
locally instead of the CDN imports.)

## Exposure notes
Everything binds to `127.0.0.1`. If you put BANKON behind a reverse proxy, enable
`BANKON_API_TOKEN`, terminate TLS, and keep the node's RPC bound to localhost.

## Quantum posture — continued compliance (CP2048-QR)

BANKON continues to follow the **quantum-aware examples** published by cypherpunk4096 /
cypherpunk2048 ([quantum-standard](https://github.com/cypherpunk2048/quantum-standard), CP2048-QR)
and declares its capability **as it is, not as aspired**:

- **Bitcoin signing is Tier-C (classical).** secp256k1 ECDSA/Schnorr is what Bitcoin verifies; no
  wallet can change that today. BANKON never pretends otherwise — see
  [bankon-vault/SECURITY.md](../bankon-vault/SECURITY.md) for the full declaration.
- **Exposure is minimised the quantum-aware way:** keys are minted client-side and never leave the
  client; the node holds **watch-only** descriptors; BTC Standard wallets default to hash-protected
  Native SegWit outputs (the public key is revealed only when an output is spent); every receive
  uses a fresh address — no address reuse, no long-lived exposed keys. Taproot (`bc1p`) is offered
  with its distinction stated: the output *is* the key, exposed from funding — best classical
  privacy, weakest quantum posture ([wallets.md](wallets.md#wallet-types--the-accurate-distinctions)).
- **Symmetric / hash layer is PQC-baseline:** AES-256 + SHA-512 for backups and vault material
  (Grover halves it to ~128-bit — fine); descriptors and anchors use SHA-256 digests.
- **Crypto-agility is shipped, not promised:** bankon-vault's hybrid custody binds the vault master
  to **ML-KEM-768 (FIPS 203)** and its N-of-M approval to **ML-DSA (FIPS 204)**, with an FN-DSA
  (Falcon) path — so the *authorization* layer is post-quantum while the BTC signature stays classical.
- **Public-data modules carry nothing to protect:** the price card (`pricecard.py`), the chart desk
  (`chartdesk.py`) and the Geo Map (`geomap.py`) handle public market and network data only — they
  are safe to share and to drop into other projects precisely because no key ever enters them.

Each release re-reads this list against CP2048-QR; a claim that stops being true is removed, not
softened.

## Local rate limit
`shared/security.mjs` keeps 120 requests/min per remote IP; **loopback gets 1,200/min**. On this machine the Qt app
alone polls near 120/min, so a second local client (a browser tab on the Console, I.C.E., a test) was being refused
with 429 and panels went blank. The loopback ceiling stays a ceiling — a runaway local loop is still caught.
