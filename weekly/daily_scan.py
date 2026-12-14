"""Scan short-horizon (intraday to 3-day) signals on liquid NSE stocks. Found on 2023-24, checked on 2021-22 and 2025-26.

Each signal is known by the time of entry:
  - signals using day t data -> enter at day t+1 open
  - "gap" signals use the t+1 opening price itself (known at 09:15 after the pre-open auction)
Outcomes from the t+1 open: intraday (to t+1 close), 3-day (to t+3 close).
Costs: intraday 0.10% round trip (MIS: brokerage, STT 0.025% sell, slippage); 3-day 0.25% (delivery).
Long and short are both reported: a short pays the negative of the return (intraday MIS or stock futures).

Usage: python3 weekly/daily_scan.py
"""
import os, sys
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import daily

C_ID, C_3D = 0.0010, 0.0025


def features():
    d = daily().sort_values(["sym", "day"]).reset_index(drop=True)
    g = d.groupby("sym")
    d["tv20"] = g.tv.transform(lambda x: x.rolling(20, min_periods=15).mean())
    d["rank"] = d.groupby("day").tv20.rank(ascending=False)
    tr = (d.high_a - d.low_a) / g.close_a.shift(1)
    d["atr20"] = tr.groupby(d.sym).transform(lambda x: x.rolling(20, min_periods=15).mean())
    d["dma200"] = g.close_a.transform(lambda x: x.rolling(200, min_periods=150).mean())
    d["dma20"] = g.close_a.transform(lambda x: x.rolling(20).mean())
    d["r3"] = g.close_a.pct_change(3)
    d["r5"] = g.close_a.pct_change(5)
    d["pos"] = (d.close_a - d.low_a) / (d.high_a - d.low_a).replace(0, np.nan)
    d["volr"] = d.vol / g.vol.transform(lambda x: x.rolling(20, min_periods=15).mean().shift(1))
    d["delr"] = d.deliv / g.deliv.transform(lambda x: x.rolling(20, min_periods=15).mean().shift(1))
    d["hi20"] = g.high_a.transform(lambda x: x.rolling(20).max().shift(1))
    # next-day quantities
    for k in ("open_a", "close_a", "high_a", "low_a"):
        d["n1_" + k] = g[k].shift(-1)
    d["n3_close"] = g.close_a.shift(-3)
    d["gap"] = d.n1_open_a / d.close_a - 1
    d["id"] = d.n1_close_a / d.n1_open_a - 1
    d["d3"] = d.n3_close / d.n1_open_a - 1
    mk = d[d["rank"] <= 500].groupby("day").agg(mkt_r=("r", "median"), mkt_gap=("gap", "median"))
    d = d.merge(mk.reset_index(), on="day", how="left")
    d["rgap"] = d.gap - d.mkt_gap
    return d[(d["rank"] <= 500) & (d.close >= 50)].dropna(subset=["id"])


def signals(d):
    up = d.close_a > d.dma200
    return {
        # mean reversion
        "down >5% today, above 200DMA": (d.r < -0.05) & up,
        "down >8% in 3 days, above 200DMA": (d.r3 < -0.08) & up,
        "down >10% in 5 days": d.r5 < -0.10,
        "closed at day low after -3%": (d.r < -0.03) & (d.pos < 0.1),
        "gap down >2% (rel. to market)": d.rgap < -0.02,
        "gap down >4%": d.gap < -0.04,
        "gap down >2% but above 200DMA": (d.rgap < -0.02) & up,
        # momentum / continuation
        "up >5% today on 2x volume": (d.r > 0.05) & (d.volr > 2),
        "up >5% closing at high": (d.r > 0.05) & (d.pos > 0.9),
        "breakout 20d high on 2x volume": (d.close_a > d.hi20) & (d.volr > 2),
        "gap up >2% (rel. to market)": d.rgap > 0.02,
        "gap up >4%": d.gap > 0.04,
        "delivery 2x usual and up >2%": (d.delr > 2) & (d.r > 0.02),
        "up >10% today": d.r > 0.10,
        "up >10% today, low delivery (<30%)": (d.r > 0.10) & (d.deliv < 30),
        "market down >1.5% today (any stock)": d.mkt_r < -0.015,
        "market down >1.5%, stock down >3%, above 200DMA": (d.mkt_r < -0.015) & (d.r < -0.03) & up,
    }


def main():
    d = features()
    y = d.day.dt.year
    periods = (("21-22", y <= 2022), ("23-24", y.between(2023, 2024)), ("25-26", y >= 2025))
    rows = []
    for name, m in signals(d).items():
        for per, p in periods:
            x = d[m & p]
            rows.append([name, per, len(x), x.day.nunique(),
                         100 * (x.id.mean() - C_ID), 100 * (-x.id.mean() - C_ID),
                         100 * (x.d3.mean() - C_3D), 100 * (-x.d3.mean() - C_3D)])
    r = pd.DataFrame(rows, columns=["signal", "period", "n", "days", "long_id", "short_id", "long_3d", "short_3d"])
    w = r.pivot(index="signal", columns="period")
    w.columns = [f"{a}_{b}" for a, b in w.columns]
    cols = ["n_23-24", "n_25-26", "days_25-26"] + [f"{k}_{p}" for k in ("long_id", "short_id", "long_3d", "short_3d")
                                                   for p in ("21-22", "23-24", "25-26")]
    pd.set_option("display.width", 250)
    print("Average net return per trade, % (intraday = next open->close; 3d = next open -> 3rd close)")
    print(w[cols].round(2).to_string())


if __name__ == "__main__":
    main()
