# Kite Pattern Scanner

Scans every liquid NSE stock through Zerodha Kite when the market opens and prints **5 intraday long picks with a buy price and a sell price**.

```
prepare (pre-market)                   scan (09:25 by default)
─────────────────────                  ───────────────────────────────────────────────────────────────
NSE instruments ─► 3y daily candles    live quotes (1 call / 500 stocks, incl. NIFTY + VIX)
 (cached, incremental, liquidity       ─► live filters: gap, VWAP, RVOL, relative strength, trigger status
  filter ≥ ₹5 cr/day)                  ─► top 25 ─► 5-min opening range structure
─► 11 technical setups on all stocks   ─► news + filings + upcoming events + P/E (parallel)
─► replay every past occurrence        ─► historical confirmation on this stock's own record
   of every setup (universe + stock)   ─► TOP 5: buy / sell / probability / expectancy
```

## Setup

```bash
pip install -r requirements.txt
export KITE_API_KEY=xxxx KITE_API_SECRET=yyyy   # from developers.kite.trade (needs a Kite Connect app)
python login.py                                   # once per trading day: tokens expire every morning
```

## Run

```bash
python run.py auto                 # 1) refresh history  2) wait for 09:25  3) scan and print top 5
python run.py auto --at 09:20 --repeat 15 --until 11:00   # rescan every 15 minutes
python run.py prepare              # just refresh the cache (good to run around 08:30)
python run.py scan                 # scan right now
```

Results print to the console and are saved to `output/picks_YYYYMMDD_HHMM.csv/.json`.

## How a pick is made

1. **Technical analysis**: on yesterday's completed daily bar, each stock is checked for
   20-day breakout on volume, 52-week high, bullish engulfing, hammer at a 10-day low, morning star,
   inside bar + NR7 in an uptrend, Bollinger squeeze breakout, EMA20/50 golden cross, MACD cross from
   below zero, Supertrend flip, and RSI(2) pullback in a 200-DMA uptrend.
2. **Live confirmation (at scan time)**: gap filter (skip more than +4% or below −2.5%), price vs VWAP, relative
   volume for the time of day, relative strength vs NIFTY, failed breakouts dropped, and
   15-minute opening range and higher lows on 5-minute candles.
3. **News and fundamentals**: Google News headlines (last 3 days, recency-weighted), NSE corporate
   filings, NSE event calendar (results or board meetings in the next 7 days are flagged as trend-setters),
   P/E vs sector P/E, and ASM/GSM surveillance. Strongly negative news vetoes a pick. Positive news boosts it.
4. **Historical confirmation**: every past occurrence of the signal (about 3 years, all liquid stocks) is
   replayed with the *same entry rule* as today. The sell target is the move the signal
   reached on about 60% of those days, in ATR units, scaled to the stock's current ATR. The stock's own track
   record on that signal is blended in (Bayesian shrink), so stocks that habitually fail the signal sink.
5. **Ranking**: expectancy × hit-probability × live strength × confluence × news, refined by the stock's own history.

### Buy price
* Breakout setups: buy-stop one tick above yesterday's high (`PENDING`). If it has already triggered,
  buy now or on a dip toward VWAP. If it has already run more than half the target, wait for a limit at VWAP (`EXTENDED`).
* RSI(2) pullback: limit at or below VWAP.

### Sell price
Buy + (historical 60%-hit target in ATRs × today's ATR), capped at the upper circuit.

## Speed
* Daily history is cached and refreshed incrementally. Illiquid names are re-checked only weekly.
* All the TA and replay work on yesterday's data runs **before the bell** on all CPU cores (about 1.5 s for 1,000 stocks).
* At scan time: 1–2 quote calls, about 25 intraday calls (3/s limit), and parallel news. A scan typically takes 15–30 s.
* Kite rate limits are respected via thread-safe limiters (historical 3/s, quote 1/s).

## Tests
```bash
python -m pytest -q     # includes an end-to-end run on 1,000 simulated stocks via a fake Kite client
```

## Notes
* No stop-loss or position sizing logic, by design.
* News sources are scraped without keys. If NSE or Google throttle you, that source is treated as neutral.
* This is a research tool, not investment advice.
