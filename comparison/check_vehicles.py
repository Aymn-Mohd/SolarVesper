"""Independent action-log replay and checks of the archived SolarLab camera passes."""
from pathlib import Path
import json,hashlib
import pandas as pd
import numpy as np
from vesper.study import world
from vesper.planner import closed
root=Path('runs/vehicles')
lab=Path.home()/'Desktop/SolarLab-72h'
ref=lab/'leul_runs_side'
cfg=json.loads(Path('configs/v2.json').read_text())
fl={r['row']:r for r in map(json.loads,(root/'flights.log').read_text().splitlines()[1:])}
assert len(fl)==40 and all(f['ok'] and not f['crash'] and f['end']==2 for f in fl.values())
pd.DataFrame(fl.values()).to_csv(root/'flights.csv',index=False)
cam=[]
for name,num in [('europe',1),('sand',2)]:
    meta=json.loads((ref/f'set_{num}/check_{num}.json').read_text())
    assert meta['same_stamps'] and meta['same_poses']
    for prefix,angles in [('full',['side','front','back','high','low']),('flight',['nadir','oblique'])]:
        p=ref/f'{prefix}_{name}/modules.jsonl'
        frames=list(map(json.loads,p.read_text().splitlines()))
        assert all(x['image']==k and x['ns']==frames[0]['ns']+200000000*k for k,x in enumerate(frames))
        for angle in angles:
            sets=[x['modules'][angle] for x in frames]
            cam.append(dict(park=name,pass_type=prefix,angle=angle,frames=len(frames),
                            whole=sum(bool(s) for s in sets),unique=len({m['module'] for s in sets for m in s}),
                            sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        if prefix=='full':
            assert cam[-5]['whole']==meta['frames_with_whole_panel']
pd.DataFrame(cam).to_csv(root/'views.csv',index=False)
print(pd.DataFrame(cam).drop(columns='sha256').to_string(index=False))
days=0
maxerr=0.
shut=closed(cfg['site'],40,range(365))
for seed in cfg['seeds']:
    w=world(seed,40,365,10)
    for folder in (root,root/'sensitivity'):
        table=pd.read_csv(folder/'years.csv')
        assert len(table)==(30 if folder==root else 20)
        for m in table.query('seed==@seed').itertuples():
            mode=m.mode
            history=list(map(json.loads,(folder/f'{mode}-{seed}.jsonl').read_text().splitlines()))
            assert len(history)==365
            loss=np.zeros(41)
            power=[]; energy=[]
            for k,r in enumerate(history):
                days+=1
                assert r['day']==k
                if w.reset[k]: loss[:]=0
                loss=np.minimum(.3,loss+w.inc[k])
                gross=w.export(w.clean[k]*(1-loss[1:,None]))[0].sum()/1000
                maxerr=max(maxerr,abs(r['gross']-gross))
                power.append(gross)
                gr,air=r['ground'],r['air']
                scout=[] if r['scout'] is None else [int(r['scout'])]
                assert len(set(gr+air))==len(gr+air) and len(air+scout)<=1
                assert all(1<=j<=40 and not shut[j-1,k] for j in gr+air+scout)
                assert k<364 or not gr+air+scout
                assert not scout or mode=='scout_ugv'
                assert not gr or mode in ['ugv','joint_light','scout_ugv','cost18','half','reserve20']
                assert not air or mode in ['joint_light','drone_light','cost18','half']
                travel=2*max(gr,default=0)*10/.5
                gw=travel*70/3600+60.3*len(gr)
                aw=sum(fl[i]['wh'] for i in air+scout)+len(air)*((18 if mode=='cost18' else 10)+155/60)
                minutes=travel/60+25*len(gr)+sum(fl[i]['seconds']/60 for i in air+scout)+len(air)
                assert minutes<=360 and aw<=31.1*.75 and gw<=480*(.8 if mode=='reserve20' else .9)
                assert max(abs(gw-r['ugv_wh']),abs(aw-r['drone_wh']),abs(minutes-r['minutes']))<1e-9
                energy.append((gw+aw)/890)
                loss[gr]=.005
                loss[air]=(.005+loss[air])/2 if mode=='half' else .005
            maxerr=max(maxerr,abs(np.sum(power)-m.gross_kwh),abs(np.sum(power)-np.sum(energy)-m.net_kwh))
            assert abs(m.net_eff_pct-100*m.net_kwh/m.incident_kwh)<1e-9
            if mode=='none':
                baseline=m.net_kwh
            assert abs(m.net_kwh-baseline-m.gain_kwh)<1e-9
assert maxerr<1e-9
print('checked days',days,'maximum kWh error',maxerr)
