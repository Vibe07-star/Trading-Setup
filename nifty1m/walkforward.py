"""Walk-forward backtest: buy NIFTY weekly ATM options on the 1-minute model's most confident signals.

For each test year Y (2021-2026): train the gradient-boosted model (model_scan.py features) on all years < Y,
set the confidence threshold at the top Q quantile of |prediction| on the training years, then trade Y.
  Entry   close of the signal minute; ATM strike (nearest 50); CE if the model says up, PE if down
  Exit    close HOLD minutes later, or 15:20; optional stop if the option falls STOP fraction (checked each minute)
  One position at a time; no entries after 15:05.
  Option prices: Black-Scholes with India VIX (previous close) as volatility, weekly expiry (option_model.py).
  Size: as many lots (65) as Rs 50,000 buys at the entry premium, capped at MAX_LOTS.
  Costs: Rs 20/order brokerage, STT 0.1% of sell premium (0.0625% before Oct 2024), exchange 0.03503%,
         SEBI, stamp 0.003% on buys, GST 18%, plus SLIP option points of slippage per side.

Usage: python3 nifty1m/walkforward.py
"""
import os, sys
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model_scan import build
from option_model import bs, weekly_expiry

VIX = os.environ.get("VIX_CSV", "/tmp/claude-0/s/160209672160/scratchpad/vix.csv")
LOT, CAPITAL, MAX_LOTS = 65, 50_000, 10


def costs(buy_val, sell_val, day):
    stt = (0.001 if day >= pd.Timestamp("2024-10-01") else 0.000625) * sell_val
    txn = 0.0003503 * (buy_val + sell_val)
    sebi = 1e-6 * (buy_val + sell_val)
    brok = 40.0
    return brok + stt + txn + sebi + 0.00003 * buy_val + 0.18 * (brok + txn + sebi)


def predictions(d, X, hold, years):
    out = []
    for y in years:
        tr = (d.ts.dt.year < y) & d[f"f{hold}"].notna()
        te = d.ts.dt.year == y
        mdl = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=31,
                                            min_samples_leaf=500, l2_regularization=1.0, random_state=0)
        mdl.fit(X[tr], d.loc[tr, f"f{hold}"].clip(-60, 60))
        ptr = np.abs(mdl.predict(X[tr]))
        p = pd.Series(mdl.predict(X[te]), index=X[te].index)
        out.append((y, p, ptr))
    return out


def simulate(d, preds, q, hold, stop=None, slip=0.25, vix=None):
    full = d.set_index("ts")
    trades = []
    for y, p, ptr in preds:
        thr = np.quantile(ptr, q)
        sig = p[p.abs() >= thr]
        busy_until = pd.Timestamp(0)
        rows = d.loc[sig.index, ["ts", "day", "c", "m"]]
        for i, (ts, day, S0, m) in rows.iterrows():
            if ts <= busy_until or m > 350:
                continue
            v = vix.asof(day - pd.Timedelta(days=1)) / 100
            exp = weekly_expiry(ts)
            K = round(S0 / 50) * 50
            call = sig[i] > 0
            T0 = (exp - ts).total_seconds() / (365 * 86400)
            P0 = float(bs(S0, K, T0, v, call)) + slip
            lots = min(MAX_LOTS, int(CAPITAL // (P0 * LOT)))
            if lots < 1:
                continue
            end = min(ts + pd.Timedelta(minutes=hold), day + pd.Timedelta(hours=15, minutes=20))
            path = full.c.loc[ts + pd.Timedelta(minutes=1):end]
            if path.empty:
                continue
            T = ((exp - path.index).total_seconds() / (365 * 86400)).values
            P = bs(path.values, K, T, v, call)
            k = len(P) - 1
            if stop:
                hit = np.flatnonzero(P <= (P0 - slip) * (1 - stop))
                if len(hit):
                    k = hit[0]
            P1 = float(P[k]) - slip
            qty = lots * LOT
            pnl = qty * (P1 - P0) - costs(qty * P0, qty * max(P1, 0), day)
            trades.append((ts, day, "CE" if call else "PE", K, lots, P0, P1, pnl))
            busy_until = path.index[k]
    return pd.DataFrame(trades, columns=["ts", "day", "opt", "strike", "lots", "entry", "exit", "pnl"])


def report(t, all_days, label):
    daily = t.groupby("day").pnl.sum().reindex(all_days, fill_value=0)
    eq = daily.cumsum()
    traded = daily[daily.index.isin(t.day)]
    print(f"{label}: {len(t)} trades, {len(t) / len(all_days):.1f}/day, win {(t.pnl > 0).mean():.0%}, "
          f"avg Rs {t.pnl.mean():+,.0f}/trade | per day avg Rs {daily.mean():+,.0f}, "
          f"days >= Rs 1k {(daily >= 1000).mean():.0%}, losing days {(daily < 0).mean():.0%}, "
          f"worst day Rs {daily.min():,.0f}, max DD Rs {(eq - eq.cummax()).min():,.0f}")
    print("   by year Rs: " + "  ".join(f"{y}: {v:+,.0f}" for y, v in daily.groupby(daily.index.year).sum().items()))


def main():
    d, X = build()
    vix = pd.read_csv(VIX, index_col=0, parse_dates=True).vix
    years = range(2021, 2027)
    all_days = pd.DatetimeIndex(sorted(d[d.ts.dt.year >= 2021].day.unique()))
    for hold in (5, 10):
        preds = predictions(d, X, hold, years)
        for q in (0.99, 0.995, 0.999):
            t = simulate(d, preds, q, hold, vix=vix)
            report(t, all_days, f"hold {hold}m, top {100 * (1 - q):.1f}%")
            t.to_csv(f"/tmp/claude-0/s/160209672160/scratchpad/wf_h{hold}_q{q}.csv", index=False)


if __name__ == "__main__":
    main()
