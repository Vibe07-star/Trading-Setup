"""Bullish chart-pattern / technical setups.

Every setup is evaluated on a *completed* daily bar i (yesterday, at scan
time) and is traded on bar i+1 (today). Each one declares how it is entered:

  breakout : buy when today trades above the setup bar's high
  open     : buy at/near today's open (mean-reversion setups)

Because setups are computed over the whole history, the same boolean arrays
drive both today's scan and the historical confirmation in history.py.
"""
import numpy as np

from . import indicators as ind

ENTRY = {
    "breakout_20d": "breakout",
    "high_52w": "breakout",
    "bull_engulfing": "breakout",
    "hammer": "breakout",
    "morning_star": "breakout",
    "inside_nr7": "breakout",
    "bb_squeeze_break": "breakout",
    "ema20_50_cross": "breakout",
    "macd_cross": "breakout",
    "supertrend_flip": "breakout",
    "rsi2_pullback": "open",
}
SETUPS = tuple(ENTRY)


def features(o, h, l, c, v):
    """Indicators reused by setups, scoring and live checks."""
    f = {}
    f["atr"] = ind.atr(h, l, c, 14)
    f["atr_pct"] = f["atr"] / c
    f["ema20"], f["ema50"] = ind.ema(c, 20), ind.ema(c, 50)
    f["sma200"] = ind.sma(c, 200)
    f["vol20"] = ind.sma(v, 20)
    f["rsi14"] = ind.rsi(c, 14)
    f["rsi2"] = ind.rsi(c, 2)
    f["turnover20"] = ind.sma(c * v, 20)
    return f


def detect(o, h, l, c, v, f=None):
    """Return {setup_name: bool array} aligned with the input bars."""
    f = f or features(o, h, l, c, v)
    n = len(c)
    rng = np.maximum(h - l, 1e-9)
    body = np.abs(c - o)
    upper = h - np.maximum(o, c)
    lower = np.minimum(o, c) - l
    green = c > o
    po, ph, pl, pc = (ind.shift(x) for x in (o, h, l, c))
    vol_prev20 = ind.shift(f["vol20"])
    vol_surge = v > 1.5 * vol_prev20
    uptrend = (c > f["ema50"]) & (f["ema20"] > f["ema50"])

    s = {}
    s["breakout_20d"] = (c > ind.shift(ind.rolling_max(h, 20))) & vol_surge & green
    s["high_52w"] = (c >= ind.shift(ind.rolling_max(h, 250))) & (v > 1.2 * vol_prev20)

    s["bull_engulfing"] = (
        (pc < po) & green & (o <= pc) & (c >= po) & (body > 1.2 * np.abs(pc - po))
        & (c < ind.shift(f["ema20"], 3))  # after a pullback
    )

    near_low = l <= ind.shift(ind.rolling_min(l, 10))
    s["hammer"] = (lower >= 2 * np.maximum(body, 0.001 * c)) & (upper <= 0.25 * rng) & near_low

    o2, c2 = ind.shift(o, 2), ind.shift(c, 2)
    s["morning_star"] = (
        (c2 < o2) & (np.abs(c2 - o2) > 0.6 * ind.shift(f["atr"], 2))
        & (np.abs(pc - po) < 0.3 * ind.shift(f["atr"]))
        & green & (c > (o2 + c2) / 2)
    )

    nr7 = rng <= ind.rolling_min(rng, 7)
    s["inside_nr7"] = (h < ph) & (l > pl) & nr7 & uptrend

    lo, mid, up = ind.bollinger(c, 20, 2.0)
    width = (up - lo) / mid
    squeeze = ind.shift(width) <= ind.shift(ind.rolling_min(width, 120)) * 1.1
    recent_squeeze = np.zeros(n, bool)
    for k in range(1, 6):
        recent_squeeze |= ind.shift(squeeze.astype(float), k - 1, 0) > 0
    s["bb_squeeze_break"] = recent_squeeze & (c > up) & vol_surge

    e20, e50 = f["ema20"], f["ema50"]
    s["ema20_50_cross"] = (e20 > e50) & (ind.shift(e20) <= ind.shift(e50)) & (c > e20)

    m, sig = ind.macd(c)
    s["macd_cross"] = (m > sig) & (ind.shift(m) <= ind.shift(sig)) & (m < 0) & (c > f["ema20"])

    st = ind.supertrend(h, l, c, 10, 3.0)
    s["supertrend_flip"] = (st > 0) & (ind.shift(st) < 0)

    s["rsi2_pullback"] = (c > f["sma200"]) & (f["rsi2"] < 8) & (c > f["ema50"])

    for k in s:
        s[k] = np.nan_to_num(s[k], nan=0).astype(bool)
        s[k][:60] = False  # warm-up
    return s
