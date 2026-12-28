"""Rig limits, the planning block, and the one evaluator that everything else is checked against."""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, fields
from typing import Callable

import numpy as np

EPS = 1e-9


@dataclass(frozen=True)
class Rig:
    wash_min: float
    wash_wh: float
    inspect_min: float
    inspect_wh: float
    mission_wh: float
    speed_mps: float
    pitch_m: float
    night_min: float
    battery_wh: float
    reserve: float
    charge_efficiency: float

    @classmethod
    def read(cls, path):
        with open(path, newline='') as f:
            rows = [(r['quantity'], float(r['value'])) for r in csv.DictReader(f)]
        names = {f.name for f in fields(cls)}
        if len(rows) != len(names) or {k for k, _ in rows} != names:
            raise ValueError(f'rig CSV must list each of these once: {sorted(names)}')
        rig = cls(**dict(rows))
        if not all(math.isfinite(v) and v >= 0 for _, v in rows) or min(rig.wash_min, rig.wash_wh, rig.speed_mps) <= 0 \
                or not 0 < rig.charge_efficiency <= 1 or not 0 <= rig.reserve < 1:
            raise ValueError('implausible rig CSV')
        return rig

    @property
    def usable_wh(self):
        return self.battery_wh * (1 - self.reserve)

    def travel_min(self, farthest):
        """To the farthest row and back. Rows are numbered from 1 at the depot."""
        return 2 * self.pitch_m * np.asarray(farthest) / self.speed_mps / 60

    def kwh(self, wh):
        """Energy drawn at the charger."""
        return wh / self.charge_efficiency / 1000

    def use(self, wash, inspect):
        """Minutes and battery Wh of one night, from row numbers."""
        rows = [*wash, *inspect]
        if not rows:
            return 0.0, 0.0
        return (float(self.travel_min(max(rows))) + len(wash) * self.wash_min + len(inspect) * self.inspect_min,
                self.mission_wh + len(wash) * self.wash_wh + len(inspect) * self.inspect_wh)

    def fits(self, wash, inspect=()):
        minutes, wh = self.use(wash, inspect)
        return minutes <= self.night_min + EPS and wh <= self.usable_wh + EPS

    def wash_limit(self, rows):
        """Most washes in a night whose farthest row is each of `rows`; -1 if even going there is too much."""
        by_time = np.floor((self.night_min - self.travel_min(rows)) / self.wash_min + EPS)
        by_battery = math.floor((self.usable_wh - self.mission_wh) / self.wash_wh + EPS)
        return np.maximum(np.minimum(by_time, by_battery), -1).astype(int)


@dataclass(frozen=True)
class Block:
    """T decision nights for n rows. Night t is followed by day t; `dust[:, t]` settles before that day's output."""
    init: np.ndarray      # (n,) deficit this evening, 0..1
    dust: np.ndarray      # (n, T)
    reset: np.ndarray     # (T,) rain cleans every row before day t
    closed: np.ndarray    # (n, T) no access to the row on night t
    lost_kwh: Callable    # (deficit (..., T'), t (T',)) -> kWh a row loses on day t
    residual: float       # deficit just after a wash
    worst: float          # deficit cannot exceed this

    @property
    def shape(self):
        return self.dust.shape

    def step(self, deficit, t):
        """Deficit on day t given the deficit after night t's washes; the last axis of `deficit` is rows."""
        return np.minimum(np.where(self.reset[t], 0.0, deficit) + self.dust[:, t], self.worst)


def cut(block, a, b, init):
    """Nights a to b - 1 as a block of their own."""
    return Block(init, block.dust[:, a:b], block.reset[a:b], block.closed[:, a:b],
                 lambda d, t: block.lost_kwh(d, t + a), block.residual, block.worst)


def deficits(block, wash):
    """Deficit of every row on every day; `wash` is boolean (..., n, T)."""
    d, out = np.broadcast_to(block.init, wash.shape[:-1]), []
    for t in range(wash.shape[-1]):
        d = block.step(np.where(wash[..., t], block.residual, d), t)
        out.append(d)
    return np.stack(out, -1)


def evaluate(block, rig, wash, inspect=None):
    """Soiling loss, robot energy and violated limits of a schedule, or of many at once along the leading axes."""
    wash = np.asarray(wash, bool)
    inspect = np.zeros_like(wash) if inspect is None else np.asarray(inspect, bool)
    n, T = block.shape
    if wash.shape[-2:] != (n, T) or inspect.shape != wash.shape:
        raise ValueError('schedule and block differ in shape')
    row, any_ = np.arange(1, n + 1)[:, None], wash | inspect
    washes, visits, flown = wash.sum(-2), inspect.sum(-2), any_.any(-2)
    minutes = rig.travel_min((any_ * row).max(-2)) + washes * rig.wash_min + visits * rig.inspect_min
    wh = flown * rig.mission_wh + washes * rig.wash_wh + visits * rig.inspect_wh
    loss = block.lost_kwh(deficits(block, wash), np.arange(T)).sum((-1, -2))
    cost = dict(mission=rig.kwh(flown.sum(-1) * rig.mission_wh), wash=rig.kwh(washes.sum(-1) * rig.wash_wh),
                inspect=rig.kwh(visits.sum(-1) * rig.inspect_wh))
    broken = dict(time=(minutes > rig.night_min + EPS).sum(-1), battery=(wh > rig.usable_wh + EPS).sum(-1),
                  access=(any_ & block.closed).sum((-1, -2)), twice=(wash & inspect).sum((-1, -2)))
    return dict(loss=loss, **cost, total=loss + sum(cost.values()), broken=broken, violations=sum(broken.values()))
