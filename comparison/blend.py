"""Fixed equal mixture, with between-network variance included before planning."""
import sys
import json
import numpy as np
import pandas as pd
from .models import service, OUT, samples, D, model, aggregate
from .experiment import study, rig, run

def blend():
    svc=service('fusion')
    other=service('mlp')
    assert len(svc.nets)==len(other.nets)==10
    svc.nets=[*svc.nets,*other.nets]
    return svc

def validation():
    svc=blend()
    rows=[]
    for (scenario,seed),g in samples('val').groupby(['scenario','seed']):
        inp=D.power_inputs(g)[:2]
        mu,var=map(np.stack,zip(*(model.predict(net,inp) for net in svc.nets)))
        y=(g[D.TARGET].to_numpy()-1)*100
        m,sd=aggregate(mu,var)
        a,b=aggregate(mu[:10],var[:10]),aggregate(mu[10:],var[10:])
        np.testing.assert_allclose(m,(a[0]+b[0])/2)
        np.testing.assert_allclose(sd**2,(a[1]**2+b[1]**2)/2+(a[0]-b[0])**2/4)
        err=m-y
        rows.append(dict(scenario=scenario,seed=seed,n=len(y),mae=np.abs(err).mean(),
                         rmse=np.sqrt(np.mean(err**2)),coverage=np.mean(abs(err)<=1.96*sd),
                         error_corr=np.corrcoef(a[0]-y,b[0]-y)[0,1]))
    df=pd.DataFrame(rows)
    df.to_csv(OUT/'blend-validation.csv',index=False)
    print(df.groupby('scenario').mean())
    print('Pooled',df.mae.mean(),np.sqrt((df.rmse**2).mean()),df.coverage.mean())

def report():
    results=[]
    for policy in ('threshold','risk','weekly','mpc7'):
        for seed in range(9300,9305):
            key=f'blend-{policy}-{seed}'
            r=json.loads((OUT/(key+'.json')).read_text())
            a=np.load(OUT/(key+'.npz'))
            assert r['policy']==policy and r['seed']==seed and r['model']=='blend'
            assert a['wash'].shape==(40,364) and a['wash'].sum()==r['washes'] and a['wash'].sum(0).max()<=6
            assert a['errors'].shape==(365,40) and np.isfinite(a['errors']).all()
            assert r['solves']=={'weekly':52,'mpc7':364}.get(policy,0)
            assert not r['violations'] and r['ledger_error']<=1e-9
            for name in ['fusion','mlp']:
                base=json.loads((OUT/f'{name}-{policy}-{seed}.json').read_text())
                r['delta_'+name]=r['net_kwh']-base['net_kwh']
            results.append(r)
    df=pd.DataFrame(results)
    df.to_csv(OUT/'blend-years.csv',index=False)
    print(df.groupby('policy').mean(numeric_only=True).to_string())
    print(df.pivot(index='seed',columns='policy',values='net_kwh'))
    print('solves',df.solves.sum(),'max error',df.ledger_error.max())

if __name__=='__main__':
    if sys.argv[1]=='validate':
        validation()
    elif sys.argv[1]=='report':
        report()
    else:
        seed=int(sys.argv[1])
        w=study.world(seed,40,365,rig.pitch_m)
        svc=blend()
        for p in ('threshold','risk','weekly','mpc7'):
            run('blend',p,seed,svc,w)
