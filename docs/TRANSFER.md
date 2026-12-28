# SolarVesper mission integration · 28 December 2026

## Decision

The rolling MILP did not improve average net recovery over either simple
rule. The risk rule led by 35 kWh per plant-year over the MILP and used
22 kWh less robot energy. Five seeds support a descriptive comparison only.

| Policy | Mean capture | Net recovery, kWh/year | Robot kWh/year | Washes/year |
|---|---:|---:|---:|---:|
| Risk rule | 96.95% | 22,668 | 132.9 | 1,744 |
| 1% threshold | 96.86% | 22,653 | 147.1 | 1,934 |
| Vesper-RH | 96.75% | 22,633 | 154.6 | 2,028 |
| Oracle reference | 100% | 23,334 | 124.4 | 1,642 |

Capture is averaged per seed. The MILP scheduled 437 visits per year on
average under the frozen regret rule. Those visits incurred a cost even
though this power-only deployment had no image updates.

**Uncertainty failed the 90% coverage target.** Across 73,000 Vesper-RH
row-days, mean absolute error was 0.703 percentage points and bias was
−0.567 points. The nominal 95% band covered only 46.76%. The risk rule
also had poor coverage (46.42%). Treat its bound as a heuristic. A new
calibration study should use independent layouts before deployment.

## Engineering checks

| Gate | Evidence |
|---|---|
| T1 | Exact P6 replay and direct service comparison |
| T2 | 48 of 48 small cases agree with brute force |
| T3 | Zero violations across 25 policy years |
| T4 | Oracle dominated on every seed, within 1.45 kWh of its bound |
| T5 | Seed 9300 reproduced all 15 daily files byte for byte |
| T6 | Nightly window feasibility and all 365,000 row history records checked |
| T7 | All 9,125 daily ledgers replayed, maximum annual mismatch 8.74 × 10⁻¹¹ kWh or less |
| T8 | Slowest nightly solve 1.915 seconds against a 300-second limit |

All 1,820 active rolling solves returned optimal for their planning window.
The terminal day has no next night. CPU wall time averaged 162.3 seconds
per MILP year and 66.4 seconds per oracle year. Runs overlapped.

## What was tested

SolarLab simulated five 365-day plants with 40 operating rows and one
clean reference each. The [registration](prereg/v2.md) fixes seeds
9300–9304, thresholds, costs and policy choices. Each policy experiences
the same weather and meter disturbances within a seed. Its own actions
change subsequent soiling and observations. Robot energy includes travel,
washing, visits and charger losses. All rig costs are placeholders.

T1 reproduced all 12,800 saved v5 P6 records, the verdict and the tuned
file digest exactly in 79.1 seconds on CPU. This establishes software
equivalence for that replay. The new mission uses ten frozen power networks
as an equal mixture. Its inputs are seven daily meter ratios and current
weather. Missing history is masked. No camera images match these missions.
Visits cost energy but supply no image correction. Gain tracking is inactive.

## Interpretation for the thesis

- **RQ1** uses the [post-run diagnostics](../results/v2/diagnostics.json).
  Bias is estimated minus true soiling ratio. Coverage uses the mean plus
  or minus 1.96 mixture standard deviations. These intervals have no new
  calibration on this plant. Their coverage is a transfer diagnostic.
- **RQ2** uses the [policy comparison](../results/v2/summary.csv).
  Value is the reduction in lost export relative to no action, less robot
  energy. Capture divides value by the same seed's oracle value. The
  oracle is a feasible reference with a separate mathematical bound.
- **RQ3** still needs measured rig and rover constants. Nothing here
  validates field performance.

The [first study](INTEGRATION_REPORT.md) used different seeds, a Kalman
filter and simulated inspection updates. Differences between studies
cannot be attributed to the estimator alone. The original external
SolPlan script was unavailable. Small-instance brute force provides
the independent exactness check.

See the [reproduction guide](REPRODUCE.md), [T1 record](../results/v2/t1.json),
[run manifests](../results/v2/manifests.json) and [repeat manifests](../results/v2/repeat.json).
