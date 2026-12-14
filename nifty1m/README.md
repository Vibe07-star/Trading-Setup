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
- Candle-pattern confirmations (section 4), including three greens with one red in an uptrend, lose
  money in every combination tested.

## 4. Candle-pattern confirmations with a +Rs 1,000 / −Rs 1,000 bracket (`patterns.py`)
Question: does a confirmation pattern such as "three green candles in an uptrend with one red in the middle"
work if every trade books +Rs 1,000 net or cuts at −Rs 1,000 net (30-minute time limit)?
Setup: 2021–2026, ATM weekly option, 1, 2 or 3 lots, entries 09:30–15:00, one position at a time, full
costs plus 0.25 points of slippage a side. Uptrend means close above the 20-candle EMA, and that EMA rising.
Downtrend setups are mirrored and buy PEs. If both the target and the stop fall within the same minute, the
stop is assumed first.

Patterns:
- **GGRG**: green, green, a smaller red that holds above the first green's open, then a green closing above
  the 2nd green.
- **GRGG**: the red second.
- **no_trend_GGRG**: GGRG without the trend filter, as a control.
- **rising_three**: a big candle, 1–3 small candles inside it, then a break of its high.
- **three_soldiers**: three strong greens, each closing higher.
- **pullback_resume**: 2–3 reds, then a green closing above the last red's high.
- **engulfing**: a red candle, then a green whose body engulfs it.
- **inside_break**: an inside bar, then a close beyond the mother bar.

| TF | Pattern | Trades/day (1 lot) | Target / stop hit (1 lot) | Avg Rs per trade, 1 / 2 / 3 lots | Avg Rs per day, 1 / 2 / 3 lots | Losing years |
|---|---|---|---|---|---|---|
| 1m | user_GGRG | 5.2 | 27% / 29% | -70 / -126 / -174 | -370 / -796 / -1,190 | 5–6 of 6 |
| 1m | user_GRGG | 6.1 | 27% / 30% | -77 / -141 / -192 | -473 / -1,070 / -1,584 | 6–6 of 6 |
| 1m | no_trend_GGRG | 6.0 | 27% / 30% | -67 / -131 / -174 | -404 / -966 / -1,415 | 6–6 of 6 |
| 1m | rising_three | 2.2 | 25% / 28% | -87 / -149 / -181 | -193 / -354 / -444 | 6–6 of 6 |
| 1m | three_soldiers | 3.8 | 29% / 31% | -52 / -118 / -162 | -194 / -517 / -749 | 6–6 of 6 |
| 1m | pullback_resume | 6.7 | 28% / 29% | -61 / -113 / -154 | -406 / -958 / -1,464 | 6–6 of 6 |
| 1m | engulfing | 8.7 | 28% / 29% | -58 / -115 / -161 | -506 / -1,374 / -2,302 | 6–6 of 6 |
| 1m | inside_break | 6.4 | 28% / 30% | -70 / -122 / -164 | -443 / -964 / -1,445 | 6–6 of 6 |
| 5m | user_GGRG | 1.6 | 27% / 28% | -53 / -117 / -147 | -84 / -191 / -242 | 6–6 of 6 |
| 5m | user_GRGG | 2.0 | 26% / 30% | -98 / -161 / -208 | -193 / -329 / -433 | 6–6 of 6 |
| 5m | no_trend_GGRG | 1.9 | 26% / 28% | -65 / -134 / -167 | -122 / -257 / -324 | 6–6 of 6 |
| 5m | rising_three | 0.4 | 25% / 26% | -76 / -151 / -257 | -29 / -58 / -100 | 5–6 of 6 |
| 5m | three_soldiers | 0.5 | 27% / 32% | -87 / -145 / -227 | -46 / -80 / -130 | 6–6 of 6 |
| 5m | pullback_resume | 1.9 | 26% / 27% | -58 / -94 / -140 | -107 / -186 / -282 | 5–6 of 6 |
| 5m | engulfing | 3.5 | 27% / 27% | -50 / -96 / -132 | -174 / -375 / -550 | 6–6 of 6 |
| 5m | inside_break | 1.8 | 26% / 30% | -81 / -131 / -162 | -149 / -254 / -320 | 6–6 of 6 |

**All 48 combinations lose money**. The best is −Rs 50 a trade. Every pattern loses in 5–6 of the 6 years,
on 1-minute and 5-minute candles alike. Adding the trend filter changes nothing: GGRG and no_trend_GGRG lose
the same. More lots make it worse, because the stop then sits only 5–8 option points away and gets hit first
more often (stop 52–61% vs target 38–42%).

Why: a symmetric ±Rs 1,000 bracket only makes money if the pattern wins more than about 50% of the time,
plus enough extra to cover costs, theta and the spread. None of these patterns shifts the odds at all:
target and stop hits come out close to even before costs.

## Files
- `load.py`: 1-minute loader
- `signals.py`: setup scan
- `model_scan.py`: ML upper bound
- `option_model.py`: Black-Scholes weekly pricing
- `walkforward.py`: option backtest
- `calib/`: real Kite option prices used for the model check

- `patterns.py`: candle-pattern confirmations with a ±Rs 1,000 bracket

Research only, not investment advice.
