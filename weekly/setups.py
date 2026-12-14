"""Per-trade expectancy of candidate 'explosive week' setups, discovery vs test period.

Each setup: a filter at the close of day t; buy next open; exit at target / stop / 5th close (see backtest.exits).
Usage: python3 weekly/setups.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel, backtest

SPLIT = backtest.SPLIT


def setups(d):
    liq = (d.tv20 >= 2e7) & (d.c >= 30)
    vol = d.atr20 >= 0.045          # top ~30% most volatile
    return {
        "volatile (any)": liq & vol,
        "MOMO: 20d breakout + volume 2x + volatile": liq & vol & (d.hi20 > 0) & (d.vr > 2) & (d.r1 > 0.03),
        "MOMO: 52w-high breakout + volume 2x": liq & (d.hi250 > 0) & (d.vr > 2) & (d.r1 > 0.03),
        "MOMO: strong week r5>15% + volatile": liq & vol & (d.r5 > 0.15),
        "SQUEEZE breakout: squeeze<0.8 then r1>4% vol 2x": liq & (d["squeeze"] < 0.8) & (d.r1 > 0.04) & (d.vr > 2),
        "DIP: r5<-10% volatile": liq & vol & (d.r5 < -0.10),
        "DIP: r5<-10%, above 200-DMA before": liq & vol & (d.r5 < -0.10) & (d.dma200 > -0.05),
        "DIP: r1<-5% volatile": liq & vol & (d.r1 < -0.05),
        "DIP: r5<-12% & low delivery<35": liq & vol & (d.r5 < -0.12) & (d.deliv < 35),
        "CAPITULATION: r5<-15% vr>2 cpos>0.5": liq & (d.r5 < -0.15) & (d.vr > 2) & (d.cpos > 0.5),
        "DEEP VALUE: 52w-low<10% & r5<-8% volatile": liq & vol & (d.lo250 < 0.10) & (d.r5 < -0.08),
    }


def main():
    d = panel.build()
    d = d[d.o1.notna()]
    rows = []
    for name, m in setups(d).items():
        x = d[m]
        for tgt, stop in ((0.08, 0.04), (0.08, 0.06), (0.10, 0.05), (0.08, 1.0)):
            r, _ = backtest.exits(x, tgt, stop)
            r = r - backtest.COST
            for per, sel in (("disc", x.day <= SPLIT), ("test", x.day > SPLIT)):
                rr = r[sel].dropna()
                rows.append(dict(setup=name, tgt=tgt, stop=stop, per=per, n=len(rr),
                                 per_day=len(rr) / max(1, x[sel].day.nunique()),
                                 hit=(rr >= tgt - backtest.COST - 1e-9).mean(), win=(rr > 0).mean(),
                                 avg=100 * rr.mean()))
    t = pd.DataFrame(rows)
    p = t.pivot_table(index=["setup", "tgt", "stop"], columns="per", values=["n", "hit", "avg"]).round(3)
    pd.set_option("display.width", 250, "display.max_rows", 200)
    print(p.sort_values(("avg", "test"), ascending=False).to_string())


if __name__ == "__main__":
    main()
