"""Daily NSE panel (EQ series) with signal features known at the close of day t and forward outcomes
for a trade bought at the open of t+1 and held up to 5 sessions.

Prices are chained from NSE's own prev_close (adjusted on ex-dates), so splits and bonuses don't show up as moves.
"""
import glob, os, pickle
import numpy as np, pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "screener", "cache")
PKL = os.path.join(os.environ.get("TMPDIR", "/tmp"), "weekly_panel.pkl")
H = 5  # holding window in sessions


def raw():
    files = sorted(glob.glob(os.path.join(CACHE, "*.csv")))
    if os.path.exists(PKL) and os.path.getmtime(PKL) > max(map(os.path.getmtime, files)):
        return pickle.load(open(PKL, "rb"))
    fr = []
    for f in files:
        x = pd.read_csv(f, skipinitialspace=True)
        x.columns = [c.strip() for c in x.columns]
        x = x[x.SERIES.str.strip() == "EQ"]
        fr.append(x[["SYMBOL", "DATE1", "PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE",
                     "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]])
    d = pd.concat(fr)
    d.columns = ["sym", "day", "pc", "o", "h", "l", "c", "vol", "tv", "deliv"]
    d["sym"] = d.sym.str.strip()
    d["day"] = pd.to_datetime(d.day.str.strip(), format="%d-%b-%Y")
    for k in d.columns[2:]:
        d[k] = pd.to_numeric(d[k], errors="coerce")
    d["tv"] *= 1e5
    d = d.dropna(subset=["pc", "o", "h", "l", "c"])
    d = d[(d.pc > 0) & (d.o > 0)].drop_duplicates(["sym", "day"]).sort_values(["sym", "day"]).reset_index(drop=True)
    pickle.dump(d, open(PKL, "wb"))
    return d


def build():
    d = raw()
    g = d.groupby("sym", sort=False)
    d["r1"] = d.c / d.pc - 1
    # adjusted price index and OHLC scaled onto it
    d["px"] = g.r1.transform(lambda r: (1 + r).cumprod())
    k = d.px / d.c
    d["ah"], d["al"], d["ao"] = d.h * k, d.l * k, d.o * k
    g = d.groupby("sym", sort=False)
    roll = lambda col, n, fn, s=0: g[col].transform(lambda x: getattr(x.shift(s).rolling(n, min_periods=int(n * .8)), fn)())

    d["r5"] = g.px.pct_change(5)
    d["r20"] = g.px.pct_change(20)
    d["r60"] = g.px.pct_change(60)
    d["vr"] = d.vol / roll("vol", 20, "mean", 1)                 # today's volume vs prior 20-day average
    d["vr5"] = roll("vol", 5, "mean") / roll("vol", 50, "mean", 5)  # last week's volume vs prior 50 days
    d["tv20"] = roll("tv", 20, "mean")
    d["rng"] = (d.ah - d.al) / g.px.shift(1)
    d["atr5"] = roll("rng", 5, "mean")
    d["atr20"] = roll("rng", 20, "mean")
    d["squeeze"] = d.atr5.groupby(d.sym).shift(1) / d.atr20.groupby(d.sym).shift(1)  # contraction before today
    d["hi20"] = d.px / roll("ah", 20, "max", 1) - 1               # > 0: closed above the prior 20-day high
    d["hi250"] = d.px / roll("ah", 250, "max", 1) - 1
    d["lo250"] = d.px / roll("al", 250, "min", 1) - 1
    d["cpos"] = ((d.c - d.l) / (d.h - d.l)).where(d.h > d.l, 1.0)  # close position in the day's range
    d["dma50"] = d.px / roll("px", 50, "mean") - 1
    d["dma200"] = d.px / g.px.transform(lambda x: x.rolling(200, min_periods=150).mean()) - 1
    d["deliv5"] = roll("deliv", 5, "mean")

    # forward: buy at next open, hold up to H sessions
    e = g.ao.shift(-1)
    fh = pd.concat([g.ah.shift(-i) for i in range(1, H + 1)], axis=1)
    fl = pd.concat([g.al.shift(-i) for i in range(1, H + 1)], axis=1)
    d["entry_open"] = g.o.shift(-1)
    d["gap_next"] = e / d.px - 1
    d["fmax"] = fh.max(axis=1, skipna=False) / e - 1
    d["fmin"] = fl.min(axis=1, skipna=False) / e - 1
    d["fret"] = g.px.shift(-H) / e - 1
    for i in range(1, H + 1):  # per-day path for exit simulation
        d[f"o{i}"], d[f"h{i}"], d[f"l{i}"], d[f"c{i}"] = (g.ao.shift(-i) / e, g.ah.shift(-i) / e,
                                                          g.al.shift(-i) / e, g.px.shift(-i) / e)
    return d


if __name__ == "__main__":
    d = build()
    print(d.day.min().date(), d.day.max().date(), d.day.nunique(), "days", d.sym.nunique(), "symbols")
