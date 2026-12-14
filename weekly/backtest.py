"""Backtest weekly-explosive-move setups on Rs 50,000, reporting P&L per calendar week.

Each setup is a filter on the close of day t plus a score to rank candidates. Trades are bought at the open
of t+1, with up to SLOTS positions of equal size (capital / SLOTS). Each position exits at:
  stop      open below the stop -> that open; low through the stop -> the stop
  target    open above the target -> that open; high through the target -> the target
            (if one day's range spans both, the stop is assumed to hit first)
  time      close of the 5th session
Costs: 0.25% round trip (Zerodha delivery: STT, stamp, exchange, GST, DP).
Capital compounds: each new position is sized from the current equity.

Usage: python3 weekly/backtest.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel

CAPITAL, COST = 50_000, 0.0025
SPLIT = pd.Timestamp("2025-12-31")  # setups were chosen on data up to here; later weeks are out of sample


def exits(x, tgt, stop, hold=panel.H):
    """Vectorised exit return (before costs) for rows x, given target/stop as fractions."""
    ret = pd.Series(np.nan, index=x.index)
    day = pd.Series(np.nan, index=x.index)
    for i in range(1, hold + 1):
        o, h, l, c = x[f"o{i}"], x[f"h{i}"], x[f"l{i}"], x[f"c{i}"]
        todo = ret.isna()
        for cond, val in ((o <= 1 - stop, o), (l <= 1 - stop, 1 - stop), (o >= 1 + tgt, o), (h >= 1 + tgt, 1 + tgt)):
            hit = todo & cond
            ret[hit] = (val[hit] if isinstance(val, pd.Series) else val) - 1
            day[hit] = i
            todo &= ~hit
        if i == hold:
            ret[todo] = c[todo] - 1
            day[todo] = i
    return ret, day


def run(d, name, mask, score, tgt, stop, slots=2, hold=panel.H, verbose=False):
    cand = d[mask & d.o1.notna()].copy()
    cand["ret"], cand["xday"] = exits(cand, tgt, stop, hold)
    cand = cand.dropna(subset=["ret"])
    cand["score"] = score(cand)
    days = np.sort(d.day.unique())
    di = {x: i for i, x in enumerate(days)}
    cand["i_sig"] = cand.day.map(di)
    by_day = {k: v.sort_values("score", ascending=False) for k, v in cand.groupby("i_sig")}
    equity, open_pos, trades = CAPITAL, [], []
    for i in range(len(days)):
        # close positions whose exit session is reached (entry session = i_sig + 1, exit = i_sig + xday)
        still = []
        for p in open_pos:
            if p["i_exit"] <= i:
                equity += p["size"] * (p["ret"] - COST)
                trades.append({**p, "exit_day": days[min(p["i_exit"], len(days) - 1)]})
            else:
                still.append(p)
        open_pos = still
        if i in by_day:
            held = {p["sym"] for p in open_pos}
            free = slots - len(open_pos)
            for r in by_day[i].itertuples():
                if free <= 0:
                    break
                if r.sym in held:
                    continue
                size = equity / slots
                open_pos.append({"sym": r.sym, "sig_day": days[i], "ret": r.ret, "xday": r.xday, "size": size,
                                 "i_exit": i + int(r.xday)})
                free -= 1
    t = pd.DataFrame(trades)
    if t.empty:
        print(f"{name}: no trades")
        return None
    t["pnl"] = t["size"] * (t.ret - COST)
    t["week"] = pd.to_datetime(t.exit_day).dt.to_period("W-FRI")
    allweeks = pd.period_range(pd.Timestamp(days[0]), pd.Timestamp(days[-1]), freq="W-FRI")
    w = t.groupby("week").pnl.sum().reindex(allweeks, fill_value=0.0)
    out = {}
    for label, sel in (("disc", w.index.end_time <= SPLIT), ("test", w.index.end_time > SPLIT)):
        ww, tt = w[sel], t[(t.week.dt.end_time <= SPLIT) == (label == "disc")]
        eq0 = CAPITAL
        out[label] = dict(weeks=len(ww), trades=len(tt), win=(tt.ret - COST > 0).mean(), avg_trade=(tt.ret - COST).mean(),
                          tgt_hit=(tt.ret >= tgt - 1e-9).mean(), med_week=ww.median(), mean_week=ww.mean(),
                          wk_5k=(ww >= 5000).mean(), wk_loss=(ww < 0).mean(), worst_week=ww.min())
    eq = CAPITAL + w.cumsum()
    dd = (eq / eq.cummax() - 1).min()
    print(f"\n== {name}  (target {tgt:.0%}, stop {stop:.0%}, {slots} slots)")
    for k, v in out.items():
        print(f"  {k}: {v['weeks']} wks, {v['trades']} trades, win {v['win']:.0%}, target hit {v['tgt_hit']:.0%}, "
              f"avg/trade {100 * v['avg_trade']:+.2f}%, mean week Rs {v['mean_week']:+,.0f}, median week Rs {v['med_week']:+,.0f}, "
              f">=5k weeks {v['wk_5k']:.0%}, losing weeks {v['wk_loss']:.0%}, worst week Rs {v['worst_week']:+,.0f}")
    print(f"  equity Rs 50,000 -> Rs {eq.iloc[-1]:,.0f}  (max drawdown {dd:.0%})")
    if verbose:
        return t, w
    return out
