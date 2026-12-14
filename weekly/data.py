"""Daily NSE panel (EQ + BE series) from compact history pickles and the screener's bhavcopy cache,
plus a weekly table with features known at Friday's close and next week's outcome.

Prices are chained from NSE's PREV_CLOSE (adjusted on ex-dates), so splits and bonuses don't create
fake returns: `px` is an adjusted price index, and o/h/l/c are scaled onto it.
"""
import glob, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST = os.environ.get("HIST_DIR", "/tmp/claude-0/s/160209672160/scratchpad/hist")
CACHE = os.path.join(ROOT, "screener", "cache")
PANEL = os.environ.get("PANEL_PKL", "/tmp/claude-0/s/160209672160/scratchpad/daily_panel.pkl")
COLS = ["SYMBOL", "SERIES", "DATE1", "PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE",
        "AVG_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]


def daily(refresh=False):
    if os.path.exists(PANEL) and not refresh:
        return pd.read_pickle(PANEL)
    fr = [pd.read_pickle(f) for f in sorted(glob.glob(os.path.join(HIST, "*.pkl")))]
    for f in sorted(glob.glob(os.path.join(CACHE, "*.csv"))):
        x = pd.read_csv(f, skipinitialspace=True)
        x.columns = [c.strip() for c in x.columns]
        fr.append(x[x.SERIES.str.strip().isin(["EQ", "BE"])][COLS])
    d = pd.concat(fr, ignore_index=True)
    d.columns = ["sym", "series", "day", "prev_close", "open", "high", "low", "close", "vwap", "vol", "tv", "deliv"]
    d["sym"] = d.sym.str.strip()
    d["series"] = d.series.str.strip()
    d["day"] = pd.to_datetime(d.day.astype(str).str.strip(), format="%d-%b-%Y")
    for c in ["prev_close", "open", "high", "low", "close", "vwap", "vol", "tv", "deliv"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["tv"] *= 1e5
    d = d.dropna(subset=["open", "close", "prev_close"])
    d = d[(d.open > 0) & (d.prev_close > 0)]
    # A symbol can switch EQ <-> BE; keep one row per symbol-day.
    d = d.sort_values(["sym", "day", "series"]).drop_duplicates(["sym", "day"], keep="last")
    d = d.sort_values(["sym", "day"]).reset_index(drop=True)
    d["r"] = d.close / d.prev_close - 1
    # Gaps in a symbol's history (suspension, delisting) would make the chain wrong; tolerate them.
    d["px"] = d.groupby("sym").r.transform(lambda r: (1 + r.clip(-0.9, 5)).cumprod())
    k = d.px / d.close
    for c in ["open", "high", "low", "close"]:
        d[c + "_a"] = d[c] * k
    d.to_pickle(PANEL)
    return d


def weekly(d=None):
    """One row per symbol-week. Features at the week's last close; outcome = next week."""
    d = daily() if d is None else d
    d = d.copy()
    d["wk"] = d.day.dt.to_period("W-FRI")
    g = d.groupby(["sym", "wk"], sort=True)
    w = g.agg(o=("open_a", "first"), h=("high_a", "max"), l=("low_a", "min"), c=("close_a", "last"),
              vol=("vol", "sum"), tv=("tv", "sum"), deliv=("deliv", "mean"), n=("day", "size"),
              last_day=("day", "last"), raw_close=("close", "last"), series=("series", "last")).reset_index()
    w = w.sort_values(["sym", "wk"]).reset_index(drop=True)
    s = w.groupby("sym")

    # ---- daily-derived features as of the week's last day
    dd = d.sort_values(["sym", "day"])
    gd = dd.groupby("sym")
    tr = (dd.high_a - dd.low_a) / dd.close_a.groupby(dd.sym).shift(1)
    dd["atr20"] = tr.groupby(dd.sym).transform(lambda x: x.rolling(20, min_periods=15).mean())
    dd["atr5"] = tr.groupby(dd.sym).transform(lambda x: x.rolling(5).mean())
    dd["atr60"] = tr.groupby(dd.sym).transform(lambda x: x.rolling(60, min_periods=40).mean())
    dd["hi250"] = gd.high_a.transform(lambda x: x.rolling(250, min_periods=120).max())
    dd["hi60"] = gd.high_a.transform(lambda x: x.rolling(60, min_periods=40).max())
    dd["dma50"] = gd.close_a.transform(lambda x: x.rolling(50, min_periods=40).mean())
    dd["dma200"] = gd.close_a.transform(lambda x: x.rolling(200, min_periods=150).mean())
    dd["tv20"] = gd.tv.transform(lambda x: x.rolling(20, min_periods=15).mean())
    dd["up_days10"] = (dd.r > 0).astype(float).groupby(dd.sym).transform(lambda x: x.rolling(10).sum())
    last = dd.groupby(["sym", dd.day.dt.to_period("W-FRI")]).last()[
        ["atr20", "atr5", "atr60", "hi250", "hi60", "dma50", "dma200", "tv20", "up_days10", "r"]]
    last.index.names = ["sym", "wk"]
    w = w.merge(last.reset_index().rename(columns={"r": "r_lastday"}), on=["sym", "wk"], how="left")

    w["r1w"] = s.c.pct_change(1)
    w["r4w"] = s.c.pct_change(4)
    w["r13w"] = s.c.pct_change(13)
    w["r26w"] = s.c.pct_change(26)
    w["from_hi250"] = w.c / w.hi250 - 1
    w["from_hi60"] = w.c / w.hi60 - 1
    w["new_hi250"] = (w.h >= w.hi250 * 0.999).astype(int)
    w["pos_in_week"] = (w.c - w.l) / (w.h - w.l).replace(0, np.nan)
    w["vol_ratio"] = w.vol / s.vol.transform(lambda x: x.rolling(10, min_periods=6).mean().shift(1))
    w["deliv_ratio"] = w.deliv / s.deliv.transform(lambda x: x.rolling(10, min_periods=6).mean().shift(1))
    w["vs_dma50"] = w.c / w.dma50 - 1
    w["vs_dma200"] = w.c / w.dma200 - 1
    w["squeeze"] = w.atr5 / w.atr60
    w["range_w"] = (w.h - w.l) / w.o
    w["wk_range_vs_atr"] = w.range_w / (5 * w.atr20)

    # ---- market context (cross-section of liquid stocks)
    liq = (w.tv20 >= 5e7) & (w.raw_close >= 50)
    mk = w[liq].groupby("wk").agg(mkt_r1w=("r1w", "median"), mkt_r4w=("r4w", "median"),
                                  breadth50=("vs_dma50", lambda x: (x > 0).mean()))
    w = w.merge(mk.reset_index(), on="wk", how="left")
    w["rs1w"] = w.r1w - w.mkt_r1w
    w["rs4w"] = w.r4w - w.mkt_r4w
    w["rank_tv"] = w.groupby("wk").tv20.rank(ascending=False)

    # ---- next week's outcome (Monday open -> Friday close) and path
    for c in ["o", "h", "l", "c", "n", "wk"]:
        w["nx_" + c] = s[c].shift(-1)
    ok = (w.nx_wk == w.wk + 1)
    for c in ["nx_o", "nx_h", "nx_l", "nx_c"]:
        w.loc[~ok, c] = np.nan
    w["fwd"] = w.nx_c / w.nx_o - 1
    w["fwd_max"] = w.nx_h / w.nx_o - 1
    w["fwd_min"] = w.nx_l / w.nx_o - 1
    w["gap_next"] = w.nx_o / w.c - 1
    w["liquid"] = liq
    return w


if __name__ == "__main__":
    d = daily(refresh=True)
    print(d.day.min().date(), d.day.max().date(), d.day.nunique(), "days", d.sym.nunique(), "symbols")
