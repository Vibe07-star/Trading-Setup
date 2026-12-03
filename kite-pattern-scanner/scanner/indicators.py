"""Vectorised indicators on numpy arrays (no TA-lib dependency)."""
import numpy as np
import pandas as pd


def sma(x, n):
    return pd.Series(x).rolling(n, min_periods=n).mean().to_numpy(dtype=float, copy=True)


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy(dtype=float, copy=True)


def wilder(x, n):
    return pd.Series(x).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy(dtype=float, copy=True)


def rolling_max(x, n):
    return pd.Series(x).rolling(n, min_periods=n).max().to_numpy(dtype=float, copy=True)


def rolling_min(x, n):
    return pd.Series(x).rolling(n, min_periods=n).min().to_numpy(dtype=float, copy=True)


def shift(x, k=1, fill=np.nan):
    out = np.empty_like(x, dtype=float)
    if k > 0:
        out[:k] = fill
        out[k:] = x[:-k]
    else:
        out[:] = x
    return out


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    up = wilder(np.clip(d, 0, None), n)
    dn = wilder(np.clip(-d, 0, None), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = up / dn
    out = 100 - 100 / (1 + rs)
    out[dn == 0] = 100.0
    out[:n] = np.nan
    return out


def true_range(h, l, c):
    pc = shift(c)
    pc[0] = c[0]
    return np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))


def atr(h, l, c, n=14):
    out = wilder(true_range(h, l, c), n)
    out[: n - 1] = np.nan
    return out


def macd(c, fast=12, slow=26, sig=9):
    line = ema(c, fast) - ema(c, slow)
    signal = ema(line, sig)
    return line, signal


def bollinger(c, n=20, k=2.0):
    s = pd.Series(c).rolling(n, min_periods=n)
    mid, sd = s.mean().to_numpy(dtype=float, copy=True), s.std(ddof=0).to_numpy(dtype=float, copy=True)
    return mid - k * sd, mid, mid + k * sd


def supertrend(h, l, c, n=10, mult=3.0):
    """Returns direction array: +1 up-trend, -1 down-trend."""
    a = atr(h, l, c, n)
    hl2 = (h + l) / 2
    ub, lb = hl2 + mult * a, hl2 - mult * a
    size = len(c)
    fub, flb = ub.copy(), lb.copy()
    direction = np.ones(size)
    for i in range(1, size):
        if np.isnan(a[i]):
            continue
        fub[i] = ub[i] if (ub[i] < fub[i - 1] or c[i - 1] > fub[i - 1]) else fub[i - 1]
        flb[i] = lb[i] if (lb[i] > flb[i - 1] or c[i - 1] < flb[i - 1]) else flb[i - 1]
        if direction[i - 1] < 0 and c[i] > fub[i - 1]:
            direction[i] = 1
        elif direction[i - 1] > 0 and c[i] < flb[i - 1]:
            direction[i] = -1
        else:
            direction[i] = direction[i - 1]
    return direction
