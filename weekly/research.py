"""Research behind weekly_screener.py: which weekly setups make money after costs on NSE, 2023-2026?

Discovery period 2023-24, test period 2025-26. Prints the setup x exit grid, then the Rs 50k portfolio
backtest of Setup A (and A+B with the argument B).
Needs bhavcopy history from 2023: screener/cache (2024+) plus compact 2023 pickles in HIST_DIR.
Usage: python3 weekly/research.py [B]
"""
import os, sys, pickle, pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data, sim

d = data.daily()
w = data.weekly(d)
x = w[w.liquid & w.nx_o.notna() & (w.n >= 3)].copy().reset_index(drop=True)
bars = sim.next_bars(d, x[["sym", "wk"]], hold=5)
x['yr']=x.wk.dt.year
U=(x.rank_tv<=500)&(x.raw_close>=50)
S={
 'S1 momentum leader near 3m high': (U&(x.vs_dma50>0)&(x.from_hi60>=-0.03)&(x.r13w>0.25), x.rs4w),
 'S2 volume breakout 60d high':     (U&(x.from_hi60>=-0.01)&(x.vol_ratio>=2)&(x.pos_in_week>=0.7), x.vol_ratio),
 'S3 vol expansion strong close':   (U&(x['squeeze']>=1.5)&(x.rs1w>=0.05)&(x.pos_in_week>=0.8)&(x.vs_dma200>0), x.rs1w),
 'S4 market selloff rebound':       (U&(x.mkt_r1w<=-0.03)&(x.vs_dma200>0), -x.r1w),
 'S5 dip in uptrend':               (U&(x.r1w<=-0.10)&(x.vs_dma200>0.10), -x.r1w),
 'S6 delivery accumulation':        (U&(x.deliv_ratio>=1.5)&(x.r1w>=0.03)&(x.pos_in_week>=0.7), x.deliv_ratio),
 'S7 52w high + volume':            (U&(x.new_hi250==1)&(x.vol_ratio>=1.5)&(x.pos_in_week>=0.7), x.r4w),
}
K=3
exits=[(s,t,tr) for s in (0.03,0.05,0.08) for t in (None,0.08,0.12) for tr in (None,0.05)]
rows=[]
for name,(m,score) in S.items():
    idx=np.flatnonzero(m.values)
    sel=x.iloc[idx].assign(score=score.values[idx]).sort_values(['wk','score'],ascending=[True,False]).groupby('wk').head(K)
    ii=sel.index.values
    b={k:v[ii] for k,v in bars.items()}
    for s,t,tr in exits:
        r,_=sim.simulate(b,stop=s,target=t,trail=tr)
        sel2=sel.assign(r=r).dropna(subset=['r'])
        for per,yrs in (('train',[2023,2024]),('test',[2025,2026])):
            q=sel2[sel2.yr.isin(yrs)]
            wk=q.groupby('wk').r.mean()  # equal weight among picks that week
            allw=x[x.yr.isin(yrs)].wk.nunique()
            rows.append([name,s,t,tr,per,len(q),q.r.mean()*100,(q.r>0).mean()*100,wk.sum()/allw*100,len(wk)/allw*100])
R=pd.DataFrame(rows,columns=['setup','stop','tgt','trail','per','n','avg%','win%','avg_wk_port%','wks_active%'])
P=R.pivot_table(index=['setup','stop','tgt','trail'],columns='per',values=['n','avg%','avg_wk_port%'],dropna=False).round(2)
P=P.sort_values(('avg%','train'),ascending=False)
pd.set_option('display.width',250); print(P.head(30).to_string())
print(); print(P.groupby(level=0).first().sort_values(('avg%','train'),ascending=False).to_string())

# ---------------- portfolio backtest
U=(x.rank_tv<=500)&(x.raw_close>=50)&x.nx_o.notna()
A=U&(x.mkt_r1w<=-0.03)&(x.vs_dma200>0)&(x.rs1w<0)
B=U&(x.deliv_ratio>=1.5)&(x.r1w>=0.03)&(x.pos_in_week>=0.7)&(x.r26w>0)
ra,_=sim.simulate(bars,stop=.08,trail=.05); rb,_=sim.simulate(bars,stop=.05,trail=.05)
x['ra']=ra; x['rb']=rb
pa=x[A].sort_values(['wk','r1w']).groupby('wk').head(5).assign(r=lambda q:q.ra,setup='A rebound')
pb=x[B].sort_values(['wk','deliv_ratio'],ascending=[True,False]).groupby('wk').head(3).assign(r=lambda q:q.rb,setup='B delivery')
p=pd.concat([pa]+([pb] if 'B' in sys.argv else [])).dropna(subset=['r'])
p=p.sort_values(['wk','setup']).groupby('wk').head(5)
CAP=50000
wk=p.groupby('wk').agg(r=('r','mean'),n=('r','size'),setups=('setup',lambda s:','.join(sorted(set(s)))))
wk['pnl']=CAP*wk.r
allw=pd.Index(sorted(x.wk.unique()))
full=wk.reindex(allw).fillna({'pnl':0,'n':0})
eq=full.pnl.cumsum()
print('weeks total',len(allw),' weeks traded',len(wk))
print('P&L by year (Rs, fixed 50k):'); print(full.groupby(full.index.year).pnl.agg(['sum','count']).assign(traded=wk.groupby(wk.index.year).size()).round(0).to_string())
print('per traded week: mean Rs %.0f median %.0f  win weeks %.0f%%  best %.0f worst %.0f'%(wk.pnl.mean(),wk.pnl.median(),100*(wk.pnl>0).mean(),wk.pnl.max(),wk.pnl.min()))
print('weeks with >= Rs5000:',(wk.pnl>=5000).sum(),' >= Rs10000:',(wk.pnl>=10000).sum())
print('max drawdown Rs', round((eq.cummax()-eq).max()))
print('avg per calendar week Rs %.0f'%full.pnl.mean())
print(p.groupby('setup').r.agg(['count','mean']).round(4))
for lev in (2,4):
    print(f'with {lev}x margin (MTF interest ~0.04%/day ignored): avg/calendar week Rs {lev*full.pnl.mean():.0f}, worst week Rs {lev*wk.pnl.min():.0f}, max DD Rs {lev*(eq.cummax()-eq).max():.0f}')
