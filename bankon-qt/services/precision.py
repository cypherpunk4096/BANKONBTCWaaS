"""Exact-arithmetic formatting for BANKON's scientific surfaces (BTC.oracle, ICE).

Monetary values arrive as INTEGER SATOSHIS from Core (getblockstats) and stay integers;
display conversion is Decimal, never float — accuracy to 0.00000001 BTC is structural,
and derived metrics render to 0.000000000000000001 (18 dp) per the scientific-audit spec.
Expected proof-of-work is computed from the header `bits` field with pure integer math.
"""
from decimal import Decimal, getcontext, ROUND_DOWN, ROUND_HALF_UP

getcontext().prec = 60          # far above 18 dp — headroom so quantize never rounds up work

SAT_PER_BTC = 10 ** 8
_Q18 = Decimal(1).scaleb(-18)   # 0.000000000000000001
_DIM = "#5a6b7b"                # corporate grey-blue for the padded zero tail


def _group(intpart: str) -> str:
    neg = intpart.startswith("-")
    if neg:
        intpart = intpart[1:]
    return ("-" if neg else "") + f"{int(intpart):,}" if intpart else "0"


def btc18(sats) -> str:
    """Integer satoshis → exact 18-dp BTC string ('6.250000000000000000').
    The first 8 decimals are the satoshi-native resolution; the last 10 are exact zeros."""
    if sats is None:
        return "—"
    d = (Decimal(int(sats)) / SAT_PER_BTC).quantize(_Q18, rounding=ROUND_DOWN)
    ip, _, fp = format(d, "f").partition(".")
    return f"{_group(ip)}.{fp.ljust(18, '0')}"


def btc18_html(sats) -> str:
    """btc18 with the sub-satoshi zero tail dimmed (rich-text labels only)."""
    s = btc18(sats)
    if s == "—":
        return s
    head, tail = s[:-10], s[-10:]
    return f"{head}<span style='color:{_DIM}'>{tail}</span>"


def dec18(numer, denom=1, unit: str = "") -> str:
    """Exact Decimal division rendered to 18 dp — for derived metrics (tx/s, ratios, minutes)."""
    if numer is None or denom in (None, 0):
        return "—"
    # ROUND_HALF_UP at the 18th decimal: a 19th digit of 5 or more rounds the 18th up (2026-12-10, operator's rule)
    d = (Decimal(str(numer)) / Decimal(str(denom))).quantize(_Q18, rounding=ROUND_HALF_UP)
    ip, _, fp = format(d, "f").partition(".")
    out = f"{_group(ip)}.{fp.ljust(18, '0')}"
    return f"{out} {unit}".rstrip()


def pct18(part, whole) -> str:
    """part/whole as an exact 18-dp percentage string."""
    if part is None or whole in (None, 0):
        return "—"
    return dec18(Decimal(str(part)) * 100, whole, "%")


def work_from_bits(bits: int) -> int:
    """Exact expected hashes to solve a block from the compact `bits` target.
    work = 2^256 // (target + 1) — pure integer math (Core's GetBlockProof)."""
    exp = bits >> 24
    mant = bits & 0xFFFFFF
    target = mant << (8 * (exp - 3)) if exp > 3 else mant >> (8 * (3 - exp))
    if target <= 0:
        return 0
    return (1 << 256) // (target + 1)


def chainwork_int(hex_str: str) -> int:
    """getblockheader.chainwork hex → exact cumulative-hashes integer."""
    try:
        return int(hex_str, 16)
    except (TypeError, ValueError):
        return 0


def sci_int(n: int, sig: int = 6) -> str:
    """Exact integer with a scientific-notation companion: '359,806,… (≈3.59806e+23)'.
    The integer is the truth; the ≈ form is orientation."""
    if n is None:
        return "—"
    n = int(n)
    approx = f"{Decimal(n):.{sig}e}".replace("E", "e")
    return f"{n:,}  (≈{approx})"


# ── ₿ PRECISION CONVERTER — BTC · mBTC · µBTC (bits) · sat · msat, exact Decimal, round half up ────────────────
# Every unit is an exact power of ten of the satoshi, so conversions are exact; rounding happens ONCE, at the
# requested number of decimals, ROUND_HALF_UP (…5 rounds up). A satoshi is the smallest unit on-chain: any
# amount below 1 sat (or a msat remainder) is shown and FLAGGED, never silently dropped.
UNITS = {"BTC": Decimal(10) ** 8, "mBTC": Decimal(10) ** 5, "µBTC": Decimal(100), "bits": Decimal(100),
         "sat": Decimal(1), "msat": Decimal("0.001")}
UNIT_DP = {"BTC": 8, "mBTC": 5, "µBTC": 2, "bits": 2, "sat": 0, "msat": 0}      # the on-chain resolution of each unit


ROUNDING = {   # the three-choice rule: how the LAST digit is decided
    "half-up": ("round half up — …5 rounds up (default)", ROUND_HALF_UP),
    "as-is":   ("as is — always 18 decimals, the digits as they are, never rounded", None),
    "down":    ("truncate — drop digits past the last place", ROUND_DOWN),
}


def convert(amount, from_unit="BTC", to_unit="sat", dp=None, fiat_per_btc=None, rounding="half-up"):
    """Convert `amount` (str / int / Decimal — never float) between Bitcoin units, optionally to fiat.
    dp: decimals in the result (default = the unit's on-chain resolution; up to 18). Returns a dict:
    value (Decimal, rounded half up), text (grouped), exact (unrounded Decimal), sats (exact Decimal),
    sub_sat (True when the amount is not a whole number of satoshis), rounded (True if rounding changed it)."""
    if isinstance(amount, float): amount = repr(amount)               # a float literal → its shortest exact text
    a = Decimal(str(amount).replace(",", "").replace("_", "").strip())
    if from_unit not in UNITS: raise ValueError(f"unknown unit {from_unit}; one of {', '.join(UNITS)}")
    sats = a * UNITS[from_unit]
    if to_unit in UNITS:
        exact = sats / UNITS[to_unit]; places = UNIT_DP[to_unit] if dp is None else int(dp)
    else:                                                              # fiat: needs a price, 2 dp by default
        if fiat_per_btc is None: raise ValueError("fiat conversion needs fiat_per_btc")
        exact = sats / UNITS["BTC"] * Decimal(str(fiat_per_btc)); places = 2 if dp is None else int(dp)
    places = max(0, min(18, places))
    if rounding == "as-is":                                            # AS IS = 18 digits of accuracy, enforced: every
        places = 18                                                    # result carries exactly 18 decimals; digits are
        value = exact.quantize(_Q18, rounding=ROUND_DOWN)              # kept as they are (never rounded up); anything
                                                                       # past the 18th is cut and flagged (beyond_18)
    else:
        q = Decimal(1).scaleb(-places)
        value = exact.quantize(q, rounding=ROUNDING.get(rounding, ROUNDING["half-up"])[1] or ROUND_HALF_UP)
    ip, _, fp = format(value, "f").partition(".")
    text = _group(ip.lstrip("-") or "0") + (("." + fp) if places else "")
    if value < 0: text = "-" + text
    return dict(value=value, text=text, unit=to_unit, exact=exact, sats=sats, dp=places, rounding=rounding, beyond_18=exact != exact.quantize(_Q18, rounding=ROUND_DOWN),
                sub_sat=sats != sats.to_integral_value(), rounded=value != exact)


if __name__ == "__main__":                    # self-test: python3 -m services.precision
    assert convert("1", "BTC", "sat")["text"] == "100,000,000"
    assert convert("0.000000015", "BTC", "sat")["text"] == "2"                 # 1.5 sat → rounds HALF UP to 2
    assert convert("0.000000014", "BTC", "sat")["text"] == "1"                 # 1.4 sat → 1
    r = convert("0.000000015", "BTC", "sat"); assert r["sub_sat"] and r["rounded"]
    assert convert("12345", "sat", "BTC")["text"] == "0.00012345"
    assert convert("1", "sat", "BTC", dp=18)["text"] == "0.000000010000000000"
    assert convert("2", "bits", "sat")["text"] == "200"
    assert convert("0.5", "BTC", "USD", fiat_per_btc="43564.005")["text"] == "21,782.00"   # 21,782.0025 → .00
    assert convert("0.5", "BTC", "USD", fiat_per_btc="43564.01")["text"] == "21,782.01"    # 21,782.005 → .01 (half up)
    assert dec18(1, 3) == "0.333333333333333333" and dec18(2, 3) == "0.666666666666666667"   # 19th digit 6 → up
    assert convert("0.000000015", "BTC", "sat", rounding="as-is")["text"] == "1.500000000000000000"   # as is: 18 dp, no rounding
    assert convert("0.000000015", "BTC", "sat", rounding="down")["text"] == "1"             # truncate
    assert convert("1", "sat", "BTC", rounding="as-is")["text"] == "0.000000010000000000"
    r = convert("1", "BTC", "USD", fiat_per_btc="1", rounding="as-is"); assert r["text"] == "1.000000000000000000" and not r["beyond_18"]
    r = convert("1", "sat", "USD", fiat_per_btc="0.000000000000000003", rounding="as-is"); assert r["beyond_18"]   # 3e-26 → cut, flagged
    print("precision ok")
