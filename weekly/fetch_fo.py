"""Download NSE F&O daily bhavcopy (UDiFF format) and keep stock options + stock futures, nearest 2 expiries.

Saves one compact pickle per month in $FO_DIR (default: scratchpad/fo). Re-running skips days already saved.
Usage: python3 weekly/fetch_fo.py 2024-01-01 2026-12-31
"""
import io, os, sys, time, zipfile
import datetime as dt
import pandas as pd, requests

FO = os.environ.get("FO_DIR", "/tmp/claude-0/s/160209672160/scratchpad/fo")
URL = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
KEEP = {"TradDt": "day", "TckrSymb": "sym", "FinInstrmTp": "kind", "XpryDt": "expiry", "StrkPric": "strike",
        "OptnTp": "opt", "OpnPric": "open", "HghPric": "high", "LwPric": "low", "ClsPric": "close",
        "SttlmPric": "settle", "UndrlygPric": "spot", "OpnIntrst": "oi", "TtlTradgVol": "vol",
        "TtlTrfVal": "value", "NewBrdLotQty": "lot"}
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"})


def one(day):
    for a in range(3):
        try:
            r = S.get(URL.format(day), timeout=30)
            break
        except requests.RequestException:
            time.sleep(3 * (a + 1))
    else:
        return None
    if r.status_code != 200 or r.content[:2] != b"PK":
        return None
    z = zipfile.ZipFile(io.BytesIO(r.content))
    x = pd.read_csv(z.open(z.namelist()[0]), usecols=list(KEEP))
    x = x[x.FinInstrmTp.isin(["STO", "STF"])].rename(columns=KEEP)
    x["day"] = pd.to_datetime(x.day)
    x["expiry"] = pd.to_datetime(x.expiry)
    exps = sorted(x.expiry.unique())[:2]
    x = x[x.expiry.isin(exps)]
    # Strikes within 15% of the underlying are all a weekly trade would ever touch.
    x = x[(x.kind == "STF") | ((x.strike / x.spot - 1).abs() <= 0.15)].drop(columns="value")
    for c in ["strike", "open", "high", "low", "close", "settle", "spot"]:
        x[c] = x[c].astype("float32")
    for c in ["kind", "opt", "sym"]:
        x[c] = x[c].astype("category")
    return x


def main():
    a, b = (pd.Timestamp(s).date() for s in sys.argv[1:3])
    os.makedirs(FO, exist_ok=True)
    month, buf = None, []

    def flush():
        if month and buf:
            f = os.path.join(FO, f"{month}.pkl")
            old = [pd.read_pickle(f)] if os.path.exists(f) else []
            pd.concat(old + buf).drop_duplicates(["day", "sym", "kind", "expiry", "strike", "opt"]).to_pickle(f)

    done = set()
    for f in os.listdir(FO):
        if f.endswith(".pkl") and len(f) == 10:
            done |= set(pd.read_pickle(f"{FO}/{f}").day.dt.date.unique())
    d = a
    while d <= b:
        m = f"{d:%Y%m}"
        if m != month:
            flush()
            month, buf = m, []
        if d.weekday() < 5 and d not in done:
            x = one(d)
            if x is not None and len(x):
                buf.append(x)
        d += dt.timedelta(1)
    flush()


if __name__ == "__main__":
    main()
