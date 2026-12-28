"""One night: BELIEFS in, ACTIONS out."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from .core import Block, Rig, evaluate
from .solve import greedy, pack, solve

EXACT_ROWS = 40
POLICIES = ('exact', 'rh', 'greedy', 'threshold', 'risk')
SITE = {'residual', 'worst', 'dust_per_day', 'window', 'last_day', 'threshold', 'z95', 'visit_gap', 'visit_after_wash', 'regret_nights', 'time_limit', 'closed'}


def closed(site, n, days):
    """(n, len(days)): nights on which the access calendar shuts a row. Ranges include both ends."""
    out, row, day = np.zeros((n, len(days)), bool), np.arange(1, n + 1)[:, None], np.asarray(days)
    for c in site['closed']:
        out |= (row >= c['rows'][0]) & (row <= c['rows'][1]) & (day >= c['days'][0]) & (day <= c['days'][1])
    return out


def read(belief, site):
    """Checked arrays from a BELIEFS record. `clean_kwh` and the rows' `last_wash` are additions to the PRD's schema."""
    if set(site) != SITE:
        raise ValueError(f'site config must have exactly {sorted(SITE)}')
    rows = sorted(belief['rows'], key=lambda r: r['id'])
    if not rows or [r['id'] for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError('row ids must be 1..n')
    mu, sigma = (np.array([r[k] for r in rows], float) for k in ('mu', 'sigma'))
    if not np.isfinite([mu, sigma]).all() or (sigma < 0).any() or (mu <= 0).any() or not math.isfinite(belief['clean_kwh']) or belief['clean_kwh'] < 0:
        raise ValueError('implausible beliefs')
    since = {k: np.array([math.inf if r[k] is None else belief['day'] - r[k] for r in rows]) for k in ('last_patrol', 'last_wash')}
    return mu, sigma, since


def visits(deficit, sigma, washed, since, shut, value, site, rig):
    """Rows whose uncertainty is worth a visit. The regret of deciding on the estimate is the expected loss of a normal
    belief around the deficit at which tonight's decision flips; a visit must save more than it costs."""
    flip = deficit[washed].min() if washed else site['residual'] + rig.kwh(rig.wash_wh) / max(value * site['window'], 1e-12)
    away = abs(deficit - flip) / np.maximum(sigma, 1e-12)
    tail = np.array([math.erfc(a / math.sqrt(2)) / 2 for a in away])
    regret = value * site['regret_nights'] * sigma * (np.exp(-away ** 2 / 2) / math.sqrt(2 * math.pi) - away * tail)
    gain = regret - rig.kwh(rig.inspect_wh)
    ok = (gain > 0) & ~shut & (since['last_patrol'] >= site['visit_gap']) & (since['last_wash'] >= site['visit_after_wash'])
    ok[washed] = False
    out = []
    for i in np.argsort(-gain, kind='stable'):
        if ok[i] and rig.fits([j + 1 for j in washed], [j + 1 for j in (*out, i)]):
            out.append(int(i))
    return out if washed or gain[out].sum() > rig.kwh(rig.mission_wh) else []


def plan(belief, site, rig, policy):
    """Returns (ACTIONS record, solve info)."""
    if policy not in POLICIES:
        raise ValueError(policy)
    mu, sigma, since = read(belief, site)
    n, day = len(mu), belief['day']
    if policy == 'exact' and n > EXACT_ROWS:
        raise ValueError(f'exact mode takes up to {EXACT_ROWS} rows; use rh')
    T, info = min(site['window'], site['last_day'] - day), dict(label='feasible_not_proven')
    deficit, wash, look = np.clip(1 - mu, 0, site['worst']), [], []
    if T > 0:
        shut = closed(site, n, range(day, day + T))
        if policy in ('threshold', 'risk'):
            if policy == 'risk':
                deficit = np.maximum(0, 1 - (mu + site['z95'] * sigma))
            wash = pack(np.argsort(-deficit, kind='stable'), rig, (deficit >= site['threshold']) & ~shut[:, 0])
        else:
            block = Block(deficit, np.full((n, T), site['dust_per_day']), np.zeros(T, bool), shut,
                          lambda d, t: belief['clean_kwh'] * d, site['residual'], site['worst'])
            if policy == 'greedy':
                schedule, info = greedy(block, rig), dict(label='greedy')
            else:
                schedule, info = solve(block, rig, site['time_limit'])
            if evaluate(block, rig, schedule)['violations']:
                raise RuntimeError('the schedule breaks a limit')
            wash = np.flatnonzero(schedule[:, 0]).tolist()
            look = visits(deficit, sigma, wash, since, shut[:, 0], belief['clean_kwh'], site, rig)
    wash, look = sorted(i + 1 for i in wash), sorted(i + 1 for i in look)
    return record(day, n, wash, look, info['label'], rig), info


def record(day, n, wash, look, label, rig):
    minutes, wh = rig.use(wash, look)
    return dict(day=day, wash=wash, inspect=look, skip=sorted(set(range(1, n + 1)) - set(wash) - set(look)),
                night_min_used=round(minutes, 6), battery_rows_used=round(wh / rig.wash_wh, 6), label=label)


def main():
    p = argparse.ArgumentParser(description='Plan tonight: BELIEFS.json in, ACTIONS.json out.')
    p.add_argument('beliefs')
    p.add_argument('actions', help='must not exist yet')
    p.add_argument('--site', required=True)
    p.add_argument('--rig', required=True)
    p.add_argument('--policy', choices=POLICIES, default='rh')
    a = p.parse_args()
    out, _ = plan(json.loads(Path(a.beliefs).read_text()), json.loads(Path(a.site).read_text()), Rig.read(a.rig), a.policy)
    with open(a.actions, 'x') as f:
        f.write(json.dumps(out) + '\n')


if __name__ == '__main__':
    main()
