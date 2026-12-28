# SolarVesper

SolarVesper plans the night shift of a solar-farm robot. Each evening it reads how dirty every row probably is, and picks the rows to wash,
to inspect and to skip within the robot's time and battery. It also computes what a planner with perfect foresight would
have won, so every policy can be scored as a fraction of that.

It is the planning layer of [SolarLab](https://github.com/Aymn-Mohd/SolarLab), and every simulated test runs on SolarLab. All results are simulated. The robot's
costs are assumptions and placeholders until the rig is measured.

*(Formerly SolarSortie and SolPlan-MILP. Vesper: the evening star, and the bell for evening work.)*

## Mission release

The [transfer report](docs/TRANSFER.md) covers the frozen SolarFusion v5
replay and a new SolarLab study with ten power networks, five fresh seeds
and five policy arms. See the [ZBOX reproduction guide](docs/REPRODUCE.md)
and [per-seed results](results/v2/summary.csv). The original Kalman-filter
study remains available [separately](docs/INTEGRATION_REPORT.md).

## Use

```bash
pip install -e .
vesper BELIEFS.json ACTIONS.json --site site.json --rig configs/rig.csv --policy rh
```

`--site` takes the `site` object of `configs/v1.json` as a file of its own.

| Mode | `--policy` | What it does |
|---|---|---|
| Vesper-Exact | `exact` | 30-night plan, up to 40 rows, proven optimal; tonight's part is returned |
| Vesper-RH | `rh` | the same window for any number of rows, planned again every night |
| Vesper-Greedy | `greedy` | highest renewal index first; also the fallback after two solver failures |
| Vesper-Oracle | `vesper.solve.oracle` | knows the whole year; comes with a bound that no schedule can beat |
| Baselines | `threshold`, `risk` | wash the worst rows above a threshold, on the estimate or on its cautious bound |

Every plan is labelled `optimal`, `feasible_not_proven` or `greedy`. The baselines carry `feasible_not_proven`, the oracle `oracle_reference`.

## Files

```
BELIEFS  {study, seed, day, clean_kwh, rows: [{id, mu, sigma, flag, gain, last_patrol, last_wash}]}
ACTIONS  {day, wash, inspect, skip, night_min_used, battery_rows_used, label}
LEDGER   {day, E_gross, E_robot_charge, E_wash, E_inspect}
```

`mu` is the soiling ratio (1 = clean). `clean_kwh` (a clean row's recent daily output) and `last_wash` are additions to the original specification: the planner cannot price dirt
or space visits without them. `battery_rows_used` is the night's battery use counted in washed rows. In the ledger, `E_robot_charge` is
driving only, so the three costs add up. A study stores one record per line and day (`.jsonl`).

Measured rig constants go into `configs/rig.csv` (`quantity,value,unit,source`). No code changes.

## Test and reproduce

Needs a SolarLab checkout next to this one, or `SOLARLAB=/path`, and `pip install -e '.[study]'`.

```bash
./check.sh                                        # all tests, about 15 s
python3 -m vesper.study run configs/v1.json       # five plant-years, five policies
python3 -m vesper.study audit configs/v1.json     # recomputes everything from the files
```

A run refuses to start on uncommitted code or an unregistered study, and never overwrites. Results and open points:
[docs/INTEGRATION_REPORT.md](docs/INTEGRATION_REPORT.md).

## How the solver works

A wash always leaves the same residual, so the loss between two washes of a row does not depend on anything earlier. Each row becomes a path from
wash to wash, with exact costs from SolarLab's inverter model; the nights' limits tie the rows together. Pricing those limits
gives a lower bound and shows which arcs cannot be part of a better schedule. The MILP (HiGHS, through SciPy) then only sees the few that can.

MIT licence.
