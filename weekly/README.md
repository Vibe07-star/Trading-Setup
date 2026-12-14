# Hunting for +8% weeks (goal: Rs 5–10k a week from Rs 50k)

Data: NSE bhavcopy, Jan 2024 to Dec 2026 (727 sessions), EQ stocks trading at least Rs 2 cr a day and priced
at least Rs 30. Each signal is read at the close; the trade is bought at the next open and held up to
5 sessions. Rules were chosen on data up to Dec 2025 ("disc") and checked on 2026 ("test").

| Script | What it does |
|---|---|
| `panel.py` | Builds features and 5-day forward paths (prices adjusted via NSE prev_close) |
| `explore.py` | Hit rate of a +8% high within 5 sessions, by decile of each feature |
| `setups.py` | Per-trade expectancy of 11 setups × 4 target/stop pairs |
| `backtest.py` | Portfolio on Rs 50k: slots, compounding, weekly P&L, costs 0.25% round trip |

## Findings
1. **+8% weeks are common.** 17% of stock-weeks touch +8% at some point. But 43% also touch −4% within
   the same 5 sessions. The best predictor of a +8% touch is volatility: 3% of the calmest stocks touch it,
   against 33% of the most volatile tenth. That predicts the *size* of the move, not its direction.
2. **Breakout and momentum entries lost money in both periods.** These include 20-day breakouts on 2x
   volume, 52-week-high breakouts, volatility-squeeze breakouts and stocks already up 15%+ in a week.
   Results ranged from −0.1% to −1% a trade with a target of +8% or +10%.
3. **Buying the dip looked good per signal and failed as a portfolio.** The best setup was a volatile stock
   within 10% of its 52-week low after falling more than 8% in a week. It averaged +2.1% (disc) and +1.2%
   (test) a signal. But 94% of that profit came from 10 market-wide crash days. On an ordinary day the setup
   lost (−0.3% average). On Rs 50k with 1–5 positions it lost 40–90%.
4. **The one repeatable edge is a crash-rebound basket.** On a day when 30+ liquid stocks hit the dip setup
   at once, buy 5 of them (r5 between −20% and −8%, the most liquid first) and exit at +8% or after 5 days.
   That happened 10 times in 3 years. It made Rs +1,167 per event on Rs 50k and won 80% of the time.
   About Rs 4–8k a **year**.

No setup tested here comes close to Rs 5k a week on Rs 50k (10% a week).
