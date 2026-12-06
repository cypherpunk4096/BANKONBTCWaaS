# Wallets

BANKON wallets follow the **BTC Standard** (https://github.com/cypherpunk2048):
non-custodial, client-side keys, BIP39/32 recovery, Native SegWit by default.

## Wallet types — the accurate distinctions
| Type | Address | Script | Fees | Key on-chain | Quantum posture | Notes |
|------|---------|--------|------|--------------|-----------------|-------|
| **Native SegWit** | `bc1q…` | P2WPKH (BIP84) | lowest | **hidden until spend** (hash of the key) | strongest single-sig — if addresses are never reused | recommended default (BTC Standard) |
| **Taproot** | `bc1p…` | P2TR (BIP86) | low | **exposed from funding** (the output *is* the tweaked key) | weakest of the three; best classical privacy | some old exchanges can't send to it yet |
| **Legacy** | `1…` | P2PKH (BIP44) | highest | hidden until spend | same as Native SegWit | maximum compatibility only |
| **Multisig** | `bc1q…` | P2WSH `wsh(sortedmulti(N,…))` (BIP48) | per spend | **script hidden until spend**; the signing quorum is revealed then | each cosigner key hidden until spend | N-of-M; Taproot/MuSig2 multisig would expose one aggregate key from funding |

**The one question behind every row: which key is on-chain, and when.** A hash-protected output
reveals the public key only in the spending transaction, so an attacker with a cryptographically
relevant quantum computer would have to act inside one block's window; a Taproot output reveals it
the moment it is funded. Nothing here makes secp256k1 quantum-safe — it does not; it chooses how
long the key is exposed. Rules that follow: **never reuse an address** (a spent `bc1q` address has
revealed its key — the next deposit to it is as exposed as Taproot), prefer `bc1q` for coins held
for years, use `bc1p` where its privacy and script efficiency matter today.

### Where Algorand and ₿itcoin meet
The same argument decides the Algorand twin ([bankon-algo](../bankon-algo/README.md)): an Algorand
**address is its Ed25519 public key**, exposed from the first transaction — there is no hash-protected
form; the mitigation is **rekeying** (rotate the signing key under the same address). Algorand fields
**Falcon** (FN-DSA) for its state proofs, which is why bankon-vault's quantum-native POC is Falcon.

### Beyond Falcon — HAWK and the other birds
Falcon is being standardised as **FN-DSA** (NTRU lattices); **HAWK** is the next bird in that
lattice lineage — a sibling scheme on a different hardness assumption (the module lattice isomorphism
problem) that drops Falcon's floating-point Gaussian sampling — and is a NIST additional-signature
**candidate, not a standard**. BANKON's rule for every bird: a scheme is
offered as a signing option only when it is standardised **and** a chain can verify it; until then
it appears as what it is — an identity/authorization key beside the classical one (see
[security.md](security.md#quantum-posture--continued-compliance-cp2048-qr)).

## Create → receive → send (single-sig)
1. **Create** — http://127.0.0.1:8088 → *Use BTC Standard defaults* → *Generate*. Write
   down the recovery phrase. Click *Register watch-only with BANKON*.
2. **Receive** — use the displayed first address, or `GET /api/wallet/:name/receive`.
   Deposit BTC to it.
3. **Send** — in the *Send bitcoin* panel: enter recipient (an address, or an **ENS name** such as
   `yourname.eth` — the page shows the Bitcoin address it resolves to before anything is signed; a name
   with no Bitcoin record is refused) + amount, pick a fee tier,
   paste your recovery phrase. *Prepare & sign locally* builds the PSBT on the node and
   **signs in your browser**; *Broadcast* relays the signed transaction.

The recovery phrase is used only in-browser to sign. It is never sent to the server.

## Offline / air-gapped signing
http://127.0.0.1:8088/offline-client.html (or save the file and open it offline):
- Generate a wallet, or
- Paste an unsigned PSBT + recovery phrase → get signed hex → broadcast from any node
  (e.g. Console → RPC Console → `sendrawtransaction`).

It makes **zero network calls** for signing. For true air-gap, vendor the `@scure` libs
locally (see the comment at the bottom of the file's source).

## Multisig (N-of-M)
Each cosigner generates a wallet and shares only their **public** `{ xpub, fingerprint,
path }` (path `48'/0'/0'/2'`). Register via `POST /api/wallet/multisig` with the
threshold and cosigner keys → a `wsh(sortedmulti(N,…))` watch-only wallet.

**Spending:** build the PSBT on the node, each of the required cosigners signs it with the
offline client, then `combinepsbt` the partials and broadcast. Verified end-to-end on
regtest by `bankon-waas/test-multisig-regtest.sh` (2-of-3).

## Bulk / admin (custodial — internal use only)
`bankon-wallet.sh` bulk-creates Core-custodied wallets for admin scenarios. This is NOT
the non-custodial product path; prefer the WaaS for user wallets.
