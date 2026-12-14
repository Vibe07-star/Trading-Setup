"""Download 2023 NSE bhavcopies into compact monthly pickles (HIST_DIR) for weekly/research.py."""
import datetime as dt, io, os, time, requests, pandas as pd
OUT = os.environ.get("HIST_DIR", "/tmp/claude-0/s/160209672160/scratchpad/hist"); os.makedirs(OUT, exist_ok=True)
URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{:%d%m%Y}.csv"
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
d, end = dt.date(2023, 1, 2), dt.date(2023, 12, 31)
buf, month, n = [], None, 0
def flush():
    if buf:
        pd.concat(buf).to_pickle(f"{OUT}/{month}.pkl")
while d <= end:
    if month and d.strftime("%Y%m") != month:
        flush(); buf = []
    month = d.strftime("%Y%m")
    if d.weekday() < 5 and not os.path.exists(f"{OUT}/{month}.pkl"):
        for a in range(3):
            try:
                r = S.get(URL.format(d), timeout=20); break
            except Exception:
                time.sleep(2 * (a + 1))
        else:
            r = None
        if r is not None and r.status_code == 200 and r.text.startswith("SYMBOL"):
            x = pd.read_csv(io.StringIO(r.text), skipinitialspace=True)
            x.columns = [c.strip() for c in x.columns]
            x = x[x.SERIES.str.strip().isin(["EQ", "BE"])]
            if pd.to_datetime(str(x.DATE1.iloc[0]).strip(), format="%d-%b-%Y").date() == d:
                buf.append(x[["SYMBOL", "SERIES", "DATE1", "PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE",
                              "CLOSE_PRICE", "AVG_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS", "DELIV_PER"]])
                n += 1
    d += dt.timedelta(1)
flush()
print("days", n)
