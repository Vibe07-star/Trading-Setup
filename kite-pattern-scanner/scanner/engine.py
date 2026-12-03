"""The pipeline: technicals -> live confirmation -> news/fundamentals -> historical confirmation -> top 5."""
import datetime as dt
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import numpy as np

from . import config as C
from . import history as H
from .patterns import ENTRY, detect, features


@dataclass
class Pick:
    symbol: str
    name: str
    setups: list
    primary: str
    buy: float
    sell: float
    target_pct: float
    hit_rate: float
    exp_pct: float
    score: float
    ltp: float
    status: str
    hist: H.SignalStats = None
    news: object = None
    notes: list = field(default_factory=list)


def round_tick(x, tick=0.05, up=False):
    q = x / tick
    return round((np.ceil(q - 1e-9) if up else np.round(q)) * tick, 2)


def _analyse(item):
    """Per-stock technical analysis on completed daily bars (CPU-bound, run in a pool)."""
    sym, df = item
    o, h, l, c, v = (df[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    f = features(o, h, l, c, v)
    s = detect(o, h, l, c, v, f)
    outcomes = {name: H.replay(o, h, c, arr, ENTRY[name], f["atr_pct"]) for name, arr in s.items()}
    today = [name for name, arr in s.items() if arr[-1]]
    last = {
        "high": h[-1], "low": l[-1], "close": c[-1], "atr": f["atr"][-1], "atr_pct": f["atr_pct"][-1],
        "vol20": f["vol20"][-1], "rsi14": f["rsi14"][-1], "ema20": f["ema20"][-1], "ema50": f["ema50"][-1],
        "sma200": f["sma200"][-1],
    }
    return sym, today, outcomes, last


def technical_stage(daily):
    t0 = time.time()
    with ProcessPoolExecutor() as ex:  # CPU-bound: use every core, not threads (GIL)
        res = list(ex.map(_analyse, daily.items(), chunksize=25))
    outcomes = {sym: oc for sym, _, oc, _ in res}
    pooled = H.pooled_tables(outcomes)
    setups_today = {sym: st for sym, st, _, _ in res if st}
    last = {sym: lt for sym, _, _, lt in res}
    print(f"[TA] {len(daily)} stocks analysed, {len(setups_today)} with a live setup ({time.time() - t0:.1f}s)")
    return setups_today, outcomes, pooled, last


def _session_fraction(now=None):
    now = now or dt.datetime.now()
    open_t = dt.datetime.combine(now.date(), dt.time(9, 15))
    return float(np.clip((now - open_t).total_seconds() / 60 / C.MARKET_MINUTES, 0.02, 1.0))


def plan_trade(sym, setups, outcomes, pooled, last, q, tick):
    """Pick the strongest setup by historical expectancy and turn it into buy/sell prices."""
    stats = [H.confirm(s, outcomes.get(s), pooled) for s in setups]
    stats = [s for s in stats if s is not None]
    if not stats:
        return None
    best = max(stats, key=lambda s: s.ev_atr)

    ohlc = q["ohlc"]
    ltp, vwap, prev_close = q["last_price"], q.get("average_price") or q["last_price"], ohlc["close"]
    day_open, day_high = ohlc["open"] or ltp, ohlc["high"] or ltp
    atr_rs = last["atr"]
    target_rs = best.target_atr * atr_rs
    notes = []

    if ENTRY[best.setup] == "breakout":
        trigger = round_tick(last["high"] + tick, tick, up=True)
        if day_high < trigger:
            status, buy = "PENDING: buy-stop above yesterday's high", trigger
        else:
            buy = max(trigger, day_open)
            if ltp < trigger:
                notes.append("breakout triggered then slipped back below trigger")
                status = "TRIGGERED-FAILED"
            elif ltp - buy > C.MAX_CHASE * target_rs:
                status = "EXTENDED"
                buy = round_tick(max(vwap, trigger), tick)   # wait for pullback to VWAP
                notes.append("already ran; limit buy at VWAP pullback")
            else:
                status = "TRIGGERED: buy now / on dip"
                buy = round_tick(min(ltp, max(buy, vwap)), tick)
    else:  # open-type mean reversion
        buy = round_tick(min(ltp, vwap), tick)
        status = "BUY at/below VWAP"

    sell = round_tick(buy + target_rs, tick, up=True)
    if q.get("upper_circuit_limit"):
        sell = min(sell, q["upper_circuit_limit"])
    return best, buy, sell, status, notes, ltp, vwap, prev_close, day_open


def live_stage(setups_today, outcomes, pooled, last, quotes, names, ticks, nifty_chg):
    frac = _session_fraction()
    rows = []
    for sym, setups in setups_today.items():
        q = quotes.get(sym)
        if not q or not q.get("last_price"):
            continue
        plan = plan_trade(sym, setups, outcomes[sym], pooled, last[sym], q, ticks.get(sym, 0.05))
        if plan is None:
            continue
        best, buy, sell, status, notes, ltp, vwap, prev_close, day_open = plan
        gap = day_open / prev_close - 1
        if gap > C.MAX_GAP_UP or gap < C.MAX_GAP_DOWN or status == "TRIGGERED-FAILED":
            continue
        if best.ev_atr <= 0 or best.hit_rate < 0.5:
            continue

        rvol = q.get("volume", 0) / max(last[sym]["vol20"] * frac, 1)
        rs = (ltp / prev_close - 1) - nifty_chg
        live = 1.0
        live += 0.15 if ltp > vwap else -0.15
        live += 0.10 * float(np.clip((rvol - 1) / 2, -0.5, 1))
        live += 0.10 * float(np.clip(rs / 0.01, -1, 1))
        live += 0.05 if last[sym]["close"] > last[sym]["sma200"] else -0.05
        confluence = 1 + 0.10 * (len(setups) - 1)
        exp_pct = best.ev_atr * last[sym]["atr_pct"] * 100
        score = exp_pct * best.hit_rate * live * confluence
        notes += [f"gap {gap:+.1%}", f"RVOL {rvol:.1f}", f"RS vs Nifty {rs:+.2%}", f"VWAP {vwap:.2f}"]
        rows.append(Pick(sym, names.get(sym, sym), setups, best.setup, buy, sell,
                         (sell / buy - 1) * 100, best.hit_rate, exp_pct, score, ltp, status, best, notes=notes))
    rows.sort(key=lambda p: p.score, reverse=True)
    print(f"[LIVE] {len(rows)} candidates pass live filters (Nifty {nifty_chg:+.2%})")
    return rows[: C.TA_SHORTLIST]


def intraday_stage(kite, picks, tokens):
    """Opening-range structure from 5-minute candles for the shortlist."""
    t0 = time.time()
    bars = kite.intraday({p.symbol: tokens[p.symbol] for p in picks})
    for p in picks:
        df = bars.get(p.symbol)
        if df is None or df.empty:
            continue
        orh, orl = df["high"].iloc[:3].max(), df["low"].iloc[:3].min()   # 15-minute opening range
        last_close = df["close"].iloc[-1]
        mult = 1.0
        if last_close > orh:
            mult += 0.10
            p.notes.append(f"above 15m opening range ({orh:.2f})")
        elif last_close < orl:
            mult -= 0.20
            p.notes.append(f"below 15m opening range ({orl:.2f})")
        if len(df) >= 4 and df["low"].iloc[-3:].is_monotonic_increasing:
            mult += 0.05
            p.notes.append("higher lows on 5m")
        p.score *= mult
    print(f"[5m] intraday structure for {len(picks)} stocks ({time.time() - t0:.1f}s)")


def news_stage(fetcher, picks):
    t0 = time.time()
    reports = fetcher.reports([(p.symbol, p.name) for p in picks])
    kept = []
    for p in picks:
        r = reports.get(p.symbol)
        p.news = r
        if r is None:
            kept.append(p)
            continue
        if r.sentiment <= C.NEWS_VETO:
            print(f"  [news veto] {p.symbol}: sentiment {r.sentiment:+.2f}")
            continue
        if any(f.startswith("surveillance") for f in r.flags):
            p.notes.append("under exchange surveillance (ASM/GSM)")
            p.score *= 0.8
        p.score *= 1 + 0.30 * r.sentiment
        if r.events:
            p.notes.append("upcoming: " + "; ".join(r.events[:2]))
        kept.append(p)
    print(f"[NEWS] {len(picks)} checked, {len(kept)} kept ({time.time() - t0:.1f}s)")
    return kept


def history_stage(picks, outcomes, pooled):
    """Final historical confirmation: does *this* stock follow through on *this* signal?"""
    for p in picks:
        s = H.confirm(p.primary, outcomes[p.symbol].get(p.primary), pooled)
        p.hist = s
        if s.n_stock >= 3:
            edge = s.hit_stock - s.hit_rate
            p.score *= 1 + float(np.clip(edge, -0.3, 0.3))
        # all signals firing on the stock that historically worked for this stock
        agree = []
        for x in p.setups:
            own = outcomes[p.symbol].get(x)
            if x != p.primary and x in pooled and own is not None and len(own[0]) >= 3 \
                    and np.mean(own[0] >= pooled[x][0]) >= 0.5:
                agree.append(x)
        if agree:
            p.score *= 1 + 0.05 * len(agree)
            p.notes.append("confirming setups with good own history: " + ", ".join(agree))
    picks.sort(key=lambda p: p.score, reverse=True)
    return picks[: C.TOP_N]
