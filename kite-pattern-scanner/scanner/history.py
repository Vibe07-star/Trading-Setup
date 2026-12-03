"""Historical confirmation: how did this exact signal play out in the past?

For every past occurrence of a setup we replay the next day exactly as the
live trade would be taken (same entry rule) and record, in ATR units:
  mfe   - best move available after entry (day's high vs entry)
  close - where the day closed vs entry (what you get if the target is missed)

Pooling all stocks gives a robust distribution; the candidate stock's own
history is blended in with a Bayesian shrink so a stock that habitually
fails (or follows through) on this signal is scored accordingly.
"""
from dataclasses import dataclass

import numpy as np

from . import config as C
from .patterns import ENTRY


def replay(o, h, c, setup, entry_type, atr_pct):
    """Outcomes of every historical occurrence of `setup` (last bar excluded)."""
    idx = np.nonzero(setup[:-1])[0]
    idx = idx[np.isfinite(atr_pct[idx]) & (atr_pct[idx] > 0)]
    j = idx + 1
    if entry_type == "breakout":
        trig = h[idx]
        fired = h[j] > trig
        idx, j, trig = idx[fired], j[fired], trig[fired]
        entry = np.maximum(trig, o[j])
    else:
        entry = o[j]
    a = atr_pct[idx]
    return (h[j] / entry - 1) / a, (c[j] / entry - 1) / a


@dataclass
class SignalStats:
    setup: str
    target_atr: float      # target distance, in ATRs
    hit_rate: float        # shrunk probability of reaching target same day
    ev_atr: float          # expected outcome, in ATRs (target if hit else close)
    n_stock: int
    hit_stock: float
    n_pool: int


def pooled_tables(outcomes_by_stock):
    """outcomes_by_stock: {symbol: {setup: (mfe, close)}} -> {setup: (k, mfe, close)}"""
    table = {}
    for setup in ENTRY:
        parts = [d[setup] for d in outcomes_by_stock.values() if setup in d and len(d[setup][0])]
        if not parts:
            continue
        mfe = np.concatenate([p[0] for p in parts])
        cl = np.concatenate([p[1] for p in parts])
        if len(mfe) < C.MIN_POOLED_SAMPLES:
            continue
        k = float(np.clip(np.quantile(mfe, 1 - C.TARGET_HIT_RATE), C.MIN_TARGET_ATR, C.MAX_TARGET_ATR))
        table[setup] = (k, mfe, cl)
    return table


def _ev(mfe, cl, k):
    hit = mfe >= k
    return hit.mean(), np.where(hit, k, np.minimum(cl, k)).mean()


def confirm(setup, own, pooled):
    """Blend the stock's own record on `setup` with the universe record."""
    if setup not in pooled:
        return None
    k, pm, pc = pooled[setup]
    p_pool, ev_pool = _ev(pm, pc, k)
    om, oc = own if own is not None else (np.array([]), np.array([]))
    n = len(om)
    if n:
        p_own, ev_own = _ev(om, oc, k)
    else:
        p_own, ev_own = p_pool, ev_pool
    w = n / (n + C.PRIOR_STRENGTH)
    return SignalStats(
        setup=setup,
        target_atr=k,
        hit_rate=float(w * p_own + (1 - w) * p_pool),
        ev_atr=float(w * ev_own + (1 - w) * ev_pool),
        n_stock=n,
        hit_stock=float(p_own) if n else float("nan"),
        n_pool=len(pm),
    )
