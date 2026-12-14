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
