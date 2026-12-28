"""Every instance here is cut from a SolarLab year (SOLARLAB, default ../solarlab): its dust, rain, sun and inverter."""
import dataclasses
import json
from functools import lru_cache

import numpy as np
import pytest

from vesper import solve as S
from vesper import study
from vesper.core import Rig, cut, deficits, evaluate
from vesper.planner import plan

CFG = json.loads((study.ROOT / 'configs/v1.json').read_text())
RIG = Rig.read(study.ROOT / 'configs/rig.csv')
SITE = CFG['site']


@lru_cache
def year(seed, rows, days):
    w = study.world(seed, rows, days, RIG.pitch_m)
    return w, study.season(w, SITE)


def small(k):
    """A random few rows and nights of a SolarLab year, with a rig drawn so that the limits and the costs matter."""
    g = np.random.default_rng([k, 7])
    n, T = [(3, 6), (2, 9), (6, 3)][k // 8 % 3] if k % 8 == 0 else [(3, 4), (2, 6), (4, 3), (3, 5)][k % 4]
    _, b = year(9150 + k % 5, 6, 120)
    a = int(g.choice([b.reset.argmax() - 2 if b.reset.any() else 41, 41, g.integers(0, 100)]))
    b = cut(b, max(a, 0), max(a, 0) + T, g.uniform(0, .12, 6))
    rows = np.sort(g.permutation(6)[:n])
    b = dataclasses.replace(b, init=b.init[rows], dust=b.dust[rows], closed=g.random((n, T)) < .15)
    rig = dataclasses.replace(RIG, wash_wh=float(g.uniform(50, 4000)), mission_wh=float(g.uniform(0, 3000)), battery_wh=float(g.uniform(4000, 14000)),
                              pitch_m=float(g.choice([10, 400])), night_min=float(g.choice([55, 80, 360])))
    return b, rig


@pytest.mark.parametrize('k', range(48))
def test_exact_equals_brute_force(k):
    b, rig = small(k)
    n, T = b.shape
    best = np.inf
    for part in np.array_split(np.arange(2 ** (n * T)), max(1, 2 ** (n * T) // 16384)):
        e = evaluate(b, rig, (part[:, None] >> np.arange(n * T) & 1).astype(bool).reshape(-1, n, T))
        best = min(best, np.where(e['violations'] == 0, e['total'], np.inf).min())
    wash, info = S.solve(b, rig)
    e = evaluate(b, rig, wash)
    assert info['label'] == 'optimal' and e['violations'] == 0
    assert e['total'] == pytest.approx(best, abs=1e-4)
    bound, _ = S.relax(S.arc_costs(b, rig), rig)
    assert max(bound, info['bound']) <= best + 1e-6
    g = evaluate(b, rig, S.greedy(b, rig))
    assert g['violations'] == 0 and g['total'] >= best - 1e-9


def test_the_small_instances_exercise_every_limit():
    far = rain = shut = washes = 0
    for k in range(48):
        b, rig = small(k)
        limit = rig.wash_limit(np.arange(1, len(b.init) + 1))
        far += len(set(limit)) > 1
        rain += b.reset.any()
        shut += b.closed.any()
        washes += S.solve(b, rig)[0].any()
    assert min(far, rain, shut, washes) >= 5


def test_night_limits():
    big = dataclasses.replace(RIG, battery_wh=1e5)
    assert big.wash_limit([1, 14, 40]).tolist() == [14, 14, 13]
    assert big.fits(range(1, 15)) and not big.fits(range(1, 16)) and not big.fits([*range(1, 14), 40])
    assert RIG.wash_limit([1, 40]).tolist() == [6, 6]  # placeholder battery
    assert RIG.use([], []) == (0, 0)


def test_evaluator_reports_each_violation():
    _, b = year(9150, 40, 60)
    wash = np.zeros(b.shape, bool)
    wash[:7, 3] = True
    assert evaluate(b, RIG, wash)['broken'] == dict(time=0, battery=1, access=0, twice=0)
    wash[:15, 3] = True
    look = np.zeros_like(wash)
    look[0, 3] = True
    shut = dataclasses.replace(b, closed=np.ones(b.shape, bool))
    assert evaluate(shut, RIG, wash, look)['broken'] == dict(time=1, battery=1, access=15, twice=1)


def test_solver_failure_falls_back_to_a_labelled_greedy(monkeypatch, caplog):
    _, b = year(9150, 40, 60)
    real = S.milp

    def fail(*a, **k):
        r = real(*a, **{**k, 'options': dict(time_limit=0)})
        r.x = None
        r.status = 1
        return r
    monkeypatch.setattr(S, 'milp', fail)
    wash, info = S.solve(cut(b, 0, 20, b.init), RIG)
    assert info['label'] == 'greedy' and info['failed'] == 2 and 'falling back to greedy' in caplog.text
    assert evaluate(cut(b, 0, 20, b.init), RIG, wash)['violations'] == 0


def test_long_pieces_in_windows_stay_close_to_the_optimum():
    _, b = year(9153, 12, 90)
    b = cut(b, 0, 40, b.init)
    rig = dataclasses.replace(RIG, battery_wh=200)
    best, info = S.solve(b, rig)
    wash, w = S.windows(b, rig, 300, S.GAP, length=20, keep=10)
    assert info['label'] == 'optimal' and w['label'] == 'feasible_not_proven' and not w['clock']
    assert evaluate(b, rig, wash)['violations'] == 0
    assert w['bound'] - 1e-6 <= info['total'] <= w['total'] + 1e-6 <= 1.005 * info['total']


def belief(n=40, **row):
    return dict(study='t', seed=9150, day=30, clean_kwh=33.0, rows=[
        dict(id=i + 1, mu=.97, sigma=.004, flag=False, gain=1.0, last_patrol=None, last_wash=None) | row for i in range(n)])


def test_plan_modes_and_input_checks():
    b = belief()
    exact, info = plan(b, SITE, RIG, 'exact')
    assert info['label'] == 'optimal' and exact == plan(b, SITE, RIG, 'rh')[0]
    assert sorted(exact['wash'] + exact['inspect'] + exact['skip']) == list(range(1, 41))
    with pytest.raises(ValueError):
        plan(belief(41), SITE, RIG, 'exact')
    for bad in (belief(mu=float('nan')), belief(sigma=-1), {**b, 'rows': b['rows'][1:]}):
        with pytest.raises(ValueError):
            plan(bad, SITE, RIG, 'rh')
    assert plan({**b, 'day': SITE['last_day']}, SITE, RIG, 'rh')[0]['wash'] == []


def test_risk_arm_needs_a_sure_loss():
    assert len(plan(belief(mu=.985), SITE, RIG, 'threshold')[0]['wash']) == 6
    assert plan(belief(mu=.985), SITE, RIG, 'risk')[0]['wash'] == []  # upper bound .9928


def test_visits_pay_and_keep_their_distance():
    assert plan(belief(), SITE, RIG, 'rh')[0]['inspect']
    for row in (dict(sigma=0.0), dict(last_patrol=3), dict(last_wash=25)):
        assert plan(belief(**row), SITE, RIG, 'rh')[0]['inspect'] == []
    assert plan(belief(last_patrol=2, last_wash=24), SITE, RIG, 'rh')[0]['inspect']


def test_rig_csv_is_checked(tmp_path):
    text = (study.ROOT / 'configs/rig.csv').read_text()
    p = tmp_path / 'rig.csv'
    p.write_text(text.replace('wash_wh,60.3', 'wash_wh,41.5'))
    assert Rig.read(p).wash_wh == 41.5
    for bad in (text.replace('wash_wh,60.3', 'wash_wh,-1'), '\n'.join(text.splitlines()[:-1])):
        p.write_text(bad)
        with pytest.raises(ValueError):
            Rig.read(p)


@pytest.mark.parametrize('seed', [9150, 9151])
def test_season_end_to_end(seed, tmp_path):
    """T3-T7 on a short SolarLab season: closed ledger, no violation, oracle first, same bytes twice, no overwriting."""
    cfg = CFG | dict(seeds=[seed], days=75, rows=14, rig=str(study.ROOT / 'configs/rig.csv'),
                     site=SITE | dict(last_day=74, window=20, closed=[dict(rows=[2, 5], days=[20, 30])]))
    for policy in cfg['policies']:
        study.one(cfg, seed, policy, tmp_path / 'a', {})
    assert study.audit(cfg, tmp_path / 'a') == []
    study.one(cfg, seed, 'vesper', tmp_path / 'b', {})
    for name in study.FILES:
        assert (tmp_path / 'a' / f'vesper-{seed}' / name).read_bytes() == (tmp_path / 'b' / f'vesper-{seed}' / name).read_bytes()
    with pytest.raises(FileExistsError):
        study.one(cfg, seed, 'vesper', tmp_path / 'b', {})


def test_evaluator_deficits_equal_solarlab():
    w, b = year(9152, 6, 120)
    wash = np.random.default_rng(3).random(b.shape) < .05
    ours, loss = deficits(b, wash), w.advance(np.zeros(w.n), 0, np.zeros(w.n, bool))
    for t in range(w.d - 1):
        loss = w.advance(loss, t + 1, np.r_[False, wash[:, t]])
        np.testing.assert_array_equal(loss[1:], ours[:, t])
