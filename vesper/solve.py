"""Wash schedules for one block: reset-arc MILP with a proven bound, greedy fallback, and the clairvoyant oracle."""
from __future__ import annotations

import logging
import time

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from .core import cut, deficits, evaluate

log = logging.getLogger('vesper')
GAP = 1e-6  # relative gap at which a solve counts as optimal


def arc_costs(block, rig):
    """cost[i, c + 1, t]: kWh that row i loses if it is washed on night c and next on night t, that second wash included.
    c = -1 is the block start, t = T its end. Exact, because a wash always leaves the same residual. inf: not possible."""
    n, T = block.shape
    out = np.full((n, T + 1, T + 1), np.inf)
    for c in range(-1, T):
        d, total = np.where(c < 0, block.init, block.residual), np.zeros(n)
        if c < 0:
            out[:, 0, 0] = 0
        for t in range(max(c, 0), T):
            d = block.step(d, t)
            total = total + block.lost_kwh(d[:, None], np.array([t]))[:, 0]
            out[:, c + 1, t + 1] = total
    out[:, :, :T] += np.where(block.closed | (rig.wash_limit(np.arange(1, n + 1)) < 1)[:, None], np.inf, rig.kwh(rig.wash_wh))[:, None]
    return out


def assemble(cost, keep, rig):
    """The MILP over the arcs in `keep`: min cost . v, flow . v = rhs, cap . v <= 0, with v = arcs, then `flown` per night."""
    n, T = cost.shape[0], cost.shape[2] - 1
    row, c, t = np.nonzero(keep)
    c = c - 1
    limit = rig.wash_limit(np.arange(1, n + 1))
    most = max(int(limit.max()), 0)  # washes of a night <= most, and none unless flown
    A, into, out, start, one = len(c), np.flatnonzero(t < T), np.flatnonzero(c >= 0), np.flatnonzero(c < 0), np.ones
    N, nights = A + T, np.arange(T)
    flow = sp.coo_matrix((np.r_[one(len(into)), -one(len(out)), one(len(start))],
                          (np.r_[row[into] * T + t[into], row[out] * T + c[out], n * T + row[start]], np.r_[into, out, start])), (n * T + n, N))
    # A far row leaves less time: washes <= limit[i] if row i is one of them.
    cap = [sp.coo_matrix((np.r_[one(len(into)) + (row[into] == i) * float(most - m), np.full(T, -float(most))],
                          (np.r_[t[into], nights], np.r_[into, A + nights])), (T, N))
           for i, m in [(-1, most), *((i, limit[i]) for i in np.flatnonzero((limit < most) & (limit >= 1)))]]
    return dict(cost=np.r_[cost[row, c + 1, t], np.full(T, rig.kwh(rig.mission_wh))], flow=flow.tocsr(),
                rhs=np.r_[np.zeros(n * T), one(n)], cap=sp.vstack(cap).tocsr(), row=row, t=t, most=most)


def relax(cost, rig, longest=25):
    """(bound, slack). The night limits are priced instead of enforced and each row takes its cheapest path, so no schedule
    costs less than `bound`, and none that uses an arc costs less than `bound` + its slack. Any prices give a valid bound;
    the LP, which leaves out most arcs longer than `longest`, gives good ones."""
    n, T = cost.shape[0], cost.shape[2] - 1
    c, t = np.arange(-1, T)[:, None], np.arange(T + 1)
    m = assemble(cost, np.isfinite(cost) & ((t - c <= longest) | (c < 0) | (t == T)), rig)
    r = linprog(m['cost'], A_ub=m['cap'], b_ub=np.zeros(m['cap'].shape[0]), A_eq=m['flow'], b_eq=m['rhs'], bounds=(0, 1), method='highs-ipm')
    price = np.maximum(-r.ineqlin.marginals[:T], 0) if r.status == 0 else np.zeros(T)
    priced = cost + np.r_[price, 0]
    ahead, back = np.zeros((n, T + 2)), np.zeros((n, T + 2))  # node k: washed on night k - 1; 0 the start, T + 1 the end
    for k in range(1, T + 2):
        ahead[:, k] = (ahead[:, :k] + priced[:, :k, k - 1]).min(1)
    for k in range(T, -1, -1):
        back[:, k] = (priced[:, k, k:] + back[:, k + 1:]).min(1)
    slack = ahead[:, :-1, None] + priced + back[:, None, 1:] - ahead[:, -1, None, None]
    return float(ahead[:, -1].sum() + np.minimum(rig.kwh(rig.mission_wh) - m['most'] * price, 0).sum()), slack


def solve(block, rig, time_limit=300.0, gap=GAP):
    """Returns (wash, info). Labels: optimal, feasible_not_proven, greedy.

    Only arcs whose slack is within `room` enter the MILP. If its optimum lies within `room` of the bound, a better schedule
    would need no other arc, so the optimum holds over all arcs; otherwise `room` grows. A wider `gap` stops earlier, at a point
    that does not depend on the clock; the result is still called optimal only if it is proven to within GAP."""
    n, T = block.shape
    end, cost = time.monotonic() + time_limit, arc_costs(block, rig)
    bound, slack = relax(cost, rig)
    room, best, failed = 0.02, None, 0
    while failed < 2:
        keep = slack <= room
        m = assemble(cost, keep, rig)
        r = milp(m['cost'], constraints=[LinearConstraint(m['flow'], m['rhs'], m['rhs']), LinearConstraint(m['cap'], -np.inf, 0)],
                 bounds=Bounds(0, 1), integrality=np.ones(len(m['cost'])), options=dict(time_limit=max(end - time.monotonic(), 1), mip_rel_gap=gap))
        whole = keep.sum() == np.isfinite(cost).sum()
        if r.status == 2 and not whole:  # too few arcs for any schedule
            room *= 4
            continue
        if r.x is None:
            failed += 1
            log.warning('MILP attempt failed: %s', r.message)
            continue
        wash, into = np.zeros((n, T), bool), np.flatnonzero((r.x[:len(m['t'])] > .5) & (m['t'] < T))
        wash[m['row'][into], m['t'][into]] = True
        e = evaluate(block, rig, wash)
        if e['violations'] or e['total'] > r.fun + 1e-6 * max(1, abs(r.fun)):
            failed += 1
            log.warning('MILP result rejected by the evaluator: %s against %s', e, r.fun)
            continue
        total = float(e['total'])
        if best is None or total < best[1]['total']:
            best = wash, dict(label='feasible_not_proven', total=total, bound=bound, failed=failed, clock=r.status == 1)
        if r.status != 0:
            return best
        total = best[1]['total']
        if whole or total - bound <= room:
            bound = min(total, max(bound, float(r.mip_dual_bound)))
        if total - bound <= gap * max(1, total) or whole:
            best[1].update(label='optimal' if total - bound <= 2 * GAP * max(1, total) else 'feasible_not_proven', bound=bound)
            return best
        room = max(4 * room, total - bound)
    if best:
        return best
    log.warning('falling back to greedy')
    wash = greedy(block, rig)
    return wash, dict(label='greedy', total=float(evaluate(block, rig, wash)['total']), bound=bound, failed=failed, clock=True)


def pack(order, rig, allowed):
    """Row indices taken in the given order, passing over any that no longer fit into the night."""
    out = []
    for i in order:
        if allowed[i] and rig.fits([j + 1 for j in (*out, i)]):
            out.append(int(i))
    return out


def greedy(block, rig):
    """Night by night, highest renewal index first: kWh per day that a wash wins back. A row qualifies if that pays for
    the wash within the time it takes to go round the plant once."""
    n, T = block.shape
    wash, d = np.zeros((n, T), bool), block.init
    round_ = max(1.0, n / max(1, rig.wash_limit(np.arange(1, n + 1)).max()))
    for t in range(T):
        at = np.array([t])
        index = (block.lost_kwh(d[:, None], at) - block.lost_kwh(np.full((n, 1), block.residual), at))[:, 0]
        gain = index * min(round_, T - t) - rig.kwh(rig.wash_wh)
        chosen = pack(np.argsort(-index, kind='stable'), rig, (gain > 0) & ~block.closed[:, t])
        if gain[chosen].sum() > rig.kwh(rig.mission_wh):
            wash[chosen, t] = True
        d = block.step(np.where(wash[:, t], block.residual, d), t)
    return wash


def windows(block, rig, time_limit, gap, length=60, keep=30):
    """A long block as overlapping windows, each solved to `gap`; the first `keep` nights of a window are carried out."""
    (n, T), d = block.shape, block.init
    wash, info = np.zeros((n, T), bool), []
    for a in range(0, T, keep):
        b = min(a + length, T)
        plan, i = solve(cut(block, a, b, d), rig, time_limit, gap)
        end = T if b == T else a + keep
        wash[:, a:end] = plan[:, :end - a]
        d = deficits(cut(block, a, end, d), wash[:, a:end])[:, -1]
        info.append(i)
        if b == T:
            break
    total, bound = float(evaluate(block, rig, wash)['total']), relax(arc_costs(block, rig), rig)[0]
    return wash, dict(label='greedy' if any(i['label'] == 'greedy' for i in info) else 'feasible_not_proven', total=total, bound=bound,
                      failed=sum(i['failed'] for i in info), clock=any(i['clock'] for i in info), windows=len(info))


def oracle(block, rig, time_limit=300.0, gap=3e-4):
    """Best schedule found when the whole realised path is known, and a bound no schedule can beat. Rain leaves every row
    clean whatever was done before, so the season splits exactly into pieces that start on rain days."""
    n, T = block.shape
    starts = sorted({0, *np.flatnonzero(block.reset).tolist(), T})
    wash, info = np.zeros((n, T), bool), []
    for a, b in zip(starts, starts[1:]):
        wash[:, a:b], i = (solve if b - a <= 60 else windows)(cut(block, a, b, block.init if a == 0 else np.zeros(n)), rig, time_limit, gap)
        info.append(dict(nights=[a, b], **i))
    return wash, dict(total=float(evaluate(block, rig, wash)['total']), bound=sum(i['bound'] for i in info), clock=any(i['clock'] for i in info), pieces=info)
