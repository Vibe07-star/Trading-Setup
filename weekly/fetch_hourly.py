"""Download Yahoo Finance 1-hour bars (last ~2 years) for NSE symbols, one gzip CSV per symbol.

Bars start 09:15, 10:15, ... 15:15 IST; the close of the 14:15 bar is the price at 15:15.
Usage: python3 weekly/fetch_hourly.py SYMBOLS_FILE   (one NSE symbol per line)
Output dir: $HOURLY_DIR (default scratchpad/hourly)
"""
import os, sys, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, requests

OUT = os.environ.get("HOURLY_DIR", "/tmp/claude-0/s/160209672160/scratchpad/hourly")
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?range=2y&interval=1h"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})


def one(sym):
    f = os.path.join(OUT, f"{sym}.csv.gz")
    if os.path.exists(f):
        return True
    for a in range(4):
        try:
            r = S.get(URL.format(sym.replace("&", "%26")), timeout=30)
            if r.status_code == 429:
                time.sleep(5 * (a + 1))
                continue
            j = r.json()["chart"]["result"][0]
            q = j["indicators"]["quote"][0]
            x = pd.DataFrame({"ts": j["timestamp"], "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"]})
            t = pd.to_datetime(x.ts, unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
            x["day"], x["t"] = t.dt.strftime("%Y-%m-%d"), t.dt.strftime("%H:%M")
            x.drop(columns="ts").dropna().to_csv(f, index=False)
            return True
        except Exception:
            time.sleep(2 * (a + 1))
    return False


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    syms = [s.strip() for s in open(sys.argv[1]) if s.strip()]
    with ThreadPoolExecutor(4) as ex:
        ok = list(ex.map(one, syms))
    print(f"{sum(ok)}/{len(syms)} symbols")
