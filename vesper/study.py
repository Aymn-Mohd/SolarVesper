"""Plant-years on SolarLab's own simulator. SolarLab makes the plant, the meters, the beliefs and the ledger.

  SOLARLAB=../solarlab python -m vesper.study run configs/v1.json          # every seed and policy, in parallel
  SOLARLAB=../solarlab python -m vesper.study run configs/v1.json --seed 9200 --policy vesper --out runs/again
  SOLARLAB=../solarlab python -m vesper.study audit configs/v1.json        # recheck from the files, write the summary
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import scipy
import scipy.optimize._highspy._core as highs

from .core import Block, Rig, evaluate
from .planner import closed, plan, record
from .solve import oracle

ROOT = Path(__file__).resolve().parents[1]
LAB = Path(os.environ.get('SOLARLAB', ROOT.parent / 'solarlab')).resolve()
sys.path.insert(0, str(LAB))
from solar.core import BASE, World  # noqa: E402
from solar.est import Filter  # noqa: E402

BAND = json.loads((LAB / 'v3/bands.json').read_text())['kf']  # SolarLab's calibrated 95% half-width, in filter sds
FILES = ('BELIEFS.jsonl', 'ACTIONS.jsonl', 'LEDGER.jsonl')


def world(seed, rows, days, pitch_m):
    """SolarLab row 0 is the clean reference; rows 1..n are the planner's."""
    c = copy.deepcopy(BASE)
    c['seed'], c['days'] = seed, days
    c['farm'].update(rows=rows + 1, row_pitch_m=pitch_m)
    return World(c)


def export(w, deficit, day):
    """kWh exported per row, by SolarLab's inverter; `day` broadcasts against `deficit`."""
    return w.export(w.clean[day] * (1 - deficit[..., None]))[0].sum(-1) / 1000


def season(w, site):
    """The realised year as a block: night t is SolarLab's night t, followed by its day t + 1."""
    n = w.n - 1
    return Block(w.advance(np.zeros(w.n), 0, np.zeros(w.n, bool))[1:], w.inc[1:, 1:].T, w.reset[1:], closed(site, n, range(w.d - 1)),
                 lambda d, t: export(w, np.zeros(1), t + 1) - export(w, d, t + 1), w.cfg['dust']['residual'], .3)


def simulate(w, policy, site, rig, study, write):
    """One policy over the year. `write(name, record)` stores BELIEFS, ACTIONS and LEDGER records day by day."""
    n, f = w.n - 1, Filter(w.n)
    observer = None
    if study == "v2":
        from .mission import Observer
        observer = Observer(w)
    loss, washed = np.zeros(w.n), np.zeros(w.n, bool)
    last = dict(last_patrol=[None] * n, last_wash=[None] * n)
    known, solves = None, []
    if policy == 'oracle':
        known, info = oracle(season(w, site), rig, time_limit=site['time_limit'])
        solves.append(info)
    for k in range(w.d):
        loss = w.advance(loss, k, washed)
        readings = (1 - loss) * w.scale[k]
        if observer:
            x, sd = observer.step(w, k, readings)
            source = 'SolarFusion v5 power ensemble, estimator-only'
        else:
            x, u = f.step(readings, washed, w.reset[k], w.cfg['dust']['residual'])
            sd = u * BAND / site['z95']
            source = 'solarlab-kf, estimator-only'
        # The week up to today is all the planner knows about sunshine.
        clean = float(np.mean(export(w, np.zeros(1), np.arange(max(0, k - 6), k + 1))))
        belief = dict(study=study, seed=w.cfg['seed'], day=k, clean_kwh=clean, source=source, rows=[
            dict(id=i + 1, mu=float(x[i + 1]), sigma=float(sd[i + 1]), flag=False, gain=1.0,
                 last_patrol=last['last_patrol'][i], last_wash=last['last_wash'][i]) for i in range(n)])
        if policy in ('none', 'oracle'):
            ids = np.flatnonzero(known[:, k]) + 1 if policy == 'oracle' and k < w.d - 1 else []
            act = record(k, n, [int(i) for i in ids], [], 'oracle_reference' if policy == 'oracle' else 'feasible_not_proven', rig)
        else:
            start = time.perf_counter()
            act, info = plan(belief, site, rig, 'rh' if policy == 'vesper' else policy)
            solves.append(dict(day=k, seconds=round(time.perf_counter() - start, 3), **info))
        washed = np.zeros(w.n, bool)
        washed[act['wash']] = True
        if act['inspect'] and not observer:  # SolarLab's inspection model; the reading reaches tomorrow's belief
            seen = np.full(w.n, np.nan)
            seen[act['inspect']] = (1 - loss + w.scan[k])[act['inspect']]
            f.update(seen, w.cfg['service']['inspect_sd'] ** 2)
        for i in act['wash']:
            last['last_wash'][i - 1] = k
        for i in act['inspect']:
            last['last_patrol'][i - 1] = k
        write('BELIEFS.jsonl', belief)
        write('ACTIONS.jsonl', act)
        write('LEDGER.jsonl', dict(day=k, E_gross=float(export(w, loss[1:], k).sum()),
                                   E_robot_charge=rig.kwh(rig.mission_wh) if act['wash'] or act['inspect'] else 0.0,
                                   E_wash=rig.kwh(len(act['wash']) * rig.wash_wh), E_inspect=rig.kwh(len(act['inspect']) * rig.inspect_wh)))
    return solves


# ------------------------------------------------------------------ runs and provenance
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git(*args, at=ROOT):
    return subprocess.run(['git', '-C', str(at), *args], check=True, capture_output=True, text=True).stdout.strip()


def provenance(cfg, path):
    """Refuses to run unless the study was registered in an earlier or the same commit, and nothing changed since."""
    if git('status', '--porcelain', '--untracked-files=no') or git('status', '--porcelain', '--untracked-files=no', at=LAB):
        raise SystemExit('commit your changes here and in SolarLab first')
    prereg, head = git('log', '-1', '--format=%H', '--', f"docs/prereg/{cfg['study']}.md", str(path), cfg['rig']), git('rev-parse', 'HEAD')
    if not prereg or not (ROOT / f"docs/prereg/{cfg['study']}.md").exists():
        raise SystemExit('the study is not registered')
    git('merge-base', '--is-ancestor', prereg, head)
    return dict(commit=head, prereg_commit=prereg, solarlab_commit=git('rev-parse', 'HEAD', at=LAB), config_sha256=sha(path), rig_sha256=sha(cfg['rig']),
                scipy=scipy.__version__, highs_binary_sha256=sha(highs.__file__), numpy=np.__version__, python=sys.version.split()[0])


def one(cfg, seed, policy, out, prov):
    folder, start = Path(out) / f'{policy}-{seed}', time.time()
    folder.mkdir(parents=True)  # an existing run is never overwritten
    logging.basicConfig(filename=folder / 'solver.log', level=logging.WARNING, force=True)
    rig = Rig.read(cfg['rig'])
    files = {name: open(folder / name, 'x') for name in FILES}
    solves = simulate(world(seed, cfg['rows'], cfg['days'], rig.pitch_m), policy, cfg['site'], rig, cfg['study'],
                      lambda name, r: files[name].write(json.dumps(r) + '\n'))
    for f in files.values():
        f.close()
    with open(folder / 'solves.json', 'x') as f:
        json.dump(solves, f)
    bound = {'risk': 'solarlab-kf 95% band, upper end'}.get(policy, 'none: mean belief')
    if cfg['study'] == 'v2':
        prov = dict(prov, t1_sha256=sha(Path(os.environ['T1'])))
        if policy == 'risk':
            bound = 'SolarFusion ensemble mean plus 1.96 mixture SD, uncalibrated'
    with open(folder / 'manifest.json', 'x') as f:
        json.dump(dict(seed=seed, policy=policy, bound_source=bound, wall_s=round(time.time() - start, 1), **prov,
                       files={name: sha(folder / name) for name in (*FILES, 'solves.json')}), f, indent=1)
    return f'{policy}-{seed}: {time.time() - start:.0f} s'


# ------------------------------------------------------------------ audit
def audit(cfg, out):
    """Everything below is recomputed from the stored files and a fresh SolarLab year; the solver is not involved."""
    rig, site, rows = Rig.read(cfg['rig']), cfg['site'], []
    for seed in cfg['seeds']:
        w = world(seed, cfg['rows'], cfg['days'], rig.pitch_m)
        block, n = season(w, site), cfg['rows']
        clean = export(w, np.zeros(1), np.arange(1, w.d)).sum() * n
        results = {}
        for policy in cfg['policies']:
            folder = Path(out) / f'{policy}-{seed}'
            manifest = json.loads((folder / 'manifest.json').read_text())
            if any(sha(folder / name) != h for name, h in manifest['files'].items()):
                raise SystemExit(f'{folder}: a file changed after the run')
            acts, ledger = ([json.loads(x) for x in (folder / name).read_text().splitlines()] for name in FILES[1:])
            if [a['day'] for a in acts] != list(range(w.d)) or [a['day'] for a in ledger] != list(range(w.d)) or acts[-1]['wash'] or acts[-1]['inspect']:
                raise SystemExit(f'{folder}: incomplete year')
            wash, look = np.zeros((2, n, w.d - 1), bool)
            for a in acts:
                if sorted([*a['wash'], *a['inspect'], *a['skip']]) != list(range(1, n + 1)):
                    raise SystemExit(f"{folder}: day {a['day']} does not list every row once")
                for grid, ids in ((wash, a['wash']), (look, a['inspect'])):
                    if ids:
                        grid[[i - 1 for i in ids], a['day']] = True
            e = evaluate(block, rig, wash, look)
            spacing = 0
            for i in range(n):
                seen, washes = np.flatnonzero(look[i]), np.flatnonzero(wash[i])
                spacing += int((np.diff(seen) < site['visit_gap']).sum()) + sum(int(((v - washes > 0) & (v - washes < site['visit_after_wash'])).any()) for v in seen)
            gross = sum(a['E_gross'] for a in ledger[1:])
            spent = sum(a['E_robot_charge'] + a['E_wash'] + a['E_inspect'] for a in ledger)
            solves = json.loads((folder / 'solves.json').read_text())
            results[policy] = dict(seed=seed, policy=policy, washes=int(wash.sum()), inspections=int(look.sum()), nights_flown=int((wash | look).any(0).sum()),
                                   loss_kwh=e['loss'], robot_kwh=spent, total_kwh=e['total'], violations=int(e['violations']) + spacing,
                                   ledger_error_kwh=max(abs(clean - gross - e['loss']), abs(spent - (e['total'] - e['loss']))),
                                   labels=json.dumps({k: sum(a['label'] == k for a in acts) for k in sorted({a['label'] for a in acts})}).replace(',', ';'),
                                   slowest_solve_s=max((s.get('seconds', 0) for s in solves), default=0), wall_s=manifest['wall_s'],
                                   clock_stops=sum(s.get('clock', False) for s in solves), bound_kwh=solves[0]['bound'] if policy == 'oracle' else None)
        base, best = results['none']['total_kwh'], results['oracle']
        for r in results.values():
            r['value_kwh'] = base - r['total_kwh']
            r['capture'] = r['value_kwh'] / (base - best['total_kwh'])
            r['capture_of_bound'] = r['value_kwh'] / (base - best['bound_kwh'])
            r['kwh_per_robot_kwh'] = r['value_kwh'] / r['robot_kwh'] if r['robot_kwh'] else None
            r['oracle_dominates'] = bool(r['total_kwh'] >= best['total_kwh'] - 1e-9)
            r['bound_holds'] = bool(r['total_kwh'] >= best['bound_kwh'] - 1e-6)
        rows += results.values()
    with open(Path(out) / 'summary.csv', 'x', newline='') as f:
        c = csv.DictWriter(f, list(rows[0]))
        c.writeheader()
        c.writerows(rows)
    bad = [f"{r['policy']}-{r['seed']}" for r in rows if r['violations'] or r['clock_stops'] or r['ledger_error_kwh'] > 1e-9 or not r['oracle_dominates'] or not r['bound_holds']]
    print('\n'.join(f"{r['policy']:10}{r['seed']} capture {r['capture']:.4f}  robot {r['robot_kwh']:.0f} kWh  washes {r['washes']}  visits {r['inspections']}  "
                    f"violations {r['violations']}  ledger error {r['ledger_error_kwh']:.1e}" for r in rows))
    print('FAILED: ' + ', '.join(bad) if bad else 'all checks passed')
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('step', choices=['run', 'audit'])
    p.add_argument('config')
    p.add_argument('--seed', type=int)
    p.add_argument('--policy')
    p.add_argument('--out')
    p.add_argument('--jobs', type=int, default=6)
    a = p.parse_args()
    os.chdir(ROOT)
    cfg = json.loads(Path(a.config).read_text())
    out = a.out or f"runs/{cfg['study']}"
    if a.step == 'audit':
        sys.exit(bool(audit(cfg, out)))
    prov = provenance(cfg, a.config)
    todo = [(s, q) for q in reversed(cfg['policies']) for s in cfg['seeds'] if a.seed in (None, s) and a.policy in (None, q)]
    with ProcessPoolExecutor(min(a.jobs, len(todo))) as pool:
        for job in [pool.submit(one, cfg, s, q, out, prov) for s, q in todo]:
            print(job.result(), flush=True)


if __name__ == '__main__':
    main()
