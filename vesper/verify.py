"""Close the transfer study only after all daily files and the independent repeat agree."""
import csv
import json
from pathlib import Path

import numpy as np

from .study import FILES, Rig, export, sha, world


def require(ok, where):
    if not ok:
        raise ValueError(f'failed verification: {where}')


def replay(folder, w, rig):
    """Post-run diagnostic only. Rebuild truth after the decisions have been fixed."""
    beliefs, actions, ledger = [[json.loads(line) for line in (folder / name).read_text().splitlines()] for name in FILES]
    washes, visits = {}, {}
    loss, washed = np.zeros(w.n), np.zeros(w.n, bool)
    errors, covered = [], []
    for k, (b, a, e) in enumerate(zip(beliefs, actions, ledger, strict=True)):
        loss = w.advance(loss, k, washed)
        require(abs(e['E_gross'] - export(w, loss[1:], k).sum()) <= 1e-9, (folder, k, 'gross'))
        for i, r in enumerate(b['rows'], 1):
            require((r['id'], r['last_wash'], r['last_patrol']) == (i, washes.get(i), visits.get(i)), (folder, k, i))
            err = r['mu'] - (1 - loss[i])
            errors.append(err)
            covered.append(abs(err) <= 1.96 * r['sigma'])
        minutes, wh = rig.use(a['wash'], a['inspect'])
        require(round(minutes, 6) == a['night_min_used'] and round(wh / rig.wash_wh, 6) == a['battery_rows_used'], (folder, k, 'resources'))
        charge = e['E_wash'] + e['E_inspect'] + e['E_robot_charge']
        require(abs(rig.kwh(wh) - charge) <= 1e-9, (folder, k, 'charge'))
        washed[:] = False
        washed[a['wash']] = True
        washes.update(dict.fromkeys(a['wash'], k))
        visits.update(dict.fromkeys(a['inspect'], k))
    return dict(row_days=len(errors), mae_pp=float(np.mean(np.abs(errors))*100),
                bias_pp=float(np.mean(errors)*100), coverage=float(np.mean(covered)))


def close(root=Path('runs')):
    cfg = json.loads(Path('configs/v2.json').read_text())
    expected = {f'{p}-{s}' for s in cfg['seeds'] for p in cfg['policies']}
    source = root / 'v2'
    rows = list(csv.DictReader((source / 'summary.csv').open()))
    require(len(rows) == len(expected) and {f"{r['policy']}-{r['seed']}" for r in rows} == expected, 'coverage')
    for row in rows:
        require(row['violations'] == row['clock_stops'] == '0' and float(row['ledger_error_kwh']) <= 1e-9
                and row['oracle_dominates'] == row['bound_holds'] == 'True', row)
    manifests, repeats, metrics = {}, {}, {}
    rig = Rig.read(cfg['rig'])
    plants = {s: world(s, cfg['rows'], cfg['days'], rig.pitch_m) for s in cfg['seeds']}
    for key in sorted(expected):
        for base in (source, root / 'v2-repeat') if key.endswith('-9300') else (source,):
            folder = base / key
            m = json.loads((folder / 'manifest.json').read_text())
            require(key == f"{m['policy']}-{m['seed']}" and m['t1_sha256'] == sha(root / 't1.json')
                    and m['config_sha256'] == sha(Path('configs/v2.json'))
                    and m['rig_sha256'] == sha(Path(cfg['rig'])), folder)
            for name in (*FILES, 'solves.json'):
                path = folder / name
                require(sha(path) == m['files'][name], path)
                if name in FILES:
                    records = [json.loads(line) for line in path.read_text().splitlines()]
                    require([r['day'] for r in records] == list(range(cfg['days'])), path)
                    if name == 'BELIEFS.jsonl':
                        require(all(r['source'].startswith('SolarFusion') and len(r['rows']) == cfg['rows']
                                    and r['seed'] == m['seed'] for r in records), path)
                    if base != source:
                        require(path.read_bytes() == (source / key / name).read_bytes(), path)
            if base == source:
                metrics[key] = replay(folder, plants[m["seed"]], rig)
                manifests[key] = m
            else:
                repeats[key] = m
    require(len({m['commit'] for m in [*manifests.values(), *repeats.values()]}) == 1, 'study revision')
    for name, data in [('diagnostics', metrics), ('manifests', manifests), ('repeat', repeats)]:
        with (source / f'{name}.json').open('x') as f:
            json.dump(data, f, indent=1)
    print(f'{len(manifests)} plant-years verified, {len(repeats)*len(FILES)} identical daily files')


if __name__ == '__main__':
    close()
