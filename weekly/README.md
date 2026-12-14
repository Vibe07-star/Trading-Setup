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

## Files
- `data.py`: daily panel and weekly feature table
- `sim.py`: day-by-day stop, target and trailing exits
- `research.py`: the tables above
- `weekly_screener.py`: run Friday evening
- `fetch_history.py`: 2023 history

Research tool, not investment advice. Paper-trade first.
