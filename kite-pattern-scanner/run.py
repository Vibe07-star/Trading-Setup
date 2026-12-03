"""Kite pattern scanner.

    python run.py prepare            # pre-market (any time after ~8 AM): refresh cached daily history
    python run.py scan               # scan now (market must be open) -> top 5 picks
    python run.py auto               # prepare, wait for SCAN_AT (09:25 default), scan
    python run.py auto --at 09:20 --repeat 15 --until 11:00   # rescan every 15 min
"""
import argparse
import datetime as dt
import time

from scanner import config as C
from scanner import engine as E
from scanner import report
from scanner.kite_client import Kite
from scanner.news import NewsFetcher


def prepare(kite):
    t0 = time.time()
    inst = kite.instruments()
    print(f"[UNIVERSE] {len(inst)} NSE equities")
    daily = kite.daily_history(inst)
    print(f"[HISTORY] {len(daily)} liquid stocks ready ({time.time() - t0:.0f}s)")
    return inst, daily


def scan(kite, inst, daily, ta=None):
    t0 = time.time()
    setups_today, outcomes, pooled, last = ta or E.technical_stage(daily)
    names = dict(zip(inst.tradingsymbol, inst["name"]))
    ticks = dict(zip(inst.tradingsymbol, inst.tick_size))
    tokens = dict(zip(inst.tradingsymbol, inst.instrument_token))

    quotes = kite.quotes(list(setups_today) + ["NIFTY 50", "INDIA VIX"])  # one round-trip for everything
    nifty, vix = quotes.pop("NIFTY 50", {}), quotes.pop("INDIA VIX", {})
    nifty_chg = nifty["last_price"] / nifty["ohlc"]["close"] - 1 if nifty else 0.0
    market = f"NIFTY {nifty.get('last_price', 0):.0f} ({nifty_chg:+.2%})  VIX {vix.get('last_price', 0):.2f}"

    print(f"[QUOTES] {len(quotes)} live quotes ({time.time() - t0:.1f}s)")
    picks = E.live_stage(setups_today, outcomes, pooled, last, quotes, names, ticks, nifty_chg)
    if not picks:
        print("No stock passed the filters right now.")
        return []
    E.intraday_stage(kite, picks, tokens)
    picks = E.news_stage(NewsFetcher(), picks)
    picks = E.history_stage(picks, outcomes, pooled)
    print(f"[DONE] scan took {time.time() - t0:.1f}s")
    return report.show(picks, market)


def wait_until(hhmm):
    target = dt.datetime.combine(dt.date.today(), dt.time.fromisoformat(hhmm))
    secs = (target - dt.datetime.now()).total_seconds()
    if secs > 0:
        print(f"waiting until {hhmm} ({secs / 60:.0f} min)...", flush=True)
        time.sleep(secs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["prepare", "scan", "auto"])
    ap.add_argument("--at", default=C.SCAN_AT, help="scan time HH:MM (auto mode)")
    ap.add_argument("--repeat", type=int, default=0, help="rescan every N minutes (auto mode)")
    ap.add_argument("--until", default="15:00")
    a = ap.parse_args()

    if dt.date.today().weekday() >= 5:
        print("Note: today is a weekend; live quotes will be stale.")
    kite = Kite()
    inst, daily = prepare(kite)
    if a.mode == "prepare":
        return
    ta = E.technical_stage(daily)  # history is up to yesterday, so do the heavy lifting before the bell
    if a.mode == "auto":
        wait_until(a.at)
    while True:
        scan(kite, inst, daily, ta)
        if a.mode != "auto" or not a.repeat:
            break
        nxt = dt.datetime.now() + dt.timedelta(minutes=a.repeat)
        if nxt.strftime("%H:%M") > a.until:
            break
        wait_until(nxt.strftime("%H:%M:%S"))


if __name__ == "__main__":
    main()
