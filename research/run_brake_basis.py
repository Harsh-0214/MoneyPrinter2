"""Should the risk brake count open trades or closed trades only? (Dec 24 2026)

    python research/run_brake_basis.py      (~20 s, saved trades only, never touches MT5)

Replays run_open_drawdown.py's trades with the brake's peak / drop, sizing and emergency stop each on
equity or closed balance, then 100 reruns that each leave out a random 10% of the trades.
"""
import os, sys, time
import numpy as np, pandas as pd
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(R); sys.path[:0]=[R, R+"/research"]
import run_portfolio as rp, run_open_drawdown as od
from fxbot.profiles import load_config
from multiprocessing import Pool
# variant: (peak basis, drop basis, sizing basis, emergency-stop basis)   e=equity, b=closed balance
V={"counts open trades":"eeee","closed brake":"bbee","closed peak, open drop":"beee","old backtest":"bbbb"}
CFG=load_config("config.yaml"); T,P=od.load(); LIVE=CFG["live"]; ML=CFG["risk"]["max_leverage"]
BASE={p["symbol"]:(p.get("risk") or {}).get("risk_per_trade_pct",CFG["risk"]["risk_per_trade_pct"]) for p in CFG["pairs"]}
GRID=P["EURUSD"].index[P["EURUSD"].index>="2021"]; MK=GRID.as_unit("ns").asi8
PX={s:c.reindex(GRID,method="ffill").to_numpy() for s,c in P.items()}
E0=np.array([P[r.market].asof(r.entry_time) if r.market in P else np.nan for r in T.itertuples()])
ROWS=list(T.itertuples())
def run(mode, keep=None, brake=None, start=50000.):
    pk,dr,sz,em=mode; brake=LIVE["risk_brake"] if brake is None else brake
    idx=range(len(ROWS)) if keep is None else np.flatnonzero(keep)
    ev=sorted([(ROWS[i].exit_time.value,0,i) for i in idx]+[(ROWS[i].entry_time.value,1,i) for i in idx])
    bal=pe=pb=start; op={}; k=0; q=[]; braked=n=stop=0
    def pl(j):
        s=0.
        for i,(rk,_) in op.items():
            r=ROWS[i]
            if r.market in PX: s+=max(-1.1,r.side*(PX[r.market][j]/E0[i]-1)*r.lev_per_1pct*100)*rk
        return s
    for ts,kind,i in ev:
        while k<len(MK) and MK[k]<=ts:
            x=bal+pl(k); q.append(x); pe=max(pe,x); k+=1
        r=ROWS[i]
        if kind==0:
            if i in op: bal+=r.r_multiple*op.pop(i)[0]; pb=max(pb,bal)
            continue
        eq=bal+pl(min(max(k-1,0),len(MK)-1)); val={"e":eq,"b":bal}; pv={"e":pe,"b":pb}
        if (1-val[em]/pv[em])*100>=LIVE["max_drawdown_pct"]: stop+=1; continue
        dd=(1-val[dr]/pv[pk])*100; s=val[sz]
        risk=min([BASE[r.market]]+[b for a,b in brake if dd>=a]); 
        if sum(v[0] for v in op.values())/s*100+risk>LIVE["max_open_risk_pct"]: continue
        rate,lev=rp.MARGIN_RATE[r.market],r.lev_per_1pct*risk
        room=LIVE["max_margin_used_pct"]/100-sum(v[1] for v in op.values())/s
        if room<=1e-6: continue
        n+=1; braked+=risk<BASE[r.market]
        f=min(1.,ML/lev,room/(lev*rate)); op[i]=(risk*f/100*s,lev*f*rate*s)
    q=pd.Series(q,index=GRID[:len(q)]); d=(q/q.cummax()-1)*100; m=(q.index[-1]-q.index[0]).days/30.44
    return dict(month=((bal/start)**(1/m)-1)*100,end=round(bal),worst=d.min(),on=d.idxmin().date(),t12=(d<-12).mean()*100,t20=(d<-20).mean()*100,
      braked=100*braked/n,trades=n,stopped=stop),q
def job(seed):
    k=np.random.default_rng(seed).random(len(ROWS))>.10
    return [(lambda o:(o["month"],o["worst"]))(run(V[v],k)[0]) for v in V]
if __name__=="__main__":
    print(len(T),T.exit_time.max(),"brake",LIVE["risk_brake"],"stop",LIVE["max_drawdown_pct"])
    chk=od.replay(T,P,CFG,True),od.replay(T,P,CFG,False); print("reference",chk)
    out={};ye={}
    t=time.time()
    for v,m in V.items(): out[v],q=run(m); ye[v]=q.groupby(q.index.year).last().round()
    b=LIVE["risk_brake"]
    for sh in (2,4,6): out[f"live, brake {sh} pts later"]=run("eeee",brake=[[a+sh,x] for a,x in b])[0]
    out["no brake"]=run("eeee",brake=[])[0]
    pd.set_option("display.width",220); print(pd.DataFrame(out).T.to_string()); print(pd.DataFrame(ye).to_string()); print("sec",time.time()-t,flush=True)
    with Pool(4) as p: a=np.array(p.map(job,range(100)))
    for j,v in enumerate(V):
        d=a[:,j]-a[:,0]
        print(f"{v:24} month med {np.median(a[:,j,0]):.2f} worst med {np.median(a[:,j,1]):.1f} bad5% {np.percentile(a[:,j,1],5):.1f} | vs live: month {np.median(d[:,0]):+.2f} (5-95% {np.percentile(d[:,0],5):+.2f}..{np.percentile(d[:,0],95):+.2f}) better {np.mean(d[:,0]>0):.0%}; deeper drop {np.mean(d[:,1]<-.05):.0%}, med {np.median(d[:,1]):+.1f}")
