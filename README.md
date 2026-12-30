# SolarVesper

SolarVesper schedules overnight cleaning and inspection for photovoltaic plants in [SolarLab](https://github.com/Aymn-Mohd/SolarLab). It chooses which rows to wash, inspect or skip while respecting battery capacity, travel time and access restrictions.

## Simulation results

Across five simulated years on a 40-row plant, adaptive dispatch recovered **22,715 kWh per year** after charging. It used **15.4% fewer row washes** than a weekly rotation and recovered an additional 175 kWh per year on average. Vehicle loads and wash costs are simulated assumptions.

![Mean annual net recovery and row washes for monthly, fortnightly, weekly and adaptive schedules](docs/figures/calendar.png)

[Cleaning calendars](results/standard/README.md) · [Rover and drone constraints](results/vehicles/README.md) · [MLP, SolarFusion and MPC comparison](results/comparison/README.md)

### How much does the estimate matter?

In a separate experiment with a fixed travel charge, the 1% threshold beat the rolling mixed-integer linear programme (MILP) in all five years. Each point below compares two policies under the same weather. Positive values favour the rule.

<img src="docs/figures/paired.png" width="550" alt="Per-seed net recovery differences for threshold and risk rules relative to the rolling MILP">

Giving the planners the true current soiling state reversed the ranking. Both recovered over 99.7% of the net energy achieved by the perfect-foresight reference. This exploratory test reused the same five years.

<img src="docs/figures/true_state.png" width="550" alt="Shortfall from the foresight reference with estimated and true soiling">

The nominal 95% intervals covered only 46.8% of row-days under the rolling MILP. The chart shows the variation in coverage and bias across seeds.

<img src="docs/figures/belief.png" width="550" alt="Soiling interval coverage and signed estimation bias by weather seed">

## Study records

[Transfer results](docs/TRANSFER.md) · [Per-seed measurements](results/v2/summary.csv) · [Kalman filter baseline](docs/INTEGRATION_REPORT.md) · [Reproduction guide](docs/REPRODUCE.md)

The planner runs locally with NumPy and SciPy. Replaying the full estimator study requires separate SolarLab data and frozen SolarFusion weights.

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
