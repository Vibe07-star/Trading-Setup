"""Friday-evening weekly swing screener (run after NSE publishes the day's bhavcopy, ~18:00 IST).

Setup A - market-selloff rebound (the main setup)
  Trigger : the median liquid NSE stock fell >= 3% this week (Mon open... Fri close, close-to-close).
  Picks   : top-500 by turnover, price >= 50, above the 200-DMA, fell MORE than the market this week.
            Take the 5 that fell the most.
  Trade   : buy Monday at the open, equal rupees each; stop 8% below entry, then trail 5% below each close;
            sell at Friday's close if still open.
Setup B - delivery spike (secondary, weaker)
  Picks   : top-500, price >= 50, this week's average delivery % >= 1.5x its 10-week average, week return >= +3%,
            close in the top 30% of the week's range, up over 26 weeks. Up to 3, highest delivery jump first.
  Trade   : buy Monday open; stop 5%, trail 5%; sell Friday close.

Usage: python3 weekly/weekly_screener.py [--capital 50000]
Backtest and caveats: weekly/README.md. Research tool, not investment advice.
"""
import argparse, datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "screener"))
import data


def refresh_cache(days=10):
    import preopen_screener as p
    today = dt.date.today()
    for k in range(days):
        d = today - dt.timedelta(days=k)
        if d.weekday() < 5:
            p.bhav(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--capital", type=float, default=50000)
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args()
    if not a.no_download:
        refresh_cache()
    d = data.daily(refresh=True)
    w = data.weekly(d)
    last = w.wk.max()
    x = w[(w.wk == last) & (w.rank_tv <= 500) & (w.raw_close >= 50)].copy()
    mkt = x.mkt_r1w.iloc[0]
    print(f"Week ending {last.end_time.date()}  |  median liquid stock this week: {mkt:+.2%}  "
          f"|  % above 50-DMA: {x.breadth50.iloc[0]:.0%}")

    print("\nSetup A - market-selloff rebound:", "TRIGGERED" if mkt <= -0.03 else "not triggered (needs <= -3%)")
    if mkt <= -0.03:
        a_ = x[(x.vs_dma200 > 0) & (x.rs1w < 0)].sort_values("r1w").head(5)
        per = a.capital / max(len(a_), 1)
        for r in a_.itertuples():
            print(f"  {r.sym:12s} close {r.raw_close:9.2f}  week {r.r1w:+.1%}  qty ~{int(per // r.raw_close):5d}  "
                  f"stop = Monday open x 0.92, then trail 5% under each close; exit Friday close")

    b_ = x[(x.deliv_ratio >= 1.5) & (x.r1w >= 0.03) & (x.pos_in_week >= 0.7) & (x.r26w > 0)]
    b_ = b_.sort_values("deliv_ratio", ascending=False).head(3)
    print(f"\nSetup B - delivery spike: {len(b_)} pick(s)")
    for r in b_.itertuples():
        print(f"  {r.sym:12s} close {r.raw_close:9.2f}  week {r.r1w:+.1%}  delivery {r.deliv:.0f}% "
              f"({r.deliv_ratio:.1f}x usual)  stop = Monday open x 0.95, trail 5%; exit Friday close")
    if mkt > -0.03 and b_.empty:
        print("\nNo trade this week. Stay in cash.")


if __name__ == "__main__":
    main()
