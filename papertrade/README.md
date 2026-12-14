# Paper-trading the t.me/stoxchart stock calls

Tracks the free cash-equity calls posted on the public Telegram channel **StockChart.in** (`t.me/stoxchart`)
against NSE daily prices. No real orders are placed. This is a research log, not investment advice.

## Files
| File | What it is |
|---|---|
| `fetch_channel.py` | Prints channel posts newer than the last call in `calls.csv` (public web preview, no login) |
| `calls.csv` | One row per call (first post only; reposts skipped), parsed by hand from the free-form posts |
| `papertrade.py` | Fills and exits every call on NSE bhavcopy bars; writes `trades_lenient.csv` and `trades_strict.csv` |

## Daily routine
1. `python3 papertrade/fetch_channel.py` to see new posts. Add each new call with a stock, price and target to `calls.csv`.
2. After about 18:00 IST, when NSE publishes the day's bhavcopy: `python3 -c "import sys,datetime as d; sys.path.insert(0,'screener'); import preopen_screener as p; p.bhav(d.date.today())"`
3. `python3 papertrade/papertrade.py`

## Which posts count as calls
- Kept: posts that give a stock, a price and a target ("Biocon @352 Potential 365, 1-2 days view").
- Skipped: "Keep radar" lists with no target ("Target & SL premium community"), "X% up" brag posts,
  "target achieved" posts with no earlier visible call, and the one-month "Potential 800+" post that names no stock.
- "If cross X / buy above X" calls are entered only if the trigger trades within 3 sessions.

## Rules
See the docstring of `papertrade.py`. In short: buy at the called price if it traded that day, else at the
day's VWAP. Book everything at T1. The stop is the channel's SL, or 3% below the entry when none is given.
Exit at the close when the stated horizon ends (default 3 sessions). Costs are 0.25% round trip.
Size is Rs 1,00,000 per call.

## Results: 14 Oct – 11 Dec 2026 (73 calls, 68 closed)
With daily bars I can't tell whether a stock's high came before or after the post. So the results are
shown two ways:

| | Lenient (entry-day high counts) | Strict (entry-day target needs a close above it) |
|---|---|---|
| Win rate | 69% | 63% |
| Avg win / avg loss | +1.48% / −2.21% | +1.49% / −2.08% |
| Avg per trade, after costs | +0.34% | +0.18% |
| Total P&L, Rs 1 lakh per call | Rs +23,069 | Rs +12,123 |
| Worst drawdown | Rs 9,706 | Rs 10,611 |

Open on 11 Dec: LT (3–4 month call, +5.9%), MOTILALOFS (+2.7%). Waiting for the 14 Dec bhavcopy: CENTUM @4380, CAMS @770, COROMANDEL @2038.

### Read this before trusting the numbers
- **Small edge, high win rate.** Targets sit about 1–2% away, while the implied stop is 2–3%. Wins are small and the
  losses are bigger. One gap-down (MFSL, −5.6% through its SL) wipes out about four winners.
- **The results are probably better than real trading would be.** About 31% of the post IDs in the range are
  missing from the public feed (218 of 703). They may be deleted posts, albums or service messages; the
  feed can't show which. If losing calls were deleted, the real record is worse.
- **Fill and timing.** The fill takes the called price if it traded at any time that day. That moment may have
  come before the post. Calls posted after a move, like "Bharti @1915 now 1930", are entered at the later price.
- **The full calls go to the paid group.** Free posts often say "Target & SL in premium community". Those
  posts can't be tested and are skipped.
- Two months and 68 trades is too short a period to tell skill from a rising market.

## How the channel picks its stocks (`analyze_calls.py`, `replicate_screen.py`)
Each call is compared with every liquid NSE stock (turnover >= Rs 5 cr a day, about 1,200 names) on the
same day. Only data up to the previous close is used, plus how far the stock was up when the post went out.

| Trait at the call | Median call | Market percentile |
|---|---|---|
| Up on the day when called (called price / previous close) | +1.8% (93% of calls were up) | 83 |
| 5-day / 20-day return before the call | +3.3% / +5.6% | 79 / 75 |
| Above the 20-DMA / 50-DMA / 200-DMA | 93% / 70% / 69% of calls | 78 / 77 / 71 |
| Distance below the 52-week high | −11% (only 16% within 5%) | 79 |
| Average daily range over 14 days (volatility) | 3.2% | **33**: calmer than most |
| Turnover rank | about 171 | 86 |
| Previous-day volume vs its 20-day average, delivery % | 1.06x, 48% | 74, 54: no clear signal |

The pattern: a liquid large or midcap in a sector the channel is pushing (IT, defence, financials, pharma).
The stock is in a short-term uptrend but not at a new high, and it has a calm daily range. The call goes out
between 09:15 and 11:00, after the stock has opened about +0.5% and run to about +1.8%. The called price sits
mid-range for the day. The target is a median +1.9% away, about two-thirds of a normal day's range. A stop is
given in 16 of 73 calls. "Breakout" wording appears in only 3 calls; most say "potential X", "ready for X" or
"if cross X".

### Does the selection add anything?
- **A rule can't copy it.** Buying any top-300 stock as it rises 1.5% intraday, with a +2% target, a −3% stop
  and a 3-day exit, lost 0.4–0.5% a trade over the past year. Adding the profile above as a filter made it worse
  (−0.6%), and the filter caught only 14% of the channel's actual calls. The picks look like discretionary chart
  reading, not a screen.
- **The picks beat the market average, but not the typical stock.** Each call was compared with the stocks that
  touched the same % move that day, using the call's own target, stop and horizon. The calls beat those stocks
  by +0.96% a trade on average (t = 3.9, 65 calls). About half of that comes from choosing calm stocks.
  Against stocks with similar volatility and liquidity, the edge drops to **+0.46% a trade (t = 1.9)**, which is
  borderline. The typical pick also does *worse* than the median comparable stock (38th percentile). The pick wins
  on the average only by avoiding the worst losers.
- That is a small, unproven edge: two months of data, 65 calls, and about 31% of post IDs missing from the
  public feed.
- Outcome splits (small samples): calls above the 50-DMA averaged +0.44% vs −0.03% below it. Calls after a
  volume surge the previous day (>1.5x) averaged −0.15% vs +0.48% otherwise.
