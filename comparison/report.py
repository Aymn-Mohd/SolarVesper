from pathlib import Path
import json
import pandas as pd
import numpy as np
from itertools import product

root=Path('runs/comparison')
rows=[]
for model,policy,seed in product(['fusion','mlp'],['threshold','risk','weekly','mpc7'],range(9300,9305)):
    key=f'{model}-{policy}-{seed}'
    r=json.loads((root/(key+'.json')).read_text())
    assert (r['model'],r['policy'],r['seed'])==(model,policy,seed)
    a=np.load(root/(key+'.npz'))
    assert a['wash'].shape==(40,364) and a['wash'].sum()==r['washes']
    assert a['wash'].sum(0).max()<=6
    assert a['errors'].shape==(365,40) and np.isfinite(a['errors']).all()
    assert r['solves']=={'weekly':52,'mpc7':364}.get(policy,0)
    rows.append(r)
df=pd.DataFrame(rows)
df.to_csv(root/'years.csv',index=False)
m=df.groupby(['model','policy'])[['net_kwh','capture','robot_kwh','washes','mae_pp','coverage']].mean()
m.to_csv(root/'means.csv')
print(m.to_string())
print('violations',df.violations.sum(),'max disagreement',df.ledger_error.max(),'solves',df.solves.sum())
p=df.pivot(index='seed',columns=['model','policy'],values='net_kwh')
for model in ['fusion','mlp']:
    print(model,'MPC - weekly', (p[model]['mpc7']-p[model]['weekly']).round(2).tolist())
print('MLP - fusion', (p['mlp']-p['fusion']).round(2).to_string())
