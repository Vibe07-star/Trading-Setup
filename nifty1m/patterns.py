"""Candle-pattern confirmations on NIFTY 1-minute and 5-minute candles, traded with ATM weekly options and a
rupee bracket: book at +Rs 1,000 net, cut at -Rs 1,000 net (after all costs), else exit after MAX_HOLD minutes.

Patterns (bullish version -> buy CE; the mirror image in a downtrend -> buy PE):
  user_GGRG        uptrend; last 4 candles green, green, red, green; the red is smaller than the greens and holds
                   above the first green's open; the last green closes above the 2nd green's close
  user_GRGG        uptrend; green, red, green, green with the same conditions (red in the middle)
  rising_three     uptrend; big green, 1-3 small candles inside its range, then a green closing above its high
  three_soldiers   uptrend; 3 greens, each closing higher, bodies >= 60% of range
  pullback_resume  uptrend; 2-3 reds, then a green closing above the last red's high
  engulfing        uptrend; red then a green whose body engulfs it
  inside_break     uptrend; inside bar, next candle closes above the mother bar's high
  no_trend_GGRG    the user's GGRG pattern without the trend filter (control)
Uptrend: close above EMA20 of that timeframe and EMA20 higher than 3 candles ago (mirror for downtrend).

Option pricing: Black-Scholes, India VIX (previous close), ATM strike, weekly expiry (option_model.py).
Each minute the bracket is checked at the spot high and low (if both levels fall in the same minute, the stop
is assumed first). Costs: Zerodha brokerage, STT, exchange, SEBI, stamp, GST, plus SLIP points a side.

Usage: python3 nifty1m/patterns.py
"""
import os, sys
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load import load
from option_model import bs, weekly_expiry
from walkforward import costs

VIX = os.environ.get("VIX_CSV", "/tmp/claude-0/s/160209672160/scratchpad/vix.csv")
LOT, TARGET, STOP, MAX_HOLD, SLIP = 65, 1000.0, 1000.0, 30, 0.25


def candles(d, tf):
    """Resample each day's 1-minute candles to tf minutes. `end` = minute index of the candle's last minute."""
    if tf == 1:
        c = d[["day", "m", "o", "h", "l", "c"]].copy()
        c["end"] = c.m
        return c.reset_index(drop=True)
    k = d.m // tf
    c = d.groupby([d.day, k]).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), end=("m", "last"))
    c = c.reset_index().rename(columns={"m": "k"})
    return c


def patterns(c):
    g = c.groupby("day", sort=False)
    sh = lambda col, n: g[col].shift(n)
    body = c.c - c.o
    rng = (c.h - c.l).replace(0, np.nan)
    ema = g.c.transform(lambda s: s.ewm(span=20, adjust=False).mean())
    up = (c.c > ema) & (ema > ema.groupby(c.day).shift(3))
    dn = (c.c < ema) & (ema < ema.groupby(c.day).shift(3))
    G = body > 0
    R = body < 0
    b = body.abs()
    out = {}

    def both(bull, bear):
        return np.where(bull, 1, np.where(bear, -1, 0))

    # user pattern: G G R G (indices 3,2,1,0 = oldest..latest)
    def ggrg(sign):
        g3, g2, r1, g0 = [(body * sign).groupby(c.day).shift(i) for i in (3, 2, 1, 0)]
        o3 = sh("o", 3)
        c2 = sh("c", 2)
        cl1 = sh("l", 1) if sign > 0 else sh("h", 1)
        ok = (g3 > 0) & (g2 > 0) & (r1 < 0) & (g0 > 0) & (-r1 < np.minimum(g3, g2))
        ok &= (cl1 > o3) if sign > 0 else (cl1 < o3)
        ok &= (c.c > c2) if sign > 0 else (c.c < c2)
        return ok

    def grgg(sign):
        g3, r2, g1, g0 = [(body * sign).groupby(c.day).shift(i) for i in (3, 2, 1, 0)]
        o3 = sh("o", 3)
        l2 = sh("l", 2) if sign > 0 else sh("h", 2)
        c1 = sh("c", 1)
        ok = (g3 > 0) & (r2 < 0) & (g1 > 0) & (g0 > 0) & (-r2 < g3)
        ok &= (l2 > o3) if sign > 0 else (l2 < o3)
        ok &= (c.c > c1) if sign > 0 else (c.c < c1)
        return ok

    out["user_GGRG"] = both(up & ggrg(1), dn & ggrg(-1))
    out["user_GRGG"] = both(up & grgg(1), dn & grgg(-1))
    out["no_trend_GGRG"] = both(ggrg(1), ggrg(-1))

    # rising / falling three: mother candle k bars ago (k = 2..4), all between inside its range
    bull = pd.Series(False, index=c.index)
    bear = pd.Series(False, index=c.index)
    avgb = b.groupby(c.day).transform(lambda s: s.rolling(20, min_periods=5).mean().shift(1))
    for k in (2, 3, 4):
        mb = (body.groupby(c.day).shift(k))
        mh, ml = sh("h", k), sh("l", k)
        inside = pd.Series(True, index=c.index)
        for j in range(1, k):
            inside &= (sh("h", j) <= mh) & (sh("l", j) >= ml) & (b.groupby(c.day).shift(j) < mb.abs() * 0.6)
        big = mb.abs() > 1.5 * avgb
        bull |= up & big & (mb > 0) & inside & G & (c.c > mh)
        bear |= dn & big & (mb < 0) & inside & R & (c.c < ml)
    out["rising_three"] = both(bull, bear)

    strong = b / rng >= 0.6
    s3 = lambda m: m & m.groupby(c.day).shift(1, fill_value=False) & m.groupby(c.day).shift(2, fill_value=False)
    hh = (c.c > sh("c", 1)) & (sh("c", 1) > sh("c", 2))
    ll = (c.c < sh("c", 1)) & (sh("c", 1) < sh("c", 2))
    out["three_soldiers"] = both(up & s3(G & strong) & hh, dn & s3(R & strong) & ll)

    r1, r2 = R.groupby(c.day).shift(1, fill_value=False), R.groupby(c.day).shift(2, fill_value=False)
    g1, g2 = G.groupby(c.day).shift(1, fill_value=False), G.groupby(c.day).shift(2, fill_value=False)
    out["pullback_resume"] = both(up & r1 & r2 & G & (c.c > sh("h", 1)), dn & g1 & g2 & R & (c.c < sh("l", 1)))
    out["engulfing"] = both(up & r1 & G & (c.c >= sh("o", 1)) & (c.o <= sh("c", 1)),
                            dn & g1 & R & (c.c <= sh("o", 1)) & (c.o >= sh("c", 1)))
    inside1 = (sh("h", 1) <= sh("h", 2)) & (sh("l", 1) >= sh("l", 2))
    out["inside_break"] = both(up & inside1 & (c.c > sh("h", 2)), dn & inside1 & (c.c < sh("l", 2)))
    return out


def bracket(d, c, sig, lots, vix, tf):
    """Trade every signal (one position at a time per pattern) with the +/-Rs 1k bracket."""
    full = d.set_index("ts")
    idx = np.flatnonzero(sig != 0)
    rows = []
    busy = pd.Timestamp(0)
    qty = lots * LOT
    for i in idx:
        day, end = c.day.iat[i], int(c.end.iat[i])
        if end < 15 or end > 345:  # 09:30 - 15:00 entries
            continue
        ts = day + pd.Timedelta(minutes=9 * 60 + 15 + end)
        if ts <= busy:
            continue
        S0 = c.c.iat[i]
        call = sig[i] > 0
        v = vix.asof(day - pd.Timedelta(days=1)) / 100
        exp = weekly_expiry(ts)
        K = round(S0 / 50) * 50
        T0 = (exp - ts).total_seconds() / (365 * 86400)
        P0 = float(bs(S0, K, T0, v, call)) + SLIP
        fee = costs(qty * P0, qty * P0, day)
        up_pts = (TARGET + fee) / qty      # option gain needed for +1k net
        dn_pts = (STOP - fee) / qty        # option loss that means -1k net
        stop_end = min(ts + pd.Timedelta(minutes=MAX_HOLD), day + pd.Timedelta(hours=15, minutes=20))
        p = full.loc[ts + pd.Timedelta(minutes=1):stop_end]
        if p.empty:
            continue
        T = ((exp - p.index).total_seconds() / (365 * 86400)).values
        best = bs(p.h.values if call else p.l.values, K, T, v, call) - SLIP
        worst = bs(p.l.values if call else p.h.values, K, T, v, call) - SLIP
        close = bs(p.c.values, K, T, v, call) - SLIP
        hit_dn = np.flatnonzero(worst <= P0 - dn_pts)
        hit_up = np.flatnonzero(best >= P0 + up_pts)
        a = hit_dn[0] if len(hit_dn) else 10 ** 9
        bb = hit_up[0] if len(hit_up) else 10 ** 9
        if a <= bb and a < 10 ** 9:
            k, pnl, why = a, -STOP, "stop"
        elif bb < 10 ** 9:
            k, pnl, why = bb, TARGET, "target"
        else:
            k = len(p) - 1
            pnl = qty * (close[k] - P0) - costs(qty * P0, qty * max(close[k], 0), day)
            why = "time"
        busy = p.index[k]
        rows.append((ts, day, "CE" if call else "PE", P0, why, pnl, k + 1))
    return pd.DataFrame(rows, columns=["ts", "day", "opt", "entry", "exit", "pnl", "mins"])


def summary(t, days, label):
    if t.empty:
        return dict(setup=label, trades=0)
    dly = t.groupby("day").pnl.sum().reindex(days, fill_value=0)
    eq = dly.cumsum()
    y = t.groupby(t.day.dt.year).pnl.sum()
    return dict(setup=label, trades=len(t), per_day=round(len(t) / len(days), 2),
                target_pct=round(100 * (t.exit == "target").mean()), stop_pct=round(100 * (t.exit == "stop").mean()),
                avg_trade=round(t.pnl.mean()), avg_day=round(dly.mean()), max_dd=round((eq - eq.cummax()).min()),
                losing_years=int((y < 0).sum()), y2025=round(y.get(2025, 0)), y2026=round(y.get(2026, 0)))


def main():
    d = load()
    d = d[d.ts >= "2021-01-01"].reset_index(drop=True)
    vix = pd.read_csv(VIX, index_col=0, parse_dates=True).vix
    days = pd.DatetimeIndex(sorted(d.day.unique()))
    rows = []
    for tf in (1, 5):
        c = candles(d, tf)
        for name, sig in patterns(c).items():
            for lots in (1, 2, 3):
                t = bracket(d, c, np.asarray(sig), lots, vix, tf)
                rows.append(summary(t, days, f"{tf}m {name} {lots} lot"))
                print(rows[-1], flush=True)
    out = pd.DataFrame(rows)
    out.to_csv("/tmp/claude-0/s/160209672160/scratchpad/patterns_result.csv", index=False)
    pd.set_option("display.width", 220, "display.max_rows", 100)
    print(out.sort_values("avg_trade", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
