"""Console table + CSV/JSON output of the final picks."""
import datetime as dt
import json

import pandas as pd

from . import config as C


def show(picks, market):
    now = dt.datetime.now()
    print("\n" + "=" * 100)
    print(f" TOP {len(picks)} PICKS  {now:%d-%b-%Y %H:%M}   |  {market}")
    print("=" * 100)
    rows = []
    for i, p in enumerate(picks, 1):
        h, n = p.hist, p.news
        print(f"\n#{i} {p.symbol:<12} {p.name[:40]}")
        print(f"   BUY  {p.buy:>10.2f}    SELL {p.sell:>10.2f}    (+{p.target_pct:.2f}%)    LTP {p.ltp:.2f}   [{p.status}]")
        print(f"   signal: {p.primary}  |  all setups: {', '.join(p.setups)}")
        own = f"{h.n_stock} own trades, own hit {h.hit_stock:.0%}" if h.n_stock else "no own history of this signal"
        print(f"   history: hit-target prob {h.hit_rate:.0%} | expectancy {p.exp_pct:+.2f}%/trade | "
              f"{h.n_pool} universe trades | {own}")
        if n is not None:
            fund = f"P/E {n.pe:.1f} vs sector {n.sector_pe:.1f}" if n.pe == n.pe else "P/E n/a"
            print(f"   news sentiment {n.sentiment:+.2f} | {fund} | {n.industry}")
            for age, sc, title, src in sorted(n.headlines, key=lambda x: x[0])[:3]:
                print(f"     - [{age:4.0f}h {sc:+.1f}] {title[:85]}")
            for d, sc, text in n.filings[:2]:
                print(f"     - [filing {d[:11]} {sc:+.1f}] {text[:80]}")
        if p.notes:
            print("   notes: " + " | ".join(p.notes))
        rows.append({
            "rank": i, "symbol": p.symbol, "name": p.name, "buy": p.buy, "sell": p.sell,
            "target_pct": round(p.target_pct, 2), "ltp": p.ltp, "status": p.status,
            "signal": p.primary, "setups": ",".join(p.setups), "hit_rate": round(h.hit_rate, 3),
            "expectancy_pct": round(p.exp_pct, 3), "own_trades": h.n_stock, "universe_trades": h.n_pool,
            "news_sentiment": round(n.sentiment, 2) if n else None,
            "events": "; ".join(n.events) if n else "", "score": round(p.score, 4),
            "notes": " | ".join(p.notes),
        })
    print("\n" + "=" * 100)
    C.OUTPUT_DIR.mkdir(exist_ok=True)
    stem = C.OUTPUT_DIR / f"picks_{now:%Y%m%d_%H%M}"
    pd.DataFrame(rows).to_csv(f"{stem}.csv", index=False)
    with open(f"{stem}.json", "w") as fh:
        json.dump({"generated": now.isoformat(), "market": market, "picks": rows}, fh, indent=2, default=str)
    print(f"saved {stem}.csv / .json")
    return rows
