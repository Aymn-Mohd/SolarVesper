# Integration report, 2026-12-28

Everything is simulated, on SolarLab `90775e2`. The robot's costs are assumptions and placeholders.

## Result

Five plant-years (seeds 9200-9204, 40 rows, 365 days). Means over seeds, from `results/v1b/summary.csv`:

| Policy | Capture of the oracle | Range | Value, kWh | Robot energy, kWh | Value per robot kWh | Washes | Visits |
|---|---:|---|---:|---:|---:|---:|---:|
| Threshold, 1% | **0.9928** | 0.988-0.997 | 27,688 | 121.5 | 228 | 1,592 | 0 |
| Vesper-RH | 0.9901 | 0.980-0.996 | 27,643 | 141.0 | 196 | 1,838 | 407 |
| Risk-averse | 0.9773 | 0.965-0.991 | 27,357 | 97.6 | **280** | 1,258 | 0 |
| Vesper-Oracle | 1 | | 27,844 | 121.3 | 230 | 1,600 | 0 |

**The planner does not beat the simple rule here.** SolarLab's tuned 1% threshold captured more than Vesper on all five seeds, with less
robot energy. Perfect foresight would add only 0.7% to it, so the scenario leaves a planner little to win.

What the stored runs show about the reasons:

- Washing is cheap (0.07 kWh against about 0.33 kWh a day for each point of dirt on a row), so any rule that keeps washing does well.
- The placeholder battery allows six washes a night. The 14-row time limit never binds.
- Vesper washes 247 rows more a year. Between 40 and 68 of its washes per year hit rows already cleaner than a wash leaves them (threshold: 3 to 16), mostly in the
  two weeks after rain, when SolarLab has no dust fall. Vesper is not told about that.
- 407 visits a year lowered the rms belief error by only 0.004 to 0.010 points, from about 0.27.

These are observations, not tested causes. Nothing was tuned after seeing them.

## Checks

| | Test | Result |
|---|---|---|
| T1 | SolarFusion service reproduces the frozen v5 numbers | **Not run.** Weights and data are on the lab PC, which could not be reached |
| T2 | Exact mode equals brute force | Pass, 48 of 48 SolarLab instances, to 1e-4 kWh, up to 2^18 schedules each |
| T3 | No violated limit | Pass, 0 in 25 plant-years |
| T4 | No policy above the oracle | Pass on every seed; the oracle is within 1.2 kWh of a proven bound in each year |
| T5 | Same bytes twice | Pass: all 20 policy years of the second run equal the first |
| T6 | Night-to-night handover | Pass: each window is checked on all its nights before its first night is used |
| T7 | End to end, ledger closed | Pass: evaluator and ledger agree within 7.4e-10 kWh over a year |
| T8 | 40 rows x 30 nights | Median about 0.5 s, slowest 4.3 s on a busy machine (limit 300 s) |

364 of 365 nights per year were solved to proven optimality; on the last day there is nothing to plan.
Wall time per plant-year: Vesper about 150 s, oracle about 70 s, CPU only.

## Differences from the specification

1. **No reference implementation.** `/workspace/solplan/solplan_milp.py` is not on this machine, so the solver was written from the specification and not compared with it.
2. **Beliefs come from SolarLab's own power-only Kalman filter**, the fallback the specification names (`estimator-only`). They are not SolarFusion's.
3. **No flow reformulation and no 12-row cap** were needed.
4. **The oracle is labelled a reference.** It is not proven optimal, but its distance from the best possible is bounded.
5. `BELIEFS` gained `clean_kwh` and `last_wash`. Studies store one record per line.
6. Travel energy is a fixed amount per night flown, enough to reach row 40 and return. The regret rule's exact form is ours: regret counts for one night.
7. The first run had a weak oracle on seed 9203. The fix and the full rerun are described in `docs/prereg/v1.md`.

## Open

- T1 and the new SolarFusion study are now documented in the [transfer report](TRANSFER.md). The original v1 results above are unchanged.
- Measured rig constants. The battery is the limit that matters most.
- A next study needs its own registration and new seeds. Candidates: tell the planner about rain, and require a margin before it washes.
- **Thesis use.** Supports the planning section as a bound on what planning can add (0.7% over a tuned threshold in this scenario), and as a negative result for the
  MILP. It does not support a claim that Vesper is the better policy.
