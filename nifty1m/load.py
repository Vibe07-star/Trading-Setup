"""NIFTY 50 one-minute candles (Apr 2017 onward) from the public dataset github.com/technovusin/nifty50-historical-data.

Clone it with:  GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/technovusin/nifty50-historical-data
and point $NIFTY1M_DIR at its 1min folder (default /home/user/technovusin/nifty50-historical-data/1min).
"""
import glob, os
import pandas as pd

SRC = os.environ.get("NIFTY1M_DIR", "/home/user/technovusin/nifty50-historical-data/1min")
CACHE = os.environ.get("NIFTY1M_PKL", "/tmp/claude-0/s/160209672160/scratchpad/nifty1m.pkl")


def load(refresh=False):
    if os.path.exists(CACHE) and not refresh:
        return pd.read_pickle(CACHE)
    fr = [pd.read_csv(f, usecols=["Timestamp", "Open", "High", "Low", "Close"]) for f in sorted(glob.glob(f"{SRC}/*/*.csv"))]
    d = pd.concat(fr)
    d.columns = ["ts", "o", "h", "l", "c"]
    d["ts"] = pd.to_datetime(d.ts)
    d = d.drop_duplicates("ts").sort_values("ts")
    d = d[(d.ts.dt.time >= pd.Timestamp("09:15").time()) & (d.ts.dt.time <= pd.Timestamp("15:29").time())]
    d["day"] = d.ts.dt.normalize()
    d["m"] = (d.ts.dt.hour - 9) * 60 + d.ts.dt.minute - 15  # minute of session, 0 = 09:15
    d = d.reset_index(drop=True)
    d.to_pickle(CACHE)
    return d


if __name__ == "__main__":
    d = load(refresh=True)
    print(d.ts.min(), d.ts.max(), d.day.nunique(), "days", len(d), "candles")
