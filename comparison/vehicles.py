"""Constrained nightly dispatch. All energy in Wh until the charger ledger."""
import json,sys,yaml
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint
from .blend import blend
from .experiment import study, mission, rig, site, closed, cfg
out=Path('runs/vehicles')
lab=Path.home()/'Desktop/SolarLab-72h'
profiles=lab/'SolarLab-drone/configs/robots'
ugv,uav=[yaml.safe_load((profiles/(name+'.yaml')).read_text()) for name in ('ugv_ratel_x','uav_kestrel_7')]
g,a=ugv['power'],uav['power']
flight=[json.loads(line) for line in (out/'flights.log').read_text().splitlines() if line.startswith('{')]
assert [v['row'] for v in flight]==list(range(1,41))
flight_wh=np.array([v['wh'] for v in flight])
flight_min=np.array([v['seconds']/60 for v in flight])
valid=np.array([v['ok'] for v in flight])
speed=min(rig.speed_mps,ugv['dynamics']['max_linear_mps'])
gcap=g['battery_wh']*(1-rig.reserve)
acap=a['battery_wh']*.75
perrow=2*rig.pitch_m/speed/60
drive=perrow*(g['drive_w']+g['payload_w'])/60
modes=['none','ugv','drone_standard','scout_ugv','drone_light','joint_light']
def dispatch(mode,score,allowed,scout=None,tool_wh=10,effect=1,capacity=gcap):
    # binary ground and air assignments, continuous farthest ground row
    n=40
    zero=np.zeros(n)
    unit=np.ones(n)
    ground=mode in ['ugv','scout_ugv','joint_light']
    air=mode in ['drone_standard','drone_light','joint_light']
    light=mode in ['drone_light','joint_light']
    dwell=1 if light else rig.wash_min
    wh=flight_wh+(a['hover_w']+a['payload_w'])*dwell/60+(tool_wh if light else rig.wash_wh)
    tm=flight_min+dwell
    extra=0 if scout is None else flight_min[scout]
    hi=np.r_[allowed & ground,allowed & air & valid & (wh<=acap),n]
    if hi[:-1].sum()==0:
        return [],[],0.,0.,0.
    rows=np.arange(1,n+1)
    mat=np.vstack([np.c_[np.eye(n),np.eye(n),zero],
                   np.c_[np.diag(rows),np.zeros((n,n)),-unit],
                   np.r_[zero,unit,0],np.r_[unit*rig.wash_wh,zero,drive],
                   np.r_[unit*rig.wash_min,tm,perrow]])
    rhs=np.r_[unit,zero,1,capacity,rig.night_min-extra]
    c=np.r_[rig.wash_wh-score,wh-score*effect,drive]
    sol=milp(c,integrality=np.r_[unit,unit,0],bounds=Bounds(0,hi),
             constraints=LinearConstraint(mat,-np.inf,rhs),options={'mip_rel_gap':0.0})
    assert sol.success
    gr,ar=[(np.flatnonzero(z>.5)+1).tolist() for z in np.split(sol.x[:-1],2)]
    far=max(gr,default=0)
    gw=far*drive+len(gr)*rig.wash_wh
    aw=sum(wh[j-1] for j in ar)
    mins=far*perrow+len(gr)*rig.wash_min+sum(tm[j-1] for j in ar)+extra
    assert len(ar)<=1 and not set(gr)&set(ar) and all(allowed[j-1] for j in gr+ar)
    assert gw<=capacity+1e-8 and aw<=acap+1e-8 and mins<=rig.night_min+1e-8
    return gr,ar,gw,aw,mins

def season(seed):
    w=study.world(seed,40,365,rig.pitch_m)
    assert w.route['fit'] and w.route['gap_m']>ugv['dimensions']['width_m']
    service=blend()
    shut=closed(site,40,range(365))
    clean=w.clean_ac.sum(1)*40/1000
    f=w.base['farm']
    incident=w.g.sum()*40*12*f['width_m']*f['length_m']/1000
    rows=[]
    cases=[(m,m,10,1,gcap) for m in modes]
    if sensitivity:
        cases=[cases[0],('half','joint_light',10,.5,gcap),('cost18','joint_light',18,1,gcap),
               ('reserve20','ugv',10,1,g['battery_wh']*.80)]
    for label,mode,tool,effect,cap in cases:
        obs=mission.Observer.__new__(mission.Observer)
        obs.service=service
        obs.window=np.full((40,7),np.nan)
        loss=np.zeros(41)
        washed=np.zeros(41,bool)
        logs=[]
        ar=[]
        for k in range(365):
            if effect<1 and ar:
                loss[ar]-=effect*(loss[ar]-site['residual'])
                washed[ar]=False
            loss=w.advance(loss,k,washed)
            gross=study.export(w,loss[1:],k).sum()
            gr,ar,gw,aw,mins=[],[],0.,0.,0.
            scout=None
            if mode!='none' and k<364:
                mu,sd=obs.step(w,k,(1-loss)*w.scale[k])
                d=np.clip(1-mu[1:]-1.96*sd[1:],0,.3)
                allowed=(d>=site['threshold']) & ~shut[:,k]
                value=np.maximum(d-site['residual'],0)*clean[max(0,k-6):k+1].mean()/40*min(7,364-k)
                if mode=='scout_ugv' and allowed.any():
                    eligible=allowed & valid & (flight_wh<=acap)
                    if eligible.any(): scout=int(np.argmax(np.where(eligible,d,-1)))
                gr,ar,gw,aw,mins=dispatch(mode,value*1000*rig.charge_efficiency,allowed,scout,tool,effect,cap)
                if scout is not None: aw+=flight_wh[scout]
            washed=np.zeros(41,bool)
            washed[gr+ar]=True
            assert aw<=acap+1e-8 and not washed[0] and not (washed[1:] & shut[:,k]).any()
            logs.append(dict(day=k,gross=gross,ground=gr,air=ar,scout=None if scout is None else scout+1,
                             ugv_wh=gw,drone_wh=aw,minutes=mins))
        df=pd.DataFrame(logs)
        gross=df.gross.sum()
        charge=(df.ugv_wh.sum()+df.drone_wh.sum())/(1000*rig.charge_efficiency)
        net=gross-charge
        if mode=='none': baseline=net
        df.to_json(dest/f'{label}-{seed}.jsonl',orient='records',lines=True,double_precision=15)
        rows.append(dict(seed=seed,mode=label,gross_kwh=gross,charge_kwh=charge,net_kwh=net,gain_kwh=net-baseline,
                         gain_pct=100*(net/baseline-1),net_eff_pct=100*net/incident,gross_eff_pct=100*gross/incident,
                         clean_pct=100*net/clean.sum(),incident_kwh=incident,clean_kwh=clean.sum(),
                         ugv_rows=sum(map(len,df.ground)),drone_rows=sum(map(len,df.air)),scouts=df.scout.count(),
                         max_ground_wh=df.ugv_wh.max(),max_air_wh=df.drone_wh.max(),max_min=df.minutes.max()))
        print(seed,mode,round(net-baseline,2),flush=True)
    pd.DataFrame(rows).to_csv(dest/f'{seed}.csv',index=False)

sensitivity='sensitivity' in sys.argv
dest=out/'sensitivity' if sensitivity else out
if __name__=='__main__':
    dest.mkdir(exist_ok=True)
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(season,cfg['seeds']))
    df=pd.concat([pd.read_csv(dest/f'{s}.csv') for s in cfg['seeds']])
    df.to_csv(dest/'years.csv',index=False)
    print(df.groupby('mode').mean().round(4).to_string())
