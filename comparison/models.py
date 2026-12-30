"""Alternative feed-forward encoder under SolarFusion's power training protocol."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import torch
from torch import nn
from solarfusion import data as D, model
from vesper.mission import aggregate, verified

OUT = Path('runs/comparison')
SEEDS = range(498,508)
torch.set_num_threads(1)

class MLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(18,64),nn.ReLU(),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,2))

    def forward(self, seq, ctx):
        y = self.net(torch.cat([seq.flatten(1),ctx],1))
        return y[:,0], y[:,1].clamp_min(model.LOGVAR_MIN)

def samples(split):
    D.assert_disjoint()
    return pd.concat([D.windows(D.SPLITS[split], s) for s in ['ordinary','dry']],ignore_index=True)

def train(seed):
    tr = samples('train')
    torch.manual_seed(seed)
    net = MLP()
    full = D.power_inputs(tr)
    gaps = D.power_inputs(tr,missing=.3,rng=np.random.default_rng(seed))
    y = (tr[D.TARGET].to_numpy()-1)*100
    model.fit(net,[np.concatenate(pair) for pair in zip(full[:2],gaps[:2])],np.tile(y,2),
              epochs=40,lr=.003,batch=512,seed=seed)
    p = OUT/f'{seed}.pt'
    torch.save(net.state_dict(),p.with_suffix('.tmp'))
    p.with_suffix('.tmp').replace(p)
    print(seed,len(tr),flush=True)

def service(name):
    svc = verified()
    if name == 'mlp':
        svc.nets = [MLP() for _ in SEEDS]
        for net, seed in zip(svc.nets, SEEDS):
            net.load_state_dict(torch.load(OUT/f'{seed}.pt',weights_only=True))
    else:
        assert name == 'fusion'
    return svc

def validate():
    a = samples('val')
    rows = []
    for name in ('fusion','mlp'):
        nets = service(name).nets
        for (scenario,seed),g in a.groupby(['scenario','seed']):
            inp = D.power_inputs(g)[:2]
            mu,var = map(np.stack,zip(*(model.predict(net,inp) for net in nets)))
            m,sd = aggregate(mu,var)
            err = m-(g[D.TARGET].to_numpy()-1)*100
            rows.append(dict(model=name,scenario=scenario,seed=int(seed),n=len(g),mae=np.abs(err).mean(),
                             bias=err.mean(),rmse=np.sqrt(np.mean(err**2)),coverage=np.mean(abs(err)<=1.96*sd)))
    pd.DataFrame(rows).to_csv(OUT/'validation.csv',index=False)
    print(pd.DataFrame(rows).groupby(['model','scenario']).mean())

if __name__ == '__main__':
    import sys
    if len(sys.argv)>1:
        train(int(sys.argv[1]))
    else:
        validate()
