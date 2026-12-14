"""What comes before a +8% week?  Hit = the high within 5 sessions reaches +8% over the next day's open.

Prints the base rate and the hit rate by decile of each feature, separately for the discovery period
(before DISCOVERY_END) and the later test period, so a pattern that only fits one period is visible.
Usage: python3 weekly/explore.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel

DISCOVERY_END = pd.Timestamp("2025-12-31")
FEATS = ["r1", "r5", "r20", "r60", "vr", "vr5", "squeeze", "hi20", "hi250", "lo250", "cpos", "dma50", "dma200",
         "deliv", "deliv5", "atr20", "tv20", "c"]


def universe(d):
    return d[(d.tv20 >= 2e7) & (d.c >= 30) & d.fmax.notna()]


def main():
    d = universe(panel.build())
    d["hit"] = d.fmax >= 0.08
    a, b = d[d.day <= DISCOVERY_END], d[d.day > DISCOVERY_END]
    print(f"Rows {len(d):,}  discovery {a.day.min().date()}..{a.day.max().date()}  test ..{b.day.max().date()}")
    print(f"Base rate of a +8% high within 5 sessions: discovery {a.hit.mean():.1%}  test {b.hit.mean():.1%}")
    print(f"Base rate of closing day 5 >= +8%: {(d.fret >= .08).mean():.1%}   of touching -4% first-ish (fmin<=-4%): {(d.fmin <= -.04).mean():.1%}\n")
    for f in FEATS:
        q = a[f].quantile(np.linspace(0, 1, 11)).values.copy()
        q[0], q[-1] = -np.inf, np.inf
        q = np.unique(q)
        ca, cb = pd.cut(a[f], q), pd.cut(b[f], q)
        ra = a.groupby(ca, observed=True).hit.mean()
        rb = b.groupby(cb, observed=True).hit.mean()
        fa = a.groupby(ca, observed=True).fret.mean()
        line = "  ".join(f"{x:.0%}/{y:.0%}" for x, y in zip(ra.values, rb.reindex(ra.index).values))
        print(f"{f:8s} hit% by decile (disc/test): {line}")
        print(f"{'':8s} decile edges: {np.round(q[1:-1], 3).tolist()}")
        print(f"{'':8s} mean 5d return disc: {np.round(100 * fa.values, 2).tolist()}")


if __name__ == "__main__":
    main()
