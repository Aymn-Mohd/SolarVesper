"""Fixed cleaning benchmarks. No SR, power, forecast or weather enters dispatch."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from vesper import study
from vesper.planner import closed
from solar import control

cfg=json.loads(Path('configs/v2.json').read_text())
rig=study.Rig.read(cfg['rig'])
root=Path('runs/standard')
blocks=closed(cfg['site'],40,range(365))
flight={v['row']:v for v in map(json.loads,Path('runs/vehicles/flights.log').read_text().splitlines()[1:])}
assert len(flight)==40 and all(v['ok'] for v in flight.values())
needed={i:v['wh']+rig.wash_wh+155*rig.wash_min/60 for i,v in flight.items()}
assert min(needed.values())>31.1*.75

class Accessible(control.Budget):
    def __init__(self,w,k):
        super().__init__(w)
        self.k=k
    def add(self,i,kind):
        return not blocks[i-1,self.k] and super().add(i,kind)

def ground(ids):
    t=2*max(ids,default=0)*rig.pitch_m/rig.speed_mps/60
    return t+len(ids)*rig.wash_min, t*70/60+len(ids)*rig.wash_wh

def calendar(w,mode):
    period=int(mode.split('_')[-1])
    # Absolute due dates. A delayed visit does not reset the calendar.
    due=1+np.arange(40)*period//40
    for k in range(w.d):
        ids=[]; air=[]; minutes=wh=charge=0.
        if mode=='native_30':
            b=Accessible(w,k)
            ids=control.plan(w,k,'fixed',np.ones(41),None,None,b)
            wh,minutes=b.wh,b.seconds/60
            charge=sum(j['meter_wh'] for j in b.jobs)/1000
            assert wh<=b.max_wh and b.seconds<=b.s['max_s'] and len(ids)<=b.s['max_rows']
        elif k<w.d-1 and mode!='none_0':
            for j in np.argsort(due,kind='stable'):
                if due[j]>k+1: break
                if blocks[j,k]: continue
                row=int(j)+1
                if mode.startswith(('air','joint')) and not air and needed[row]<=31.1*.75:
                    air.append(row)
                elif not mode.startswith('air'):
                    tm,en=ground(ids+[row])
                    if tm>rig.night_min or en>rig.usable_wh: continue
                    ids.append(row)
                else: continue
                due[j]+=period
            minutes,wh=ground(ids)
            charge=rig.kwh(wh)
        assert not air and len(ids)==len(set(ids)) and all(1<=i<=40 and not blocks[i-1,k] for i in ids)
        assert k<364 or not ids
        yield ids,minutes,wh,charge

def simulate(w,mode):
    deficit=np.zeros(41)
    prev=np.zeros(41,bool)
    mask=np.zeros((40,364),bool)
    days=[]
    for k,(ids,minutes,wh,charge) in enumerate(calendar(w,mode)):
        deficit=w.advance(deficit,k,prev)
        gross=study.export(w,deficit[1:],k).sum()
        prev=np.zeros(41,bool)
        prev[ids]=True
        if k<364: mask[:,k]=prev[1:]
        days.append(dict(day=k,rows=ids,minutes=minutes,battery_wh=wh,charger_kwh=charge,gross_kwh=gross))
    df=pd.DataFrame(days)
    seed=w.cfg['seed']
    df.to_json(root/f'{mode}-{seed}.jsonl',orient='records',lines=True,double_precision=15)
    gross=df.gross_kwh.sum()
    spent=df.charger_kwh.sum()
    clean=w.clean_ac.sum()*40/1000
    incident=w.g.sum()*480*w.base['farm']['length_m']*w.base['farm']['width_m']/1000
    # Independent reset-arc evaluator uses a different travel tariff. Compare physical losses only.
    e=study.evaluate(study.season(w,cfg['site']),rig,mask)
    err=abs(clean-gross-e['loss'])
    assert err<=1e-9 and e['broken']['access']==0 and e['broken']['twice']==0
    if mode=='native_30':
        budget=control.Budget(w)
        energy=(budget.drive[1:]+budget.s['clean_wh'])@mask
        eta=budget.s['eta']
        times=(budget.travel[1:]+budget.s['clean_s'])@mask+energy*3600/(eta*budget.s['charger_w'])
        assert energy.max()<=budget.max_wh and times.max()<=budget.s['max_s']
    else:
        far=np.max(np.arange(1,41)[:,None]*mask,axis=0)
        travel=far*2*10/.5
        energy=travel*70/3600+mask.sum(0)*60.3
        eta=.89
        times=travel+mask.sum(0)*1500
        assert energy.max()<=432 and times.max()<=21600
    assert np.max(abs(energy-df.battery_wh.values[:-1]))<1e-9
    assert np.max(abs(times/60-df.minutes.values[:-1]))<1e-9
    assert abs(energy.sum()/eta/1000-spent)<1e-9
    return dict(seed=seed,mode=mode,gross_kwh=gross,charge_kwh=spent,net_kwh=gross-spent,
                efficiency_pct=100*(gross-spent)/incident,rows_washed=int(mask.any(1).sum()),
                washes=int(mask.sum()),active_nights=int(mask.any(0).sum()),peak_wh=df.battery_wh.max(),
                longest_min=df.minutes.max(),loss_error=err)

if __name__=='__main__':
    root.mkdir(exist_ok=True,parents=True)
    prior=pd.read_csv('results/vehicles/years.csv').set_index(['seed','mode'])
    rows=[]
    for seed in cfg['seeds']:
        w=study.world(seed,40,365,rig.pitch_m)
        assert w.cfg['service']['interval']==30 and w.route['fit'] and w.route['gap_m']>.645
        for mode in ['none_0','native_30','fixed_30','fixed_14','fixed_7','air_30','joint_30']:
            result=simulate(w,mode)
            ref=prior.loc[(seed,'none'),'net_kwh']
            result['gain_kwh']=result['net_kwh']-ref
            result['gain_pct']=100*result['gain_kwh']/ref
            result['delta_adaptive_kwh']=result['net_kwh']-prior.loc[(seed,'ugv'),'net_kwh']
            if mode in ('none_0','air_30'): assert abs(result['gain_kwh'])<1e-9
            if mode=='fixed_30': monthly=result['net_kwh']
            if mode=='joint_30': assert monthly==result['net_kwh']
            rows.append(result)
        print('verified',seed,flush=True)
    df=pd.DataFrame(rows)
    df.to_csv(root/'years.csv',index=False)
    means=df.groupby('mode').mean().drop(columns='seed')
    means.to_csv(root/'means.csv')
    print(means.round(5).to_string())
    print('Required nominal drone Wh',min(needed.values())/.75,max(needed.values())/.75)
