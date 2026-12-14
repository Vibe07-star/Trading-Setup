"""Is the gap-reversal edge tradeable? Re-price the trades with Yahoo hourly bars (last ~2 years).

For each trade: price at time T on the NSE scale = NSE close x (Yahoo price at T / Yahoo last close of the day).
  open      NSE official open (pre-open auction price)
  10:15     close of the 09:15 hourly bar
  15:15     close of the 14:15 hourly bar (MIS square-off happens 15:15-15:20)
Splits the edge into open->10:15 (only capturable with an auction fill) and 10:15->15:15 (capturable by anyone),
and compares exits at the NSE close vs 15:15.

Usage: python3 weekly/intraday_check.py [TOP_N]
"""
import glob, os, sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gap_reversal as g

HOURLY = os.environ.get("HOURLY_DIR", "/tmp/claude-0/s/160209672160/scratchpad/hourly")


def hourly():
    fr = []
    for f in glob.glob(os.path.join(HOURLY, "*.csv.gz")):
        x = pd.read_csv(f)
        x["sym"] = os.path.basename(f)[:-7]
        fr.append(x)
    h = pd.concat(fr)
    h["day"] = pd.to_datetime(h.day)
    c = h.pivot_table(index=["sym", "day"], columns="t", values="close")
    last = h.sort_values("t").groupby(["sym", "day"]).close.last()
    out = pd.DataFrame({"y1015": c.get("09:15"), "y1515": c.get("14:15"), "ylast": last})
    return out.dropna()


def main():
    top = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    d = g.candidates(top)
    t = g.trades(d, k=5)
    h = hourly()
    t = t.join(h, on=["sym", "day"], how="inner")
    t["p1015"] = t.close * t.y1015 / t.ylast
    t["p1515"] = t.close * t.y1515 / t.ylast
    sgn = t.side.map({"long": 1, "short": -1})
    t["open_to_1015"] = sgn * (t.p1015 / t.open - 1)
    t["r1015_to_1515"] = sgn * (t.p1515 / t.p1015 - 1)
    t["open_to_1515"] = sgn * (t.p1515 / t.open - 1)
    t["open_to_close"] = sgn * (t.close / t.open - 1)
    t["tier"] = pd.cut(t["rank"], [0, 200, 500, 800], labels=["top 200", "200-500", "500-800"])
    cols = ["open_to_1015", "r1015_to_1515", "open_to_1515", "open_to_close"]
    print(f"Top {top}: {len(t)} trades with hourly data, {t.day.min().date()} to {t.day.max().date()}")
    print("Average gross return per trade, % (before costs)\n")
    print((100 * t.groupby(["side"])[cols].mean()).round(2).to_string())
    print()
    print((100 * t.groupby(["tier", "side"], observed=True)[cols].mean()).round(2).to_string())
    print()
    print((100 * t.groupby([t.day.dt.year, "side"])[cols].mean()).round(2).to_string())


if __name__ == "__main__" and "--weekly" not in sys.argv:
    main()


def weekly_pnl(top=500, k=5, lev=5.0, capital=50_000, slip=0.0005):
    """Rs P&L per week for the Rs 50k MIS book, exits at 10:15, 15:15 and the NSE close."""
    d = g.candidates(top)
    t = g.trades(d, k=k).join(hourly(), on=["sym", "day"], how="inner")
    sgn = t.side.map({"long": 1, "short": -1})
    days = pd.DatetimeIndex(sorted(d.day.unique()))
    days = days[(days >= t.day.min()) & (days <= t.day.max())]
    out = {}
    for lab, px in (("exit 10:15", t.close * t.y1015 / t.ylast), ("exit 15:15", t.close * t.y1515 / t.ylast),
                    ("exit NSE close", t.close)):
        r = sgn * (px / t.open - 1)  # portfolio() deducts costs
        out[lab] = g.portfolio(t.assign(ret=r), days, capital, lev, k, slip=slip)
    return out


if __name__ == "__main__" and "--weekly" in sys.argv:
    for lev in (3, 5):
        print(f"\n== Rs 50,000, 5 long + 5 short, leverage {lev}x, last ~2 years (hourly data)")
        for lab, p in weekly_pnl(lev=lev).items():
            g.report(p, 50_000, lab)
