"""How does t.me/stoxchart pick its stocks? Compare each call with every other liquid NSE stock that day.

For each call, features are measured with data up to the close BEFORE the call day (no look-ahead),
plus "move at call" = called price / previous close - 1 (known when the post went out).
Each feature is shown as the stock's value and its percentile among all liquid stocks
(20-day mean turnover >= Rs 5 cr) on that day: 90 means higher than 90% of the market.

Needs about a year of bhavcopy in screener/cache (for the 52-week high and 200-DMA).
Usage: python3 papertrade/analyze_calls.py
"""
import glob, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "screener", "cache")
MIN_TV = 5e7  # Rs 5 crore a day


def load():
    fr = []
    for f in sorted(glob.glob(os.path.join(CACHE, "*.csv"))):
        x = pd.read_csv(f, skipinitialspace=True)
        x.columns = [c.strip() for c in x.columns]
        x = x[x.SERIES.str.strip().isin(["EQ", "BE"])]
        fr.append(x[["SYMBOL", "DATE1", "PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE",
                     "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]])
    d = pd.concat(fr)
    d.columns = ["sym", "day", "prev_close", "open", "high", "low", "close", "vol", "tv", "deliv"]
    d["sym"] = d.sym.str.strip()
    d["day"] = pd.to_datetime(d.day.str.strip(), format="%d-%b-%Y")
    for c in d.columns[2:]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["tv"] *= 1e5
    d = d.drop_duplicates(["sym", "day"]).sort_values(["sym", "day"]).reset_index(drop=True)

    g = d.groupby("sym")
    # Daily return from NSE's prev_close (already adjusted on ex-dates), chained into an adjusted index,
    # so splits/bonuses don't create fake moves.
    d["r"] = d.close / d.prev_close - 1
    d["px"] = g.r.transform(lambda r: (1 + r).cumprod())
    gp = d.groupby("sym").px
    f = pd.DataFrame({"sym": d.sym, "day": d.day})
    # Everything below is known at the previous close (shift 1).
    f["ret_1d"] = g.r.shift(1)
    f["ret_5d"] = gp.transform(lambda s: s.pct_change(5).shift(1))
    f["ret_20d"] = gp.transform(lambda s: s.pct_change(20).shift(1))
    f["ret_60d"] = gp.transform(lambda s: s.pct_change(60).shift(1))
    f["vs_dma20"] = d.px.groupby(d.sym).shift(1) / gp.transform(lambda s: s.rolling(20).mean().shift(1)) - 1
    f["vs_dma50"] = d.px.groupby(d.sym).shift(1) / gp.transform(lambda s: s.rolling(50).mean().shift(1)) - 1
    f["vs_dma200"] = d.px.groupby(d.sym).shift(1) / gp.transform(lambda s: s.rolling(200, min_periods=150).mean().shift(1)) - 1
    hi_adj = d.high / d.close * d.px
    f["from_52w_high"] = d.px.groupby(d.sym).shift(1) / hi_adj.groupby(d.sym).transform(
        lambda s: s.rolling(250, min_periods=150).max().shift(1)) - 1
    f["vol_ratio_1d"] = g.vol.shift(1) / g.vol.transform(lambda s: s.rolling(20).mean().shift(2))
    f["deliv_pct_1d"] = g.deliv.shift(1)
    f["tv20"] = g.tv.transform(lambda s: s.rolling(20).mean().shift(1))
    f["atr_pct"] = ((d.high - d.low) / d.prev_close).groupby(d.sym).transform(lambda s: s.rolling(14).mean().shift(1))
    f["prev_close"] = d.prev_close
    f["open"] = d.open
    f["high"] = d.high
    f["low"] = d.low
    f["close"] = d.close
    f["day_ret"] = d.r
    f["rank_tv"] = f.groupby("day").tv20.rank(ascending=False)
    return f


FEATS = ["move_at_call", "ret_1d", "ret_5d", "ret_20d", "ret_60d", "vs_dma20", "vs_dma50", "vs_dma200",
         "from_52w_high", "vol_ratio_1d", "deliv_pct_1d", "atr_pct", "tv20"]


def main():
    f = load()
    calls = pd.read_csv(os.path.join(HERE, "calls.csv"))
    trades = pd.read_csv(os.path.join(HERE, "trades_strict.csv"))[["post_id", "status", "ret_pct"]]
    rows = []
    for c in calls.itertuples():
        ist = pd.Timestamp(c.posted_utc) + pd.Timedelta(hours=5, minutes=30)
        day = ist.normalize() + (pd.Timedelta(days=1) if ist.hour * 60 + ist.minute >= 930 else pd.Timedelta(0))
        today = f[(f.day >= day)]
        if today.empty:
            continue
        day = today.day.min()
        u = f[(f.day == day) & (f.tv20 >= MIN_TV)].copy()
        s = f[(f.day == day) & (f.sym == c.symbol)]
        if s.empty:
            continue
        s = s.iloc[0].copy()
        s["move_at_call"] = c.price / s.prev_close - 1
        u["move_at_call"] = u.day_ret  # market reference: full-day move (call-time move unknown for others)
        r = {"post_id": c.post_id, "symbol": c.symbol, "day": day.date(), "hour": ist.hour, "liquid": s.tv20 >= MIN_TV,
             "rank_tv": s.rank_tv, "call_vs_day_high": c.price / s.high - 1, "tgt_pct": c.t1 / c.price - 1}
        for k in FEATS:
            r[k] = s[k]
            col = u[k].dropna()
            r[k + "_pctl"] = 100 * (col < s[k]).mean() if len(col) and pd.notna(s[k]) else np.nan
        rows.append(r)
    a = pd.DataFrame(rows).merge(trades, on="post_id", how="left")
    a.to_csv(os.path.join(HERE, "call_features.csv"), index=False)

    pd.set_option("display.width", 220, "display.max_columns", 50)
    print(f"{len(a)} calls with price history. Liquid (>= Rs 5 cr/day): {a.liquid.mean():.0%}. "
          f"Median turnover rank {a.rank_tv.median():.0f} of ~{int((f.tv20 >= MIN_TV).groupby(f.day).sum().median())} liquid stocks")
    print("\nFeature at the call: median value, median market percentile, share of calls above market median")
    out = []
    for k in FEATS:
        v = a[k].dropna()
        p = a[k + "_pctl"].dropna()
        out.append([k, v.median(), p.median(), (p > 50).mean(), v.quantile(.25), v.quantile(.75)])
    print(pd.DataFrame(out, columns=["feature", "median", "median_pctl", "share>mkt_median", "q25", "q75"]).round(3).to_string(index=False))

    print("\nWhere is the called price inside the day's range? (call / day high - 1)")
    print(a.call_vs_day_high.describe().round(3).to_string())
    print(f"Called price below the day's high: {(a.call_vs_day_high < 0).mean():.0%}")

    print("\nSetup buckets")
    b = pd.DataFrame({
        "near 52w high (within 5%)": a.from_52w_high >= -0.05,
        "above 50-DMA": a.vs_dma50 > 0,
        "above 200-DMA": a.vs_dma200 > 0,
        "up on the day at call": a.move_at_call > 0,
        "up >1% at call": a.move_at_call > 0.01,
        "volume surge prev day (>1.5x)": a.vol_ratio_1d > 1.5,
        "pullback (5d ret < 0) in uptrend (>50DMA)": (a.ret_5d < 0) & (a.vs_dma50 > 0),
    })
    print(b.mean().round(2).to_string())

    d = a.dropna(subset=["ret_pct"])
    print(f"\nOutcome by setup (strict book, {len(d)} closed trades): avg return % and count")
    for col in b:
        m = b.loc[d.index, col]
        print(f"  {col:45s} yes {d.ret_pct[m].mean():+.2f}% (n={m.sum():2d})   no {d.ret_pct[~m].mean():+.2f}% (n={(~m).sum():2d})")


if __name__ == "__main__":
    main()
