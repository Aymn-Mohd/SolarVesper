"""SolarLab daily observations to frozen SolarFusion power-only beliefs."""
import json
import os
from pathlib import Path
import numpy as np


def verified():
    from . import fusion
    sf = fusion.sf
    evidence = json.loads(Path(os.environ['T1']).read_text())
    if (evidence['status'], evidence['reference'], evidence['rows'], evidence['service']) != (
            'PASS', fusion.REFERENCE, 12800, sf.freeze.sha(fusion.__file__)):
        raise ValueError('T1 required')
    root = Path(os.environ['SOLARFUSION'])
    for name, digest in evidence['frozen'].items():
        if name.startswith(('solarfusion/', 'runs/')) and sf.freeze.sha(root / name) != digest:
            raise ValueError(name)
    runs = sorted(root / k for k in evidence['frozen'] if k.endswith('/weights.pt'))
    sf.torch.set_num_threads(1)
    return fusion.Service([p.parent for p in runs])


def aggregate(mu, var):
    # Equal-weight mixture, including uncertainty between networks.
    return mu.mean(0), np.sqrt(var.mean(0) + mu.var(0))


class Observer:
    def __init__(self, w):
        self.service = verified()
        self.window = np.full((w.n - 1, 7), np.nan)

    def step(self, w, day, readings):
        self.window = np.roll(self.window, -1, axis=1)
        self.window[:, -1] = readings[1:]
        context = dict(poa_mean=w.g[day].mean(), cell_c=w.temp[day].mean(),
                       max_elev=w.elev[day].max(), rain_mm=w.rain[day])
        mu, var = self.service.observed(self.window, context)
        m, sd = aggregate(mu[:, 0], var[:, 0])
        return np.r_[1., m], np.r_[0., sd]
