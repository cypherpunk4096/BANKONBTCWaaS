"""ta — technical-analysis primitives on plain Python lists (no numpy): the studies the chart
desk draws. Every function takes a list of floats (None allowed = gap) and returns a list of the
SAME length aligned to the input, with None where the study is not yet defined.

    sma(xs, n) · ema(xs, n) · stddev(xs, n)
    bollinger(xs, n=20, k=2.0)      → (mid, upper, lower)
    ribbon(xs, periods)             → [ema(xs, p) for p in periods]
    macd(xs, fast=12, slow=26, sig=9) → (macd_line, signal, histogram)
    rsi(xs, n=14)                   → 0..100 (Wilder smoothing)

Pure, deterministic, tested by `python3 ta.py`.
"""


def _f(x):
    return None if x is None else float(x)


def sma(xs, n):
    out, win, s = [None] * len(xs), [], 0.0
    for i, x in enumerate(xs):
        x = _f(x)
        if x is None:
            win, s = [], 0.0; continue
        win.append(x); s += x
        if len(win) > n: s -= win.pop(0)
        if len(win) == n: out[i] = s / n
    return out


def ema(xs, n):
    out, k, prev, seed = [None] * len(xs), 2.0 / (n + 1), None, []
    for i, x in enumerate(xs):
        x = _f(x)
        if x is None:
            prev, seed = None, []; continue
        if prev is None:
            seed.append(x)
            if len(seed) == n: prev = sum(seed) / n; out[i] = prev
            continue
        prev = x * k + prev * (1 - k); out[i] = prev
    return out


def stddev(xs, n):
    out, win = [None] * len(xs), []
    for i, x in enumerate(xs):
        x = _f(x)
        if x is None:
            win = []; continue
        win.append(x)
        if len(win) > n: win.pop(0)
        if len(win) == n:
            m = sum(win) / n
            out[i] = (sum((v - m) ** 2 for v in win) / n) ** 0.5
    return out


def bollinger(xs, n=20, k=2.0):
    mid, sd = sma(xs, n), stddev(xs, n)
    up = [None if (m is None or s is None) else m + k * s for m, s in zip(mid, sd)]
    lo = [None if (m is None or s is None) else m - k * s for m, s in zip(mid, sd)]
    return mid, up, lo


def ribbon(xs, periods=(8, 13, 21, 34, 55)):
    return [ema(xs, p) for p in periods]


def macd(xs, fast=12, slow=26, sig=9):
    ef, es = ema(xs, fast), ema(xs, slow)
    line = [None if (a is None or b is None) else a - b for a, b in zip(ef, es)]
    signal = ema(line, sig)
    hist = [None if (m is None or s is None) else m - s for m, s in zip(line, signal)]
    return line, signal, hist


def rsi(xs, n=14):
    out = [None] * len(xs)
    gain = loss = None; prev = None; cnt = 0; g_sum = l_sum = 0.0
    for i, x in enumerate(xs):
        x = _f(x)
        if x is None:
            prev = None; gain = loss = None; cnt = 0; g_sum = l_sum = 0.0; continue
        if prev is None:
            prev = x; continue
        d = x - prev; prev = x
        g, l = max(d, 0.0), max(-d, 0.0)
        if gain is None:                      # Wilder seed: simple average of the first n moves
            cnt += 1; g_sum += g; l_sum += l
            if cnt == n:
                gain, loss = g_sum / n, l_sum / n
                out[i] = 100.0 if loss == 0 else 100.0 - 100.0 / (1 + gain / loss)
            continue
        gain = (gain * (n - 1) + g) / n; loss = (loss * (n - 1) + l) / n
        out[i] = 100.0 if loss == 0 else 100.0 - 100.0 / (1 + gain / loss)
    return out


if __name__ == "__main__":
    xs = [float(v) for v in range(1, 61)]
    assert sma(xs, 5)[4] == 3.0 and sma(xs, 5)[3] is None
    assert abs(ema(xs, 5)[-1] - 58.0) < 1e-9          # a straight line's EMA lags by (n-1)/2
    m, u, l = bollinger(xs, 20, 2.0)
    assert u[-1] > m[-1] > l[-1] and m[19] == 10.5
    line, sig, hist = macd(xs)
    assert line[-1] is not None and sig[-1] is not None and abs(hist[-1]) < 1e-6   # constant slope → flat MACD
    r = rsi(xs, 14); assert r[14] == 100.0 and r[13] is None
    down = list(reversed(xs)); assert rsi(down, 14)[-1] == 0.0
    gap = xs[:10] + [None] + xs[11:]; assert sma(gap, 5)[12] is None and sma(gap, 5)[15] is not None
    print("ta ok")
