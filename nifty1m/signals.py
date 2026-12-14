"""Scan 1-minute NIFTY signals: does the next 1-10 minutes move in the signal's direction?

Signal known at the close of minute t; entry at that close (the option is bought at the start of t+1).
Forward move in index points over h minutes, multiplied by the signal's direction (+1 long / -1 short).
Train 2017-2022, test 2023-2026. A 1-minute ATM option trade needs roughly +2 index points per trade
(about 1 option point of costs at delta 0.5) just to break even.

Usage: python3 nifty1m/signals.py
"""
import os, sys
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load import load

H = (1, 2, 3, 5, 10)


def features(d):
    d = d.copy()
    g = d.groupby("day", sort=False)
    d["rng"] = d.h - d.l
    d["body"] = d.c - d.o
    d["atr"] = g.rng.transform(lambda s: s.rolling(20, min_periods=5).mean().shift(1))
    d["ema9"] = g.c.transform(lambda s: s.ewm(span=9, adjust=False).mean())
    d["ema21"] = g.c.transform(lambda s: s.ewm(span=21, adjust=False).mean())
    d["dc"] = g.c.diff()
    up = d.dc.clip(lower=0)
    dn = (-d.dc).clip(lower=0)
    rs = up.groupby(d.day).transform(lambda s: s.ewm(alpha=1 / 14, adjust=False).mean()) / \
        dn.groupby(d.day).transform(lambda s: s.ewm(alpha=1 / 14, adjust=False).mean())
    d["rsi"] = 100 - 100 / (1 + rs)
    d["twap"] = g.c.transform(lambda s: s.expanding().mean())
    sgn = np.sign(d.body)
    d["streak"] = sgn.groupby((sgn != sgn.groupby(d.day).shift()).cumsum()).cumcount() + 1
    d["streak"] *= sgn
    for n in (15, 30):
        d[f"hi{n}"] = g.h.transform(lambda s, n=n: s.rolling(n).max().shift(1))
        d[f"lo{n}"] = g.l.transform(lambda s, n=n: s.rolling(n).min().shift(1))
    # opening range (first 15 minutes) and previous day levels
    orh = d[d.m < 15].groupby("day").h.max()
    orl = d[d.m < 15].groupby("day").l.min()
    d["orh"], d["orl"] = d.day.map(orh), d.day.map(orl)
    day = g.agg(H=("h", "max"), L=("l", "min"), C=("c", "last"), O=("o", "first"))
    d["pdh"] = d.day.map(day.H.shift(1))
    d["pdl"] = d.day.map(day.L.shift(1))
    d["pdc"] = d.day.map(day.C.shift(1))
    d["gap"] = d.day.map(day.O) - d.pdc
    for h in H:
        d[f"f{h}"] = g.c.shift(-h) - d.c
    # first time in the day a condition becomes true
    return d


def first_cross(d, cond):
    c = cond & ~cond.groupby(d.day).shift(1, fill_value=False)
    return c


def signals(d):
    big = d.body.abs() > 2 * d.atr
    live = (d.m >= 15) & (d.m <= 360)  # 09:30 - 15:15
    s = {}
    s["big candle -> follow"] = (np.sign(d.body) * big, live)
    s["big candle -> fade"] = (-np.sign(d.body) * big, live)
    s["3 same-colour candles -> follow"] = (np.sign(d.streak) * (d.streak.abs() == 3), live)
    s["5 same-colour candles -> fade"] = (-np.sign(d.streak) * (d.streak.abs() == 5), live)
    x = np.sign(d.ema9 - d.ema21)
    s["EMA 9/21 cross -> follow"] = (x * (x != x.groupby(d.day).shift(1)) * (d.m > 21), live)
    s["RSI14 < 20 buy / > 80 sell"] = (np.where(d.rsi < 20, 1, np.where(d.rsi > 80, -1, 0)), live)
    s["break 30-min high/low -> follow"] = (np.where(d.c > d.hi30, 1, np.where(d.c < d.lo30, -1, 0)), live)
    s["break 15-min high/low -> fade"] = (np.where(d.c > d.hi15, -1, np.where(d.c < d.lo15, 1, 0)), live)
    orb = np.where(first_cross(d, d.c > d.orh), 1, np.where(first_cross(d, d.c < d.orl), -1, 0))
    s["opening-range (15m) first breakout"] = (orb, d.m >= 15)
    pd_ = np.where(first_cross(d, d.c > d.pdh), 1, np.where(first_cross(d, d.c < d.pdl), -1, 0))
    s["prev-day high/low first break"] = (pd_, d.m >= 1)
    tw = np.sign(d.c - d.twap)
    s["TWAP cross -> follow"] = (tw * (tw != tw.groupby(d.day).shift(1)) * (d.m > 15), live)
    s["first candle direction (09:16 entry)"] = (np.sign(d.body) * (d.m == 0), d.m == 0)
    s["gap fade at 09:16"] = (-np.sign(d.gap) * (d.m == 0) * (d.gap.abs() > 50), d.m == 0)
    s["last hour: follow day trend at 14:30"] = (np.sign(d.c - d.day.map(d.groupby("day").o.first())) * (d.m == 315), d.m == 315)
    return s


def main():
    d = features(load())
    y = d.ts.dt.year
    rows = []
    for name, (sig, ok) in signals(d).items():
        sig = pd.Series(np.asarray(sig, dtype=float), index=d.index) * np.asarray(ok)
        m = sig != 0
        for per, p in (("17-22", y <= 2022), ("23-26", y >= 2023)):
            x = d[m & p]
            sg = sig[m & p]
            r = {"signal": name, "period": per, "n": len(x), "per_day": round(len(x) / max(1, x.day.nunique()), 1)}
            for h in H:
                fr = x[f"f{h}"] * sg
                r[f"pts_{h}m"] = round(fr.mean(), 2)
            r["hit_1m"] = round((x.f1 * sg > 0).mean(), 3)
            r["hit_5m"] = round((x.f5 * sg > 0).mean(), 3)
            rows.append(r)
    out = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    print("Average forward NIFTY move in the signal's direction (index points); hit = share of trades moving the right way")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
