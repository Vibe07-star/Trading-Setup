"""Zerodha Kite access: auth, rate limiting, universe, cached daily history, live quotes."""
import datetime as dt
import json
import os
import pickle
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import config as C


class RateLimiter:
    """Thread-safe pacing: at most `rate` calls per second across all workers."""

    def __init__(self, rate):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_t = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next_t)
            self.next_t = t + self.interval
        delay = t - time.monotonic()
        if delay > 0:
            time.sleep(delay)


def get_kite():
    from kiteconnect import KiteConnect

    api_key = os.environ.get("KITE_API_KEY")
    if not api_key:
        raise SystemExit("Set KITE_API_KEY (and run `python login.py` once each trading day).")
    token = os.environ.get("KITE_ACCESS_TOKEN")
    if not token and C.SESSION_FILE.exists():
        s = json.loads(C.SESSION_FILE.read_text())
        if s.get("date") == dt.date.today().isoformat():
            token = s["access_token"]
    if not token:
        raise SystemExit("No access token for today. Run `python login.py` first.")
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(token)
    return kite


def _call(fn, limiter, *args, retries=4, **kw):
    for attempt in range(retries):
        limiter.wait()
        try:
            return fn(*args, **kw)
        except Exception as e:  # network blips / 429s
            if attempt == retries - 1:
                raise
            msg = str(e).lower()
            time.sleep(1.5 * (attempt + 1) if "too many" in msg else 0.5 * (attempt + 1))


_JUNK = re.compile(r"(?:ETF|BEES|LIQUID|GOLD|SILVER|NIFTY|SENSEX|^SGB|^\d)", re.I)


class Kite:
    def __init__(self, kite=None):
        self.k = kite or get_kite()
        self.hist_lim = RateLimiter(C.HIST_RATE)
        self.quote_lim = RateLimiter(C.QUOTE_RATE)
        C.CACHE_DIR.mkdir(exist_ok=True)

    # ---------- universe
    def instruments(self):
        path = C.CACHE_DIR / f"instruments_{dt.date.today()}.pkl"
        if path.exists():
            return pd.read_pickle(path)
        df = pd.DataFrame(self.k.instruments("NSE"))
        df = df[(df.instrument_type == "EQ") & (df.segment == "NSE")]
        df = df[~df.tradingsymbol.str.contains("-")]                 # BE/SM/other series
        df = df[~df.tradingsymbol.str.contains(_JUNK) & ~df["name"].fillna("").str.contains(_JUNK)]
        df = df[df["name"].fillna("") != ""]
        df = df[["instrument_token", "tradingsymbol", "name", "tick_size"]].reset_index(drop=True)
        df.to_pickle(path)
        return df

    # ---------- daily history with incremental cache
    def daily_history(self, instruments, progress=True):
        """{symbol: DataFrame[date, open, high, low, close, volume]} up to *yesterday*."""
        cache_path = C.CACHE_DIR / "daily.pkl"
        cache = pickle.loads(cache_path.read_bytes()) if cache_path.exists() else {}
        meta = cache.pop("__meta__", {})
        illiquid = set(meta.get("illiquid", []))
        illiquid_checked = meta.get("illiquid_checked")
        fetched_on = meta.get("fetched_on", {})
        today = dt.date.today()
        recheck = not illiquid_checked or (today - dt.date.fromisoformat(illiquid_checked)).days >= C.UNIVERSE_REFRESH_DAYS
        last_session = _last_session(today)

        jobs = []
        for row in instruments.itertuples():
            if row.tradingsymbol in illiquid and not recheck:
                continue
            df = cache.get(row.tradingsymbol)
            if df is not None and len(df) and (df["date"].iloc[-1] >= last_session
                                               or fetched_on.get(row.tradingsymbol) == today.isoformat()):
                continue  # up to date (or already refreshed today, e.g. yesterday was a holiday)
            start = (df["date"].iloc[-1] - dt.timedelta(days=5)) if df is not None and len(df) else today - dt.timedelta(days=C.HISTORY_DAYS)
            jobs.append((row.tradingsymbol, row.instrument_token, start))

        def fetch(job):
            sym, token, start = job
            try:
                rows = _call(self.k.historical_data, self.hist_lim, token, start, today, "day")
            except Exception:
                return sym, None
            new = pd.DataFrame(rows)
            if new.empty:
                return sym, None
            new["date"] = pd.to_datetime(new["date"]).dt.date
            new = new[new["date"] < today]                               # never keep today's partial bar
            old = cache.get(sym)
            if old is not None and len(old):
                new = pd.concat([old[old["date"] < new["date"].min()], new]) if len(new) else old
            return sym, new[["date", "open", "high", "low", "close", "volume"]].reset_index(drop=True)

        t0 = time.time()
        if jobs:
            with ThreadPoolExecutor(C.FETCH_WORKERS) as ex:
                for i, (sym, df) in enumerate(ex.map(fetch, jobs), 1):
                    if df is not None:
                        cache[sym] = df
                        fetched_on[sym] = today.isoformat()
                    if progress and (i % 100 == 0 or i == len(jobs)):
                        print(f"  history {i}/{len(jobs)}  ({time.time() - t0:.0f}s)", flush=True)

        liquid = {}
        new_illiquid = set() if recheck else set(illiquid)
        for sym, df in cache.items():
            if len(df) < 120:
                new_illiquid.add(sym)
                continue
            tail = df.tail(20)
            turnover = float(np.median(tail.close * tail.volume)) / 1e7
            if turnover >= C.MIN_TURNOVER_CR and tail.close.iloc[-1] >= C.MIN_PRICE:
                liquid[sym] = df
            else:
                new_illiquid.add(sym)

        cache["__meta__"] = {
            "illiquid": sorted(new_illiquid),
            "illiquid_checked": today.isoformat() if recheck else illiquid_checked,
            "fetched_on": fetched_on,
        }
        cache_path.write_bytes(pickle.dumps(cache, protocol=pickle.HIGHEST_PROTOCOL))
        return liquid

    # ---------- live
    def quotes(self, symbols):
        keys = [f"NSE:{s}" for s in symbols]
        batches = [keys[i:i + C.QUOTE_BATCH] for i in range(0, len(keys), C.QUOTE_BATCH)]
        out = {}
        for b in batches:  # quote limit is 1/s, so sequential is as fast as parallel
            out.update(_call(self.k.quote, self.quote_lim, b))
        return {k.split(":", 1)[1]: v for k, v in out.items()}

    def intraday(self, token_by_symbol, interval="5minute"):
        today = dt.date.today()
        start = dt.datetime.combine(today, dt.time(9, 15))

        def fetch(item):
            sym, token = item
            try:
                rows = _call(self.k.historical_data, self.hist_lim, token, start, dt.datetime.now(), interval)
                return sym, pd.DataFrame(rows)
            except Exception:
                return sym, pd.DataFrame()

        with ThreadPoolExecutor(C.FETCH_WORKERS) as ex:
            return dict(ex.map(fetch, token_by_symbol.items()))


def _last_session(today):
    d = today - dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d
