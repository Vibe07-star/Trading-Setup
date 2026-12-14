"""Day-by-day exit simulation for weekly swing trades picked at a Friday close.

Entry  Monday's open (first session of the next week).
Exits  checked each day in order: gap below the stop -> exit at the open; low <= stop -> exit at the stop;
       gap above the target -> exit at the open; high >= target -> exit at the target.
       If the stop and the target are both inside one day's range, the STOP is assumed first.
       Optional trailing stop: after each close, stop = max(stop, close * (1 - trail)).
       Otherwise exit at the close of the last session of the week (or after `hold` sessions).
Costs  0.25% of notional round trip (Zerodha delivery: STT 0.1% x2, stamp, exchange, GST, DP).
"""
import numpy as np, pandas as pd

COST = 0.0025


def next_bars(d, picks, hold=5):
    """For each pick (sym, wk), the first `hold` daily bars after the week ends: arrays of shape (n, hold)."""
    d = d[["sym", "day", "open_a", "high_a", "low_a", "close_a"]]
    days = np.sort(d.day.unique())
    wk_end = picks.wk.dt.end_time.dt.normalize().values
    first = np.searchsorted(days, wk_end, side="right")
    out = {k: np.full((len(picks), hold), np.nan) for k in ("o", "h", "l", "c")}
    idx = d.set_index(["sym", "day"])
    for j in range(hold):
        ok = first + j < len(days)
        dj = np.where(ok, days[np.minimum(first + j, len(days) - 1)], np.datetime64("NaT"))
        key = pd.MultiIndex.from_arrays([picks.sym.values, pd.to_datetime(dj)])
        bar = idx.reindex(key)
        for k, col in zip(("o", "h", "l", "c"), ("open_a", "high_a", "low_a", "close_a")):
            v = bar[col].to_numpy(dtype=float, copy=True)
            v[~ok] = np.nan
            out[k][:, j] = v
    return out


def simulate(bars, stop=0.05, target=None, trail=None, cost=COST):
    """Return per-trade net return (vector) and exit reason."""
    o, h, l, c = bars["o"], bars["h"], bars["l"], bars["c"]
    n, hold = o.shape
    entry = o[:, 0]
    ret = np.full(n, np.nan)
    why = np.array([""] * n, dtype=object)
    st = entry * (1 - stop)
    tg = entry * (1 + target) if target else np.full(n, np.inf)
    open_ = ~np.isnan(entry)
    last_c = np.full(n, np.nan)
    for j in range(hold):
        oj, hj, lj, cj = o[:, j], h[:, j], l[:, j], c[:, j]
        live = open_ & ~np.isnan(oj)
        if j > 0:
            g = live & (oj <= st)
            ret[g], why[g], open_[g] = oj[g] / entry[g] - 1, "stop", False
            live &= ~g
            g = live & (oj >= tg)
            ret[g], why[g], open_[g] = oj[g] / entry[g] - 1, "target", False
            live &= ~g
        g = live & (lj <= st)
        ret[g], why[g], open_[g] = st[g] / entry[g] - 1, "stop", False
        live &= ~g
        g = live & (hj >= tg)
        ret[g], why[g], open_[g] = tg[g] / entry[g] - 1, "target", False
        live &= ~g
        last_c = np.where(live, cj, last_c)
        if trail:
            st = np.where(live, np.maximum(st, cj * (1 - trail)), st)
    g = open_ & ~np.isnan(last_c)
    ret[g], why[g] = last_c[g] / entry[g] - 1, "time"
    return ret - cost, why
