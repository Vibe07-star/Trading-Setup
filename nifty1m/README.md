# NIFTY options on 1-minute candles: can Rs 50,000 make Rs 1,000+ a day?

Research question: buy NIFTY weekly options on 1-minute candle signals with Rs 50,000. Is there a way to
make at least Rs 1,000 a day?

## Data
- NIFTY 50 one-minute candles, Apr 2017 – Dec 2026 (2,397 sessions), from the public dataset
  github.com/technovusin/nifty50-historical-data. Checked against Kite: identical opens, highs and lows.
- India VIX daily (Yahoo `^INDIAVIX`) as the option volatility input.
- Option prices are **modelled** with Black-Scholes (spot, ATM strike, VIX, time to the weekly expiry).
  Kite serves minute data only for contracts that haven't expired yet. On real 15 Dec 2026 25600 CE/PE
  prices (11 Dec), the model's 10-minute price changes correlate 0.96 (CE) and 0.98 (PE) with the real
  ones (`calib/`). Price levels differ by about 5–10 points.
- Costs: Rs 20 per order, STT 0.1% of the sell premium, exchange 0.035%, SEBI fee, stamp, GST, plus 0.25–0.5
  option points of slippage per side. Lot size 65.

## 1. Fourteen common 1-minute setups (`signals.py`)
A typical 1-minute NIFTY move in 2026 is about 4–5 points. That's about 2–2.5 points on an ATM option.
A round trip costs about 1 option point, so a trade needs about +2 index points just to break even.

| Average NIFTY move in the signal's direction | 1 min, 2017–22 | 1 min, 2023–26 | 5 min, 2023–26 |
|---|---|---|---|
| Big candle (>2x the 20-min average range), follow | +0.73 | +0.46 | +0.15 |
| Opening-range breakout (15 min) | +0.35 | +0.40 | +0.19 |
| TWAP cross | +0.18 | +0.34 | +0.27 |
| Fade a 15-min high/low break | −0.12 | −0.03 | +0.34 |
| RSI(14) <20 buy / >80 sell | +0.26 | −0.02 | +0.18 |
| EMA 9/21 cross, 3-candle streak, previous-day high/low break, first candle, last-hour trend | ≤ ±0.5 | ≤ ±0.5 | ≤ ±0.5 |

Hit rates are 47–53%. **None clears the ~2-point break-even.**

## 2. Machine-learning upper bound (`model_scan.py`)
Gradient-boosted trees on 22 features (recent moves, position against TWAP and the day's range, opening range,
gap, RSI, EMA, time of day, expiry day). Trained on 2017–22, tested on 2023–26:

| Horizon | Top 5% most confident minutes | Top 1% |
|---|---|---|
| 1 min | +0.45 pts (51.5% hit) | +0.92 pts |
| 5 min | +1.36 pts | +3.59 pts (56.5% hit) |
| 10 min | +2.28 pts | +3.98 pts (56.8% hit) |

Only the rarest signals held for 5–10 minutes beat the break-even.

## 3. Walk-forward option backtest (`walkforward.py`)
Each year from 2021 to 2026 was traded with a model trained only on earlier years. The bot buys an ATM CE or PE
when the model is in its top 1% of confidence, and holds one position at a time.

| Setup (max 3 lots, slippage 0.25/side) | Trades/day | Avg per day | Days >= Rs 1k | Worst day | Worst drawdown | Losing years |
|---|---|---|---|---|---|---|
| **1-minute hold, top 5% (≈10 trades/day)** | 10.5 | **Rs −818** | 17% | −19,530 | −12 lakh | all |
| 1-minute hold, top 1% | 1.4 | Rs −27 | 9% | −12,202 | −1.0 lakh | 3 of 6 |
| 3-minute hold, top 1% | 0.6 | Rs +101 | 10% | −22,623 | −39,848 | 2026 |
| 5-minute hold, top 1% | 0.4 | Rs +190 | 8% | −14,079 | −22,475 | none |
| 10-minute hold, top 1% | 0.2 | Rs +244 | 7% | −17,848 | −36,366 | none |
| 10-minute, no expiry day, entries 09:30–14:30 | 0.1 | Rs +108 | 3% | −17,848 | −46,752 | 2025 |

Without the 3-lot cap (up to 10 lots), the 5–10 minute versions average Rs 450–580 a day. The worst days
are then −32k to −43k, and the drawdowns are −44k to −56k: nearly the whole capital.

**Where the profit comes from:** 60% of it comes from the 10 best days, which were event days: the 4 Jun 2024
election result, 15 May 2025, and the 1–3 Feb 2026 Budget. Expiry-day afternoons and the last 45 minutes
also contribute a large share. Those are exactly the moments where VIX-based pricing is least reliable,
because intraday IV jumps and expiry gamma aren't modelled. Remove them and the edge is small, and 2025 loses.

## Conclusion
- **Trading the 1-minute candle loses money after costs**, at any selectivity. Costs (about 1 option point a
  round trip) exceed the predictable part of a 1-minute move.
- The only positive result is rare (one trade every 3–5 days), held 5–10 minutes, and modelled. It averages
  Rs 150–250 a day on Rs 50k. Drawdowns reach half the capital, and the profit depends on a handful of event days.
- **No version reached Rs 1,000 on more than about 10% of days.**

## Files
- `load.py`: 1-minute loader
- `signals.py`: setup scan
- `model_scan.py`: ML upper bound
- `option_model.py`: Black-Scholes weekly pricing
- `walkforward.py`: option backtest
- `calib/`: real Kite option prices used for the model check

Research only, not investment advice.
