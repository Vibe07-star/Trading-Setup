"""Can a plain momentum screen reproduce the t.me/stoxchart calls?

The profile from analyze_calls.py: liquid large/midcaps, above the 20- and 50-DMA, up over 5 and 20 days,
5-25% below the 52-week high, calm (low daily range), called after the stock is up about 1.5-2% on the day,
target about 2%. This turns that profile into a rule and trades every stock that matches,
with the same exits as the strict paper book:

  Universe   top 300 NSE stocks by 20-day mean turnover
  Setup      (at previous close) close > 20-DMA and > 50-DMA, 5d return > 2%, 20d return > 3%,
             5-25% below 52-week high, 14-day average range < 4%
  Entry      buy at prev_close x 1.015 when the stock trades through it (open below, high above)
  Exit       target +2% (entry day only if it closes above), stop -3%, else close of 3rd session
  Costs      0.25% round trip

Compared with: the same entry/exit on every top-300 stock (no setup filter), and the channel's own calls.
Usage: python3 papertrade/replicate_screen.py
"""
import os, sys
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_calls as ac

HERE = os.path.dirname(os.path.abspath(__file__))
TOP, TRIG, TGT, SL, HOLD, COST = 300, 0.015, 0.02, 0.03, 3, 0.0025


def run(f, mask):
    """Simulate every (sym, day) in mask; return one row per trade."""
    f = f.sort_values(["sym", "day"]).reset_index(drop=True)
    g = f.groupby("sym")
    nxt = {(k, i): g[k].shift(-i) for i in (1, 2) for k in ("open", "high", "low", "close")}
    entry = f.prev_close * (1 + TRIG)
    ok = mask & (f.open < entry) & (f.high >= entry) & nxt[("close", 2)].notna()
    rows = []
    for i in np.flatnonzero(ok.values):
        e = entry.iat[i]
        tgt, sl = e * (1 + TGT), e * (1 - SL)
        ex = None
        if f.close.iat[i] >= tgt:
            ex = tgt
        elif f.close.iat[i] <= sl:
            ex = f.close.iat[i]
        for k in (1, 2):
            if ex is not None:
                break
            o, h, l = nxt[("open", k)].iat[i], nxt[("high", k)].iat[i], nxt[("low", k)].iat[i]
            if o <= sl:
                ex = o
            elif l <= sl:
                ex = sl
            elif o >= tgt:
                ex = o
            elif h >= tgt:
                ex = tgt
        if ex is None:
            ex = nxt[("close", 2)].iat[i]
        rows.append((f.sym.iat[i], f.day.iat[i], e, ex / e - 1 - COST))
    return pd.DataFrame(rows, columns=["sym", "day", "entry", "ret"])


def stats(t, label):
    if t.empty:
        print(f"{label:48s} no trades")
        return
    days = t.day.nunique()
    print(f"{label:48s} trades {len(t):5d}  per day {len(t) / days:4.1f}  win {(t.ret > 0).mean():.0%}  "
          f"avg {100 * t.ret.mean():+.2f}%  median {100 * t.ret.median():+.2f}%")


def main():
    f = ac.load().sort_values(["sym", "day"]).reset_index(drop=True)
    liquid = f.rank_tv <= TOP
    setup = (liquid & (f.vs_dma20 > 0) & (f.vs_dma50 > 0) & (f.ret_5d > 0.02) & (f.ret_20d > 0.03)
             & f.from_52w_high.between(-0.25, -0.05) & (f.atr_pct < 0.04))
    allt = run(f, liquid)
    scr = run(f, setup)

    start, end = pd.Timestamp("2026-10-14"), pd.Timestamp("2026-12-11")
    win = lambda t: t[(t.day >= start) & (t.day <= end)]
    warm = f.day.min() + pd.Timedelta(days=380)  # 52w high and 200-DMA need about a year of history
    print(f"Prices {f.day.min().date()} to {f.day.max().date()}\n")
    print("Same period as the channel calls (14 Oct - 11 Dec 2026):")
    stats(win(allt), "  any top-300 stock that rises 1.5% intraday")
    stats(win(scr), "  + channel-style setup filter")
    ch = pd.read_csv(os.path.join(HERE, "trades_strict.csv"))
    ch = ch[ch.status.isin(["TARGET", "STOP", "TIME"])]
    print(f"{'  channel calls (strict book)':48s} trades {len(ch):5d}  per day  ~1.7  win {(ch.ret_pct > 0).mean():.0%}  "
          f"avg {ch.ret_pct.mean():+.2f}%  median {ch.ret_pct.median():+.2f}%")
    print("\nWhole history with enough look-back (filter needs ~150 sessions):")
    early = scr.day.min()
    stats(allt[allt.day >= early], "  any top-300 stock that rises 1.5% intraday")
    stats(scr, "  + channel-style setup filter")
    print("\nBy month (setup filter):")
    s = scr.assign(m=scr.day.dt.to_period("M")).groupby("m").ret.agg(["count", "mean"])
    s["mean"] = (100 * s["mean"]).round(2)
    print(s.to_string())

    # How many of the channel's calls would the screen have flagged on the call day?
    a = pd.read_csv(os.path.join(HERE, "call_features.csv"))
    a["day"] = pd.to_datetime(a.day)
    flagged = f.loc[setup, ["sym", "day"]].assign(flag=True)
    a = a.merge(flagged, left_on=["symbol", "day"], right_on=["sym", "day"], how="left")
    print(f"\nChannel calls that pass the setup filter on the call day: {a.flag.fillna(False).mean():.0%} ({int(a.flag.sum())}/{len(a)})")
    print(f"Channel calls in the top-300 by turnover: {(a.rank_tv <= TOP).mean():.0%}")


if __name__ == "__main__" and "--control" not in sys.argv:
    main()


def matched_control(match_vol=False):
    """For each call: every liquid stock that, on the same day, traded up through the same % move as the
    called price, bought at that level with the call's own target %, stop % (3% if none) and horizon.
    If the channel's picks beat these, its stock selection adds something beyond 'buy what is up X% today'."""
    f = ac.load().sort_values(["sym", "day"]).reset_index(drop=True)
    g = f.groupby("sym")
    for k in ("open", "high", "low", "close"):
        for i in range(1, 11):
            f[f"{k}{i}"] = g[k].shift(-i)
    calls = pd.read_csv(os.path.join(HERE, "calls.csv"))
    feats = pd.read_csv(os.path.join(HERE, "call_features.csv"))
    feats["day"] = pd.to_datetime(feats.day)
    calls = calls.merge(feats[["post_id", "day", "move_at_call"]], on="post_id")

    def sim(rows, move, tp, sp, hold):
        e = rows.prev_close * (1 + move)
        tgt, sl = e * (1 + tp), e * (1 - sp)
        ex = pd.Series(np.nan, index=rows.index)
        ex[rows.close >= tgt] = tgt
        ex[ex.isna() & (rows.close <= sl)] = rows.close
        for k in range(1, hold):
            o, h, l = rows[f"open{k}"], rows[f"high{k}"], rows[f"low{k}"]
            todo = ex.isna() & o.notna()
            for cond, val in ((o <= sl, o), (l <= sl, sl), (o >= tgt, o), (h >= tgt, tgt)):
                hit = todo & cond
                ex[hit] = val[hit] if hasattr(val, "__getitem__") else val
                todo &= ~hit
        last = rows[f"close{hold - 1}"] if hold > 1 else rows.close
        ex = ex.fillna(last)
        return ex / e - 1 - COST

    out = []
    for c in calls.itertuples():
        hold = int(min(c.horizon_days, 10))
        tp = c.t1 / c.price - 1
        sp = 1 - c.sl / c.price if pd.notna(c.sl) else SL
        day = f[f.day == c.day]
        e = day.prev_close * (1 + c.move_at_call)
        pool = day[(day.tv20 >= ac.MIN_TV) & (day.low <= e) & (day.high >= e)]
        if match_vol:  # controls as calm and as liquid as the pick
            me = day[day.sym == c.symbol]
            if me.empty:
                continue
            a, t = me.atr_pct.iat[0], me.tv20.iat[0]
            pool = pool[(pool.sym == c.symbol) | (pool.atr_pct.between(0.75 * a, 1.25 * a) & pool.tv20.between(t / 3, t * 3))]
        if hold > 1 and pool[f"close{hold - 1}"].isna().all():
            continue
        r = sim(pool, c.move_at_call, tp, sp, hold).dropna()
        own = r[pool.loc[r.index, "sym"] == c.symbol]
        ctrl = r[pool.loc[r.index, "sym"] != c.symbol]
        if own.empty or ctrl.empty:
            continue
        out.append((c.post_id, c.symbol, own.iat[0], ctrl.mean(), (ctrl < own.iat[0]).mean(), len(ctrl)))
    o = pd.DataFrame(out, columns=["post_id", "symbol", "call_ret", "control_ret", "beat_share", "n_control"])
    print("\nMatched control: same day, same % move at entry, same target/stop/horizon as each call"
          + (", similar volatility (14d range +-25%) and turnover (1/3x-3x)" if match_vol else ""))
    print(f"  calls compared {len(o)}, median control stocks per call {o.n_control.median():.0f}")
    print(f"  channel pick avg {100 * o.call_ret.mean():+.2f}%   control avg {100 * o.control_ret.mean():+.2f}%   "
          f"difference {100 * (o.call_ret - o.control_ret).mean():+.2f}% per trade")
    d = o.call_ret - o.control_ret
    print(f"  t-stat of the difference {d.mean() / d.std() * np.sqrt(len(d)):.2f}; "
          f"pick beat its controls' average in {(d > 0).mean():.0%} of calls; "
          f"average percentile of the pick among its controls {100 * o.beat_share.mean():.0f}")
    o.to_csv(os.path.join(HERE, f"matched_control{'_vol' if match_vol else ''}.csv"), index=False)


if __name__ == "__main__" and "--control" in sys.argv:
    matched_control()
    matched_control(match_vol=True)
