#!/usr/bin/env python3
"""Pre-open screener for the two-sided OPENING GAP REVERSAL (research: weekly/README.md, gap_reversal.py).

Rule (same as the backtest)
  universe : NSE EQ stocks ranked 1-500 by mean traded value over the last 20 sessions, prev close >= Rs 50
  gap      : pre-open IEP / previous close - 1;  rel gap = gap - median gap of the universe
  BUY      : 5 most negative rel gap, rel gap <= -2%, raw gap >= -15%
  SELL     : 5 most positive rel gap, rel gap >= +2%, raw gap <= +15%
  trade    : MIS orders INSIDE the pre-open session (order entry closes ~09:07-09:08) so they fill at the
             auction price; exit everything at 10:15 (the whole edge is in the first hour).
  size     : capital x leverage / 10 per name (fixed slots; unused slots stay idle)

Usage
  python3 weekly/gap_reversal_screener.py --capital 50000 --lev 3          # snapshot (run ~09:05 IST)
  python3 weekly/gap_reversal_screener.py --capital 50000 --lev 3 --watch  # refresh every 20s until 09:08
  python3 weekly/gap_reversal_screener.py --review 2026-12-15              # after ~18:00: fill check vs NSE open

Research tool only, not investment advice. Paper-trade first; check your fills against --review.
"""
import argparse, datetime as dt, os, sys, time
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "screener"))
from preopen_screener import bhav, fetch_preopen  # noqa: E402  (shared NSE downloaders)

IST = ZoneInfo("Asia/Kolkata")
LOGS = os.path.join(ROOT, "weekly", "logs")
TOP_N, LOOKBACK, MIN_PX, K, MIN_GAP, MAX_GAP = 500, 20, 50.0, 5, 0.02, 0.15


def universe(asof):
    frames, day, tries = [], asof - dt.timedelta(days=1), 0
    while len(frames) < LOOKBACK and tries < 60:
        if day.weekday() < 5:
            x = bhav(day)
            if x is not None:
                frames.append(x[["SYMBOL", "TURNOVER_LACS"]])
        day -= dt.timedelta(days=1)
        tries += 1
    if len(frames) < 15:
        sys.exit(f"Only {len(frames)} bhavcopy days available - cannot build the universe.")
    tv = pd.concat(frames).groupby("SYMBOL").TURNOVER_LACS.mean().sort_values(ascending=False)
    return set(tv.index[:TOP_N])


def screen(po, univ):
    rows = []
    for item in po["data"]:
        m = item["metadata"]
        if m.get("series") != "EQ":
            continue
        rows.append(dict(symbol=m["symbol"], prev_close=m.get("previousClose"), iep=m.get("iep") or m.get("lastPrice"),
                         auction_qty=m.get("finalQuantity") or 0))
    df = pd.DataFrame(rows)
    df = df[df.symbol.isin(univ)].copy()
    for c in ("prev_close", "iep"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[(df.prev_close >= MIN_PX) & (df.iep > 0) & (df.auction_qty > 0)]
    df["gap"] = df.iep / df.prev_close - 1
    med = df.gap.median()
    df["rel_gap"] = df.gap - med
    buy = df[(df.rel_gap <= -MIN_GAP) & (df.gap >= -MAX_GAP)].sort_values("rel_gap").head(K).assign(side="BUY")
    sell = df[(df.rel_gap >= MIN_GAP) & (df.gap <= MAX_GAP)].sort_values("rel_gap", ascending=False).head(K).assign(side="SELL")
    return pd.concat([buy, sell]).reset_index(drop=True), med, len(df)


def show(p, med, n, stamp, capital, lev):
    print(f"\nNSE pre-open {stamp} | {n} universe stocks with an auction price | median gap {med * 100:+.2f}%")
    if p.empty:
        print("No stock qualifies today -> NO TRADE.")
        return p
    if capital:
        slot = capital * lev / (2 * K)
        p["qty"] = (slot // p.iep).astype(int)
        p["value"] = (p.qty * p.iep).round(0)
    p = p.assign(gap_pct=(p.gap * 100).round(2), rel_gap_pct=(p.rel_gap * 100).round(2))
    cols = ["side", "symbol", "prev_close", "iep", "gap_pct", "rel_gap_pct", "auction_qty"] + (["qty", "value"] if capital else [])
    out = p[cols].copy()
    out.index = out.index + 1
    print(out.to_string())
    print("Action: place MIS orders now (pre-open closes ~09:07). BUY rows = buy, SELL rows = short. "
          "Exit all at 10:15. Skip any stock your broker blocks for MIS.")
    return p


def review(day):
    f = os.path.join(LOGS, f"{day:%Y-%m-%d}.csv")
    if not os.path.exists(f):
        sys.exit(f"No log for {day}")
    p = pd.read_csv(f)
    b = bhav(day)
    if b is None:
        sys.exit("Bhavcopy not published yet (after ~18:00 IST).")
    j = p.merge(b[["SYMBOL", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE"]], left_on="symbol", right_on="SYMBOL")
    sgn = j.side.map({"BUY": 1, "SELL": -1})
    j["open_vs_iep_pct"] = (j.OPEN_PRICE / j.iep - 1) * 100
    j["open_to_close_pct"] = sgn * (j.CLOSE_PRICE / j.OPEN_PRICE - 1) * 100
    print(j[["side", "symbol", "iep", "OPEN_PRICE", "open_vs_iep_pct", "CLOSE_PRICE", "open_to_close_pct"]].round(2).to_string())
    print(f"\nAvg open->close {j.open_to_close_pct.mean():+.2f}% gross (the strategy exits at 10:15: "
          "record your own 10:15 exit prices to track the real result).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capital", type=float, default=0)
    ap.add_argument("--lev", type=float, default=3.0, help="MIS leverage to size with (default 3)")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--file", help="saved pre-open JSON (testing)")
    ap.add_argument("--review")
    a = ap.parse_args()
    if a.review:
        return review(dt.date.fromisoformat(a.review))
    today = dt.datetime.now(IST).date()
    univ = universe(today)
    while True:
        po = fetch_preopen(a.file)
        stamp = dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        p, med, n = screen(po, univ)
        p = show(p, med, n, stamp, a.capital, a.lev)
        os.makedirs(LOGS, exist_ok=True)
        p.assign(snapshot=stamp).to_csv(os.path.join(LOGS, f"{today:%Y-%m-%d}.csv"), index=False)
        now = dt.datetime.now(IST)
        if not a.watch or a.file or now.time() >= dt.time(9, 8):
            break
        time.sleep(20)


if __name__ == "__main__":
    main()
