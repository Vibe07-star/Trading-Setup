"""Paper-trade the stock calls posted on the public Telegram channel t.me/stoxchart.

Inputs
  papertrade/calls.csv   one row per call (first post only; reposts ignored), hand-parsed from the channel
  screener/cache/*.csv   NSE sec_bhavdata_full daily files (screener/preopen_screener.py downloads them)

Rules (daily bars only, so intraday order of events is approximated conservatively)
  Entry day   post during market hours (09:15-15:30 IST) -> that day; before the open -> that day;
              after the close -> next session.
  Fill        "at":    the called price if it traded that day, else the day's VWAP (a market buy after the post).
              "above": the trigger price if the high crosses it within 3 sessions, else no trade.
  Stop        the channel's SL if given, else 3% below the fill (most free calls give no SL).
  Target      T1 (whole position booked at the first target).
  Entry day   target counts if high >= T1 (lenient) or only if the close >= T1 (strict: the high may
              have printed before the post); the stop counts only if the close is below it.
  Later days  if both stop and target fall inside the day's range, the stop is assumed first.
  Time exit   close of the horizon-th session (horizon from the post, default 3).
  Costs       0.25% of notional round trip (Zerodha delivery: STT 0.1% x2, stamp, exchange, GST, DP).
  Size        Rs 1,00,000 per call.
Trades still inside their horizon are marked to the last close and reported as OPEN.

Usage: python3 papertrade/papertrade.py            -> prints the book, writes papertrade/trades.csv
"""
import glob, os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "screener", "cache")
NOTIONAL, COST, DEFAULT_SL, TRIGGER_WINDOW = 100_000, 0.0025, 0.03, 3


def load_bars():
    fr = []
    for f in sorted(glob.glob(os.path.join(CACHE, "*.csv"))):
        x = pd.read_csv(f, skipinitialspace=True)
        x.columns = [c.strip() for c in x.columns]
        x = x[x.SERIES.str.strip().isin(["EQ", "BE"])]  # BE = trade-for-trade segment
        fr.append(x[["SYMBOL", "DATE1", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "AVG_PRICE"]])
    d = pd.concat(fr)
    d.columns = ["sym", "day", "open", "high", "low", "close", "vwap"]
    d["sym"] = d.sym.str.strip()
    d["day"] = pd.to_datetime(d.day.str.strip(), format="%d-%b-%Y")
    for c in ["open", "high", "low", "close", "vwap"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d.drop_duplicates(["sym", "day"]).sort_values(["sym", "day"])


def simulate(c, bars, strict=False):
    ist = pd.Timestamp(c.posted_utc) + pd.Timedelta(hours=5, minutes=30)
    b = bars[bars.sym == c.symbol]
    first = ist.normalize() + (pd.Timedelta(days=1) if ist.hour * 60 + ist.minute >= 15 * 60 + 30 else pd.Timedelta(0))
    b = b[b.day >= first].reset_index(drop=True)
    row = dict(post_id=c.post_id, posted_ist=ist.strftime("%Y-%m-%d %H:%M"), symbol=c.symbol, call=c.price, t1=c.t1)
    if b.empty:
        return {**row, "status": "PENDING", "note": "no bar yet after the post"}

    i0 = 0
    if c.entry_type == "above":
        hits = b.index[(b.high >= c.price)][:1]
        if len(hits) == 0 or hits[0] >= TRIGGER_WINDOW:
            st = "OPEN-NOFILL" if len(b) < TRIGGER_WINDOW else "NOFILL"
            return {**row, "status": st, "note": "trigger never crossed"}
        i0, fill = hits[0], c.price
        if b.loc[i0, "open"] > c.price:  # gapped over the trigger: fill at the open
            fill = b.loc[i0, "open"]
    else:
        bar = b.loc[0]
        fill = c.price if bar.low <= c.price <= bar.high else bar.vwap

    sl = c.sl if pd.notna(c.sl) else round(fill * (1 - DEFAULT_SL), 2)
    tgt = c.t1
    horizon = int(c.horizon_days) if pd.notna(c.horizon_days) else 3
    last_i = i0 + horizon - 1
    status, exit_px, exit_day = None, None, None
    for i in range(i0, min(last_i, len(b) - 1) + 1):
        bar = b.loc[i]
        if i == i0:
            # The day's high may have printed before the post. Strict mode only credits the target
            # if the stock also closed above it.
            if fill < tgt <= (bar.close if strict else bar.high):
                status, exit_px = "TARGET", tgt
            elif bar.close <= sl:
                status, exit_px = "STOP", bar.close
        else:
            if bar.open <= sl:
                status, exit_px = "STOP", bar.open
            elif bar.low <= sl:
                status, exit_px = "STOP", sl
            elif bar.open >= tgt:
                status, exit_px = "TARGET", bar.open
            elif bar.high >= tgt:
                status, exit_px = "TARGET", tgt
        if status:
            exit_day = bar.day
            break
    if not status:
        if last_i <= len(b) - 1:
            status, exit_px, exit_day = "TIME", b.loc[last_i, "close"], b.loc[last_i, "day"]
        else:
            status, exit_px, exit_day = "OPEN", b.iloc[-1].close, b.iloc[-1].day
    ret = exit_px / fill - 1 - COST
    return {**row, "status": status, "entry_day": b.loc[i0, "day"].date(), "fill": round(fill, 2), "sl": sl,
            "exit_day": exit_day.date(), "exit": round(exit_px, 2), "ret_pct": round(100 * ret, 2),
            "pnl_rs": round(NOTIONAL * ret), "chased": round(100 * (fill / c.price - 1), 2)}


def summary(t, label):

    print(f"\n== {label}")
    done = t[t.status.isin(["TARGET", "STOP", "TIME"])]
    print(f"Calls: {len(t)}  closed: {len(done)}  "
          f"open: {(t.status == 'OPEN').sum()}  no fill: {t.status.str.contains('NOFILL').sum()}  "
          f"pending: {(t.status == 'PENDING').sum()}")
    if len(done):
        print(done.status.value_counts().to_string())
        w = done.ret_pct > 0
        print(f"Win rate {w.mean():.0%}   avg win {done.ret_pct[w].mean():.2f}%   avg loss {done.ret_pct[~w].mean():.2f}%   "
              f"avg/trade {done.ret_pct.mean():.2f}%   total P&L Rs {done.pnl_rs.sum():,.0f} "
              f"on Rs {NOTIONAL:,} per call (after costs)")
        print(f"Avg hold-up vs call price (chasing): {done.chased.mean():.2f}%")
    op = t[t.status == "OPEN"]
    if len(op):
        print(f"Open positions marked to last close: Rs {op.pnl_rs.sum():,.0f}")


def main():
    calls = pd.read_csv(os.path.join(HERE, "calls.csv"))
    bars = load_bars()
    books = {}
    for strict in (False, True):
        t = pd.DataFrame([simulate(c, bars, strict) for c in calls.itertuples()])
        name = "strict" if strict else "lenient"
        t.to_csv(os.path.join(HERE, f"trades_{name}.csv"), index=False)
        books[name] = t
    pd.set_option("display.width", 200, "display.max_rows", 200)
    cols = ["post_id", "posted_ist", "symbol", "call", "fill", "t1", "sl", "status", "exit_day", "exit", "ret_pct", "pnl_rs"]
    print(books["strict"][[c for c in cols if c in books["strict"]]].to_string(index=False))
    print(f"\nPrices through {bars.day.max().date()}")
    summary(books["lenient"], "LENIENT: entry-day high counts as target hit")
    summary(books["strict"], "STRICT: entry-day target needs a close above it")


if __name__ == "__main__":
    main()
