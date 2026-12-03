import datetime as dt
import time

import numpy as np
import pandas as pd
import pytest

from scanner import config as C
from scanner import engine as E
from scanner import history as H
from scanner import indicators as ind
from scanner import news as N
from scanner import patterns as P


def walk(n=750, seed=0, drift=0.0005):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(drift, 0.018, n)))
    o = c * np.exp(r.normal(0, 0.006, n))
    h = np.maximum(o, c) * (1 + np.abs(r.normal(0, 0.008, n)))
    l = np.minimum(o, c) * (1 - np.abs(r.normal(0, 0.008, n)))
    v = r.lognormal(13, 0.4, n)
    return o, h, l, c, v


# ---------------- indicators
def test_rsi_matches_reference():
    c = walk()[3]
    d = pd.Series(c).diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    ref = (100 - 100 / (1 + up / dn)).to_numpy()
    assert np.allclose(ind.rsi(c)[300:], ref[300:], atol=1e-6)


def test_atr_positive_and_supertrend_signs():
    o, h, l, c, v = walk()
    a = ind.atr(h, l, c)
    assert np.all(a[20:] > 0)
    st = ind.supertrend(h, l, c)
    assert set(np.unique(st)) <= {-1.0, 1.0}


# ---------------- patterns
def test_bull_engulfing_detected():
    o, h, l, c, v = (x.copy() for x in walk(200, seed=3))
    i = 150
    # force a pullback then an engulfing bar
    c[i - 4:i] = np.linspace(c[i - 5], c[i - 5] * 0.9, 4)
    o[i - 4:i] = c[i - 4:i] * 1.01
    h[i - 4:i], l[i - 4:i] = o[i - 4:i] * 1.002, c[i - 4:i] * 0.998
    o[i], c[i] = c[i - 1] * 0.995, o[i - 1] * 1.01
    h[i], l[i] = c[i] * 1.001, o[i] * 0.999
    assert P.detect(o, h, l, c, v)["bull_engulfing"][i]


def test_breakout_20d_requires_volume():
    o, h, l, c, v = (x.copy() for x in walk(200, seed=4))
    i = 180
    c[i] = h[i - 20:i].max() * 1.02
    o[i], h[i], l[i] = c[i] * 0.98, c[i] * 1.001, c[i] * 0.975
    v[i] = v[i - 20:i].mean() * 0.5
    assert not P.detect(o, h, l, c, v)["breakout_20d"][i]
    v[i] = v[i - 20:i].mean() * 3
    assert P.detect(o, h, l, c, v)["breakout_20d"][i]


def test_all_setups_are_boolean_and_aligned():
    o, h, l, c, v = walk()
    s = P.detect(o, h, l, c, v)
    assert set(s) == set(P.SETUPS)
    for a in s.values():
        assert a.dtype == bool and len(a) == len(c) and not a[:60].any()


# ---------------- history
def test_replay_breakout_entry_and_outcomes():
    o = np.array([10, 10, 10.6, 10.0])
    h = np.array([10.5, 10.5, 11.0, 10.2])
    c = np.array([10.2, 10.2, 10.8, 10.1])
    setup = np.array([False, True, True, False])
    atr_pct = np.full(4, 0.05)
    mfe, cl = H.replay(o, h, c, setup, "breakout", atr_pct)
    # bar1 setup: trigger 10.5, bar2 opens 10.6 above trigger -> entry 10.6
    # bar2 setup: trigger 11.0, bar3 high 10.2 never triggers -> no trade
    assert len(mfe) == 1
    assert mfe[0] == pytest.approx((11.0 / 10.6 - 1) / 0.05)
    assert cl[0] == pytest.approx((10.8 / 10.6 - 1) / 0.05)


def test_target_hits_configured_rate():
    rng = np.random.default_rng(0)
    data = {f"S{i}": {"hammer": (rng.gamma(2, 0.4, 40), rng.normal(0, 0.5, 40))} for i in range(10)}
    pooled = H.pooled_tables(data)
    st = H.confirm("hammer", None, pooled)
    assert abs(st.hit_rate - C.TARGET_HIT_RATE) < 0.03
    assert st.n_stock == 0 and st.n_pool == 400


def test_stock_history_shrinks_toward_pool():
    rng = np.random.default_rng(1)
    data = {f"S{i}": {"hammer": (rng.gamma(2, 0.4, 40), rng.normal(0, 0.5, 40))} for i in range(10)}
    pooled = H.pooled_tables(data)
    great = (np.full(30, 5.0), np.full(30, 1.0))
    st = H.confirm("hammer", great, pooled)
    assert C.TARGET_HIT_RATE < st.hit_rate < 1.0


# ---------------- news
def test_headline_sentiment_direction():
    assert N.headline_score("Company bags Rs 500 crore order, shares surge") > 0
    assert N.headline_score("SEBI probe into alleged fraud; stock plunges") < 0


# ---------------- end to end with a simulated Kite
class FakeKite:
    """Simulates the Kite API surface the scanner uses."""

    def __init__(self, n=1000):
        self.today = dt.date.today()
        self.data = {}
        days = pd.bdate_range(end=self.today - dt.timedelta(days=1), periods=750).date
        for i in range(n):
            o, h, l, c, v = walk(750, seed=i, drift=np.random.default_rng(i).normal(0.0004, 0.0006))
            self.data[i + 1] = pd.DataFrame({"date": days, "open": o, "high": h, "low": l, "close": c,
                                             "volume": v * 5})

    def instruments(self, ex):
        rows = [dict(instrument_token=t, tradingsymbol=f"STK{t}", name=f"STOCK {t} LTD", tick_size=0.05,
                     instrument_type="EQ", segment="NSE") for t in self.data]
        return rows

    def historical_data(self, token, start, end, interval):
        if interval == "day":
            df = self.data[token]
            return df[df.date >= start].to_dict("records")
        last = self.data[token].iloc[-1]
        t = pd.date_range(dt.datetime.combine(self.today, dt.time(9, 15)), periods=6, freq="5min")
        px = last.high * (1 + np.linspace(0.001, 0.006, 6))
        return [dict(date=d, open=p, high=p * 1.001, low=p * 0.999, close=p, volume=1e4) for d, p in zip(t, px)]

    def quote(self, keys):
        out = {}
        for k in keys:
            sym = k.split(":", 1)[1]
            if sym in ("NIFTY 50", "INDIA VIX"):
                out[k] = {"last_price": 100.2, "ohlc": {"close": 100.0, "open": 100}}
                continue
            last = self.data[int(sym[3:])].iloc[-1]
            ltp = last.high * 1.004
            out[k] = {"last_price": ltp, "average_price": last.high * 1.002, "volume": last.volume,
                      "upper_circuit_limit": last.close * 1.2,
                      "ohlc": {"open": last.close * 1.003, "high": ltp, "low": last.close, "close": last.close}}
        return out


def test_end_to_end(tmp_path, monkeypatch):
    import run
    from scanner.kite_client import Kite

    monkeypatch.setattr(C, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(C, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(C, "HIST_RATE", 1e6)
    monkeypatch.setattr(C, "QUOTE_RATE", 1e6)
    monkeypatch.setattr(E, "_session_fraction", lambda now=None: 0.05)

    class NoNet(N.NewsFetcher):
        def report(self, symbol, name):
            return N.NewsReport(symbol, sentiment=0.1, headlines=[(2, 1.0, f"{name} bags order", "x")])

        def calendar(self):
            return []

    monkeypatch.setattr(run, "NewsFetcher", NoNet)

    kite = Kite(FakeKite())
    inst, daily = run.prepare(kite)
    assert len(daily) > 900
    t0 = time.time()
    ta = E.technical_stage(daily)
    print(f"technical stage on {len(daily)} stocks: {time.time() - t0:.1f}s")
    rows = run.scan(kite, inst, daily, ta)
    assert 1 <= len(rows) <= C.TOP_N
    for r in rows:
        assert r["sell"] > r["buy"] > 0
        assert 0.5 <= r["hit_rate"] <= 1
    assert list(C.OUTPUT_DIR.glob("picks_*.csv"))

    # second prepare should hit the cache (no refetch needed)
    t0 = time.time()
    run.prepare(kite)
    assert time.time() - t0 < 10
