"""Black-Scholes pricing of NIFTY weekly options from the spot index and India VIX (previous day's close).

Weekly expiry: Thursday until Aug 2025, Tuesday from Sep 2025 (15:30 IST). Rate 6.5%, no dividend.
Time to expiry counts calendar time, so a weekend costs ~2 days of theta (closest to how the market prices it).
"""
import numpy as np, pandas as pd
from scipy.stats import norm

R = 0.065


def weekly_expiry(ts):
    ts = pd.Timestamp(ts)
    wd = 1 if ts >= pd.Timestamp("2025-09-01") else 3
    days = (wd - ts.weekday()) % 7
    e = (ts.normalize() + pd.Timedelta(days=days)).replace(hour=15, minute=30)
    return e


def bs(S, K, T, vol, call):
    T = np.maximum(T, 1e-6)
    v = vol * np.sqrt(T)
    d1 = (np.log(S / K) + (R + 0.5 * vol ** 2) * T) / v
    d2 = d1 - v
    c = S * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2)
    p = c - S + K * np.exp(-R * T)
    return np.where(call, c, p)


def years(ts, expiry):
    return (pd.to_datetime(expiry) - pd.to_datetime(ts)).total_seconds() / (365 * 86400) if np.isscalar(ts) else \
        (pd.to_datetime(expiry) - pd.to_datetime(ts)).dt.total_seconds().values / (365 * 86400)
