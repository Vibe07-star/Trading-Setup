"""Upper bound check: can a model trained on 2017-2022 1-minute NIFTY data predict the next 1-10 minutes
well enough in 2023-2026 to pay for an ATM option round trip (about 2 index points at delta 0.5)?

Gradient-boosted trees on ~20 features known at the close of each minute (09:30-15:15).
Reports, for the test years, the average forward move in the predicted direction for the most confident
1%, 5% and 20% of minutes. If even the top 1% stays well below ~2 points, no rule built from these
inputs can be traded with options at a 1-minute horizon.

Usage: python3 nifty1m/model_scan.py
"""
import os, sys
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load import load
from signals import features


def build():
    d = features(load())
    g = d.groupby("day", sort=False)
    a = d.atr.replace(0, np.nan)
    X = pd.DataFrame(index=d.index)
    for n in (1, 3, 5, 10, 30):
        X[f"ret{n}"] = (d.c - g.c.shift(n)) / a
    X["body"] = d.body / a
    X["rng"] = d.rng / a
    X["atr_pct"] = d.atr / d.c * 1e4
    X["vs_twap"] = (d.c - d.twap) / a
    dh, dl = g.h.cummax(), g.l.cummin()
    X["pos_day"] = (d.c - dl) / (dh - dl).replace(0, np.nan)
    X["from_hi"] = (dh - d.c) / a
    X["from_lo"] = (d.c - dl) / a
    X["vs_or"] = np.where(d.c > d.orh, (d.c - d.orh) / a, np.where(d.c < d.orl, (d.c - d.orl) / a, 0))
    X["vs_pdc"] = (d.c - d.pdc) / d.pdc * 1e4
    X["gap"] = d.gap / d.pdc * 1e4
    X["rsi"] = d.rsi
    X["ema"] = (d.ema9 - d.ema21) / a
    X["streak"] = d.streak
    X["minute"] = d.m
    wd = d.ts.dt.weekday
    X["expiry"] = np.where(d.ts < "2025-09-01", wd == 3, wd == 1).astype(int)  # Thu weekly, Tue from Sep 2025
    X["weekday"] = wd
    ok = (d.m >= 15) & (d.m <= 360) & X.notna().all(axis=1)
    return d[ok], X[ok]


def main():
    d, X = build()
    test = d.ts.dt.year >= 2023
    pd.set_option("display.width", 200)
    for h in (1, 3, 5, 10):
        y = d[f"f{h}"]
        m = y.notna()
        tr, te = m & ~test, m & test
        mdl = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=31,
                                            min_samples_leaf=500, l2_regularization=1.0, random_state=0)
        mdl.fit(X[tr], y[tr].clip(-60, 60))
        p = pd.Series(mdl.predict(X[te]), index=X[te].index)
        yt = y[te]
        conf = p.abs()
        out = []
        for q in (0.80, 0.95, 0.99):
            sel = conf >= conf.quantile(q)
            r = np.sign(p[sel]) * yt[sel]
            out.append(f"top {100 * (1 - q):.0f}%: {r.mean():+.2f} pts (hit {(r > 0).mean():.1%}, n={sel.sum()})")
        corr = np.corrcoef(p, yt)[0, 1]
        print(f"{h:2d}-min horizon | test corr {corr:+.3f} | " + " | ".join(out))


if __name__ == "__main__":
    main()
