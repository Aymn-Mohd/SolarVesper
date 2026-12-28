"""Frozen SolarFusion P6 inference adapter and read-only equivalence test."""
import json
import os
from pathlib import Path
import time

import numpy as np
from solarfusion import scheduler as sf

REFERENCE = '1f6e4ebeab9b5c3504cf0bd5157abb34f5319d142243172ad444727ac6e52a14'


class Service(sf.Estimator):
    def observed(self, ratios, context):
        """Same observed plant for all ten networks, with one output per network."""
        x = np.broadcast_to(ratios, (len(self.nets), 1, *ratios.shape))
        return self.power(x, context)


def check():
    start = time.monotonic()
    ref = Path('runs/p6-test/results.json')
    if sf.freeze.sha(ref) != REFERENCE:
        raise ValueError('unexpected P6 reference')
    saved = json.loads(ref.read_text())
    cfg = saved['meta']['config']
    sf.torch.set_num_threads(4)
    sf.D.assert_disjoint()
    frozen = sf.freeze.state(cfg)
    if frozen != saved['meta']['frozen']:
        raise ValueError([k for k in frozen if frozen[k] != saved['meta']['frozen'].get(k)])
    tuned_path = Path('data/provenance/p6_tuned.json')
    tuned = sf.freeze.check(cfg, tuned_path, sf.select)
    sky = sf.sky(cfg)
    sf.rebuild(cfg, sky)
    rig = sf.rig(cfg['rig']['file'])
    runs = list(sf.frozen_runs(cfg))
    hashes = {f: h for h, f in (line.split(maxsplit=1) for line in Path(sf.freeze.V4).read_text().splitlines())}
    for f in [f'{r}/predictions.parquet' for r in runs]:
        if sf.freeze.sha(f) != hashes[f]:
            raise ValueError(f)
    if sf.freeze.sha(cfg['rig']['file']) != cfg['rig']['sha256']:
        raise ValueError('rig changed')
    est = Service(runs)
    farm = sf.farm(range(*cfg['plants']['test_seeds']), cfg, sky)
    arms = {a: (a, tuned['uncertain'] if a == 'uncertain' else None) for a in sf.ARMS}
    parts = []
    for scenario in cfg['scenarios']:
        print(scenario, flush=True)
        parts.append(sf.compare(farm, sky, cfg, rig, est, scenario, arms))
    rows = sf.pd.concat(parts, ignore_index=True).to_dict('records')
    actual = dict(rows=rows, verdict=sf.verdict(rows, cfg), tuned_sha256=sf.freeze.sha(tuned_path))
    canonical = lambda o: json.dumps(o, sort_keys=True, default=lambda v: v.item())
    if canonical(actual) != canonical(saved['results']):
        raise ValueError('P6 numbers changed')
    with open(os.environ['T1'], 'x') as f:
        json.dump(dict(reference=REFERENCE, rows=len(rows), seconds=time.monotonic()-start,
                       service=sf.freeze.sha(__file__), frozen=frozen, status='PASS'), f, indent=2)


if __name__ == '__main__':
    check()
