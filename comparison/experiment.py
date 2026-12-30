"""Matched wash-only controller test on the existing v2 SolarLab years."""
import json, time, sys
import numpy as np
import pandas as pd
from .models import OUT, service
from vesper import study, mission
from vesper.planner import Block, closed, evaluate, solve, pack

cfg=json.load(open('configs/v2.json'))
rig=study.Rig.read(cfg['rig'])
site=cfg['site']
base=pd.read_csv('results/v2/summary.csv').set_index(['seed','policy'])

def run(name,policy,seed,svc,w):
    t=time.monotonic()
    obs=mission.Observer.__new__(mission.Observer)
    obs.service=svc
    obs.window=np.full((w.n-1,7),np.nan)
    b=study.season(w,site)
    wash=np.zeros(b.shape,bool)
    loss=np.zeros(w.n)
    gross=spent=0.
    errors=[]; times=[]; hits=[]
    for k in range(w.d):
        loss=w.advance(loss,k,np.r_[False,wash[:,k-1]] if k else np.zeros(w.n,bool))
        if k:
            gross+=study.export(w,loss[1:],k).sum()
        x,u=obs.step(w,k,(1-loss)*w.scale[k])
        errors.append(x[1:]-1+loss[1:])
        hits.append(abs(errors[-1])<=1.96*u[1:])
        n,T=w.n-1,min(7,w.d-1-k)
        if T==0: break
        shut=closed(site,n,range(k,k+T))
        d=np.clip(1-x[1:],0,.3)
        if policy in ('threshold','risk'):
            if policy=='risk': d=np.maximum(0,1-(x[1:]+1.96*u[1:]))
            ids=pack(np.argsort(-d,kind='stable'),rig,(d>=site['threshold'])&~shut[:,0])
            wash[ids,k]=True
        elif policy=='mpc7' or k%7==0:
            clean=float(study.export(w,np.zeros(1),np.arange(max(0,k-6),k+1)).mean())
            block=Block(d,np.full((n,T),site['dust_per_day']),np.zeros(T,bool),shut,
                        lambda deficit,t: clean*deficit,site['residual'],site['worst'])
            start=time.monotonic()
            schedule,info=solve(block,rig,site['time_limit'])
            times.append(time.monotonic()-start)
            assert info['label']=='optimal' and not evaluate(block,rig,schedule)['violations']
            count=1 if policy=='mpc7' else T
            wash[:,k:k+count]=schedule[:,:count]
        spent+=rig.kwh(rig.use((np.flatnonzero(wash[:,k])+1).tolist(),[])[1])
    e=evaluate(b,rig,wash)
    clean=study.export(w,np.zeros(1),np.arange(1,w.d)).sum()*n
    mismatch=max(abs(clean-gross-e['loss']),abs(spent+e['loss']-e['total']))
    val=base.loc[(seed,'none'),'total_kwh']-e['total']
    capture=val/base.loc[(seed,'oracle'),'value_kwh']
    assert not e['violations'] and mismatch<=1e-9 and capture<=1+1e-9
    if name=='fusion' and policy in ('threshold','risk'):
        assert abs(val-base.loc[(seed,policy),'value_kwh'])<1e-9
    key=f'{name}-{policy}-{seed}'
    np.savez_compressed(OUT/(key+'.npz'),wash=wash,errors=errors,hits=hits)
    row=dict(model=name,policy=policy,seed=seed,mae_pp=np.mean(np.abs(errors))*100,
             coverage=np.mean(hits),net_kwh=val,capture=capture,robot_kwh=spent,washes=int(wash.sum()),
             violations=int(e['violations']),ledger_error=mismatch,solves=len(times),max_s=max(times,default=0),
             elapsed_s=time.monotonic()-t)
    tmp=OUT/(key+'.tmp')
    tmp.write_text(json.dumps(row,allow_nan=False))
    tmp.replace(OUT/(key+'.json'))
    print(key,round(val,3),flush=True)

if __name__=='__main__':
    seed=int(sys.argv[1])
    w=study.world(seed,40,365,rig.pitch_m)
    for name in ('fusion','mlp'):
        svc=service(name)
        for p in ('threshold','risk','weekly','mpc7'):
            run(name,p,seed,svc,w)
