"""Intraday gap reversal on liquid NSE stocks, as a Rs 50,000 MIS portfolio.

Each morning, using the pre-open auction price (the bhavcopy OPEN):
  gap  = open / previous close - 1;  rgap = gap - median gap of the universe
  LONG  the K stocks with the most negative rgap (rgap <= -MIN_GAP, raw gap >= -MAX_GAP)
  SHORT the K stocks with the most positive rgap (rgap >=  MIN_GAP, raw gap <=  MAX_GAP)
Enter at the open (pre-open market order fills at the auction price), exit at the close (MIS square-off).
Optional stop: exit at STOP adverse move if the day's low (long) / high (short) reaches it.

Universe: EQ series, top N by 20-day mean turnover as of the previous day, previous close >= Rs 50.
Sizing: exposure = capital x leverage, split equally over 2K slots (unused slots stay idle).
Costs per trade (round trip, % of position): Zerodha MIS brokerage min(Rs 20, 0.03%) x2, STT 0.025% on sell,
NSE txn 0.00297% x2, SEBI, stamp 0.003% buy, GST 18% on brokerage+txn, plus SLIP slippage each side.

Usage: python3 weekly/gap_reversal.py
"""
import os, sys
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import daily


def cost_pct(position_rs, slip=0.0005):
    brok = min(20.0, 0.0003 * position_rs) * 2
    txn = 0.0000297 * position_rs * 2
    stt = 0.00025 * position_rs
    stamp = 0.00003 * position_rs
    sebi = 0.000001 * position_rs * 2
    gst = 0.18 * (brok + txn + sebi)
    return (brok + txn + stt + stamp + sebi + gst) / position_rs + 2 * slip


def candidates(top_n=500):
    d = daily()[["sym", "day", "series", "prev_close", "open", "high", "low", "close", "tv"]].copy()
    d = d.sort_values(["sym", "day"])
    g = d.groupby("sym")
    d["tv20"] = g.tv.transform(lambda x: x.rolling(20, min_periods=15).mean().shift(1))
    d["rank"] = d.groupby("day").tv20.rank(ascending=False)
    # BE (trade-for-trade) stocks can't be traded intraday (no MIS) and have tight circuits: excluded.
    d = d[(d["rank"] <= top_n) & (d.prev_close >= 50) & (d.series == "EQ")].copy()
    d["gap"] = d.open / d.prev_close - 1
    d["rgap"] = d.gap - d.groupby("day").gap.transform("median")
    d["mgap"] = d.groupby("day").gap.transform("median")
    d["o2c"] = d.close / d.open - 1
    d["o2h"] = d.high / d.open - 1
    d["o2l"] = d.low / d.open - 1
    return d


def trades(d, k=5, min_gap=0.02, max_gap=0.15, stop=None, sides=("long", "short")):
    out = []
    if "long" in sides:
        x = d[(d.rgap <= -min_gap) & (d.gap >= -max_gap)].sort_values("rgap").groupby("day").head(k).copy()
        r = x.o2c.copy()
        if stop:
            r[x.o2l <= -stop] = -stop
        out.append(x.assign(side="long", ret=r))
    if "short" in sides:
        x = d[(d.rgap >= min_gap) & (d.gap <= max_gap)].sort_values("rgap", ascending=False).groupby("day").head(k).copy()
        r = -x.o2c
        if stop:
            r[x.o2h >= stop] = -stop
        out.append(x.assign(side="short", ret=r))
    return pd.concat(out)


def portfolio(t, days, capital=50_000, lev=5.0, k=5, slots=None, slip=0.0005, compound=False):
    """Daily P&L in rupees. slots = number of equal position slots (default 2k)."""
    slots = slots or (2 * k if t.side.nunique() == 2 else k)
    t = t.copy()
    pnl, cap = [], capital
    by_day = dict(tuple(t.groupby("day")))
    for day in days:
        size = (cap if compound else capital) * lev / slots
        x = by_day.get(day)
        p = 0.0 if x is None else float((size * (x.ret - cost_pct(size, slip))).sum())
        pnl.append(p)
        cap += p
    return pd.Series(pnl, index=days)


def report(pnl, capital, label):
    w = pnl.groupby(pnl.index.to_period("W-FRI")).sum()
    eq = capital + pnl.cumsum()
    dd = (eq - eq.cummax()).min()
    yrs = pnl.groupby(pnl.index.year).sum()
    print(f"{label}")
    print(f"   per week: avg Rs {w.mean():8,.0f}  median {w.median():8,.0f}  worst {w.min():9,.0f}  best {w.max():9,.0f}"
          f"  | weeks >= 5k {(w >= 5000).mean():4.0%}  >= 0 {(w > 0).mean():4.0%}  | max DD Rs {dd:,.0f}")
    print("   by year (Rs): " + "  ".join(f"{y}: {v:,.0f}" for y, v in yrs.items()))
    return w


def main():
    d = candidates()
    days = pd.DatetimeIndex(sorted(d.day.unique()))
    days = days[days >= "2021-11-01"]
    cap = 50_000
    print(f"{days[0].date()} to {days[-1].date()}, {len(days)} sessions\n")

    print("== Per-trade averages (before costs), by side and year")
    t = trades(d, k=5)
    print((100 * t.groupby([t.side, t.day.dt.year]).ret.mean()).unstack().round(2).to_string())

    print("\n== Rs 50,000 portfolio, 5 long + 5 short, exit at close, slippage 0.05%/side")
    for lev in (1, 3, 5):
        report(portfolio(t, days, cap, lev, 5), cap, f"leverage {lev}x (exposure Rs {cap * lev:,})")

    print("\n== Variants at 5x")
    for label, kw in [("long only (gap-down buy)", dict(sides=("long",))),
                      ("short only (gap-up fade)", dict(sides=("short",))),
                      ("min gap 3%", dict(min_gap=0.03)),
                      ("min gap 4%", dict(min_gap=0.04)),
                      ("3 per side", dict(k=3)),
                      ("stop 3%", dict(stop=0.03)),
                      ("stop 5%", dict(stop=0.05))]:
        kk = kw.get("k", 5)
        tt = trades(d, **kw)
        report(portfolio(tt, days, cap, 5, kk), cap, label)

    print("\n== Slippage sensitivity, 5x, 5+5")
    for s in (0.001, 0.002):
        report(portfolio(t, days, cap, 5, 5, slip=s), cap, f"slippage {s:.1%} per side")


if __name__ == "__main__":
    main()
