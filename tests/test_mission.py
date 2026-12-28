"""Transfer adapter checks. The integration test requires the frozen ZBOX data."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from vesper import mission, study


def test_mixture_keeps_network_disagreement():
    mu, sd = mission.aggregate(np.array([[.8], [1.]]), np.full((2, 1), .03))
    np.testing.assert_allclose(mu, [.9])
    np.testing.assert_allclose(sd, [.2])


def test_only_trailing_observations(monkeypatch):
    w = study.world(9153, 4, 12, 10)
    seen = []

    class Capture:
        def observed(self, x, context):
            seen.append(x.copy())
            return np.ones((10, 1, 4)), np.zeros((10, 1, 4))

    monkeypatch.setattr(mission, 'verified', Capture)
    obs = mission.Observer(w)
    for day in range(10):
        obs.step(w, day, w.scale[day])
    assert np.isnan(seen[0][:, :-1]).all()
    np.testing.assert_equal(seen[-1], w.scale[3:10, 1:].T)


@pytest.mark.skipif('T1' not in os.environ, reason='requires frozen ZBOX inputs')
def test_service_against_p6_and_reject_drift(tmp_path, monkeypatch):
    from solarfusion.scheduler import Estimator
    w = study.world(9154, 4, 12, 10)
    service = mission.verified()
    context = dict(poa_mean=w.g[6].mean(), cell_c=w.temp[6].mean(),
                   max_elev=w.elev[6].max(), rain_mm=w.rain[6])
    ratios = w.scale[:7, 1:].T
    expected = Estimator.power(service, np.tile(ratios, (10, 1, 1, 1)), context)
    for a, b in zip(expected, service.observed(ratios, context)):
        np.testing.assert_array_equal(a, b)
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps(json.loads(Path(os.environ['T1']).read_text()) | dict(service='changed')))
    monkeypatch.setenv('T1', str(bad))
    with pytest.raises(ValueError, match='T1 required'):
        mission.verified()


def test_replay_checks_serialized_resources(tmp_path):
    from vesper.verify import replay
    cfg = json.loads((study.ROOT / 'configs/v1.json').read_text())
    cfg.update(rows=40, days=20, rig=str(study.ROOT / cfg['rig']))
    cfg['site']['last_day'] = 19
    study.one(cfg, 9155, 'threshold', tmp_path, {})
    rig = study.Rig.read(cfg['rig'])
    folder = tmp_path / 'threshold-9155'
    plant = study.world(9155, 40, 20, rig.pitch_m)
    assert replay(folder, plant, rig)['row_days'] == 800
    path = folder / 'ACTIONS.jsonl'
    acts = [json.loads(line) for line in path.read_text().splitlines()]
    acts[1]['night_min_used'] += 1
    path.write_text(''.join(json.dumps(a) + '\n' for a in acts))
    with pytest.raises(ValueError, match='resources'):
        replay(folder, plant, rig)
