# Weekly swing setup: research for "Rs 5–10k a week from Rs 50k"

Goal: find stocks that gain 8%+ in a week before it happens, and turn that into a weekly setup for Rs 50,000.
Data: every NSE EQ/BE stock, daily bhavcopy, Jan 2023 – Dec 2026 (973 sessions, 203 weeks). Prices are
adjusted for splits and bonuses. Setups were found on 2023–24 and checked on 2025–26.
Costs: 0.25% round trip (Zerodha delivery). Stops are simulated day by day; if a stop and a target fall in the
same day, the stop is assumed first.

## 1. How common are 8% weeks?
Among liquid stocks (>= Rs 5 cr a day, price >= 50):
- 7.1% close a week (Monday open to Friday close) up >= 8%. That is about 60–80 stocks in a typical week.
- 16% touch +8% at some point during the week.
- About as many fall 8% or more.

## 2. What comes before them (2023–24, by decile)
| Signal at Friday close | Chance of an 8% week: lowest decile → highest | Catch |
|---|---|---|
| Volatility (20-day average range) | 1.4% → 13.0% | The strongest predictor, but the chance of a −8% week rises just as much |
| 4–26 week momentum, above 50/200-DMA | ~5% → ~12% | Same: bigger moves both ways; average next week ≈ 0 |
| Volume surge this week | 7.6% → 8.8% | Weak |
| Delivery % this week vs usual | flat | High delivery: lower downside, slightly higher average |
| Market fell sharply this week | average next week +1.4% in the worst decile | Real, but rare |

**Picking stocks that make big moves is easy. Picking the direction is the hard part.**

## 3. Setups tested (top 3 a week, same exits for all)
| Setup | 2023–24 avg/trade | 2025–26 avg/trade |
|---|---|---|
| Momentum leader near 3-month high | −0.79% | −0.33% |
| Volume breakout to 60-day high | +0.13% | −0.30% |
| Volatility expansion + strong close | −0.27% | −1.01% |
| 52-week high + volume | −0.88% | −0.02% |
| Dip in uptrend (−10% week, above 200-DMA) | −0.55% | −0.09% |
| **Delivery spike** (delivery 1.5x usual, +3% week, strong close) | **+1.63%** | **+0.79%** |
| **Market-selloff rebound** | −0.05% (only 18 trades) | **+0.51%** |

A linear ranking model on all 21 signals did no better: top 1% of stocks earned +0.2–0.6% a week.
The popular chart setups (breakouts, 52-week highs, momentum) lose money after costs on this data.

## 4. The setup that held up: market-selloff rebound (`weekly_screener.py`, Setup A)
- **Trigger:** the median liquid stock fell >= 3% this week.
- **Picks:** top-500 stocks by turnover, above the 200-DMA, that fell more than the market. Take the 5 worst.
- **Trade:** buy Monday open; 8% stop, then trail 5% under each close; sell Friday close.

| Rs 50,000, no leverage | 2023 | 2024 | 2025 | 2026 YTD |
|---|---|---|---|---|
| Weeks traded | 1 | 5 | 6 | 7 |
| P&L (Rs) | −202 | +756 | +1,808 | +12,110 |

The rebound setup averaged +1.52% per trade over 95 trades. Per traded week it made Rs +762 on average
(median Rs +514), and 58% of those weeks were winners. The best week was Rs +6,585 and the worst Rs −5,005.
Only 1 week made Rs 5,000 or more. Worst drawdown: Rs 5,208.

Setup B (delivery spike) added little in the portfolio test (+0.48%/trade, 38 trades) and made the
drawdown worse (Rs 16,050 combined). Treat it as a watchlist, not a trade.

## 5. What Rs 5–10k a week from Rs 50k needs
That is 10–20% a week. The best setup found makes about 1.5% a week, and only about 5 weeks a year.
- **Leverage (MTF):** 4x margin scales both sides. About Rs 285 per calendar week, a worst week of
  −Rs 20,000 and a worst drawdown of −Rs 20,800. That is 40% of the capital, before interest.
- **Concentration:** 1 stock instead of 5 raises the swings, not the average.

I couldn't find a setup in four years of NSE data that delivers 10–20% a week. Many stocks do make that much
in a given week, but nothing knowable on Friday picks them reliably. The odds of a big loss rise just as fast.

## 6. Round 2: daily setups — the opening gap reversal (`daily_scan.py`, `gap_reversal.py`, `intraday_check.py`)
Data extended to Oct 2021 – Dec 2026 (1,263 sessions). 17 short-horizon signals were tested on 2023–24 and checked
on 2021–22 and 2025–26. Breakouts, volume spikes, +5%/+10% movers and "dip in uptrend" all lose after costs.
One pattern held in every period: **stocks that open far from the rest of the market snap back in the first hour.**

| Buy/short at the open, exit at the close, after 0.10% costs | 2021–22 | 2023–24 | 2025–26 |
|---|---|---|---|
| Long: opened >2% below the market's median gap | +0.82% | +0.69% | +0.70% |
| Short: opened >2% above the market's median gap | +1.04% | +0.77% | +0.44% |

**The whole edge is in the first hour.** Yahoo hourly bars, Dec 2024 – Dec 2026, top-500 stocks, 3,728 trades:

| Gross % per trade | open → 10:15 | 10:15 → 15:15 | open → 15:15 |
|---|---|---|---|
| Long (gap-down) | +0.49 | −0.13 | +0.36 |
| Short (gap-up) | +0.66 | +0.03 | +0.70 |

So the trade only works if you get the **pre-open auction price** (an order placed 09:00–09:07 fills at the
open). Anyone entering after 10:15 gets nothing. It is also mostly a stock ranked 200–500 by turnover effect.
In the 200 most liquid stocks the long side is near zero.

### Rs 50,000 MIS book: 5 long + 5 short, enter in the pre-open, exit 10:15 (Dec 2024 – Dec 2026)
Costs: Zerodha MIS charges plus 0.05% slippage each side.

| | 3x leverage (Rs 1.5 lakh exposure) | 5x leverage (Rs 2.5 lakh) |
|---|---|---|
| Average week | Rs +2,019 | Rs +3,365 |
| Median week | Rs +1,876 | Rs +3,127 |
| Weeks >= Rs 5,000 / winning weeks | 17% / 71% | 32% / 71% |
| Worst week / best week | Rs −3,863 / +11,954 | Rs −6,438 / +19,923 |
| Worst drawdown | Rs −14,013 | Rs −23,355 |
| 2026 YTD (49 weeks) | Rs +56,736 (≈1,160/week) | Rs +94,560 (≈1,930/week) |

Exiting at 15:15 or at the close instead of 10:15 earns less and roughly doubles the worst week.

Variants (whole 2021–26 sample, close exit, 5x): short side only earns more but its drawdown is 2x as large.
Wider gap thresholds (3–4%) earn less. Stops at 3–5% change little. With 0.2% slippage a side, 2026 is about flat.
**Stock options on the same signals lose 6–10% per trade** (2024–26, ATM, nearest expiry): F&O stocks have
little gap edge, and theta plus the post-gap IV crush eat the rest.

### Risks you must check before using real money
1. **Fill at the auction price.** The backtest assumes your pre-open order fills at the official open. Run
   `gap_reversal_screener.py --review DATE` every day you paper-trade and compare your fill with the open.
2. **MIS margin.** Many midcaps get less than 5x and some are blocked for MIS shorts. Size at 3x.
3. **Circuit locks.** About 2% of shorts closed locked at the upper circuit (average −6.8%); a locked short
   can't be covered. Keep a 5% SL-M on every position as disaster protection.
4. **Decay.** The edge is weaker in 2026 than in 2021–25. Stop if a rolling 2-month window is negative.

### Daily routine
- 09:00–09:06: `python3 weekly/gap_reversal_screener.py --capital 50000 --lev 3 --watch`
- Before ~09:07: place the BUY and SELL rows as MIS market orders (they fill in the auction).
- 10:15: exit everything.
- After 18:00: `python3 weekly/gap_reversal_screener.py --review YYYY-MM-DD` to check your fills.

## Files
- `data.py`: daily panel and weekly feature table
- `sim.py`: day-by-day stop, target and trailing exits
- `research.py`: the tables above
- `weekly_screener.py`: run Friday evening
- `fetch_history.py`: 2023 history
- `daily_scan.py`: 17 short-horizon signals across 2021–26
- `gap_reversal.py`: two-sided gap-reversal MIS portfolio backtest
- `intraday_check.py`, `fetch_hourly.py`: hourly re-pricing (10:15 / 15:15 exits)
- `fetch_fo.py`: NSE F&O bhavcopy (stock options test)
- `gap_reversal_screener.py`: live pre-open screener for the gap reversal

Research tool, not investment advice. Paper-trade first.
