# Vehicle limits and annual PV export in SolarLab

29 December 2026 · Exploratory simulation · SolarVesper

## Decision

Use the Ratel X as the modelled cleaner and the Kestrel 7 as an inspection platform. In this study the drone has no measured cleaning tool. Adding a hypothetical lightweight unit gives a small conditional gain. The study cannot establish that either airframe or rover can physically wash these panels.

Five paired SolarLab years (9300–9304) use one 40-row design plus an excluded reference row. The six primary arms use matching exogenous weather, deposition, meter errors and layout within each seed. Each policy sees its own history after its own washes. Seeds have already been analysed, so this is exploratory. Raw [annual records](years.csv) and [flight records](flights.csv) accompany this report.

| Operating mode | Gross AC kWh | Charger kWh | Net kWh | Net gain kWh | Net efficiency |
|---|---:|---:|---:|---:|---:|
| No cleaning | 461,875.43 | 0 | 461,875.43 | 0 | 18.7480% |
| Ratel X with assumed wash tool | 484,717.96 | 127.69 | 484,590.27 | 22,714.84 | 19.6695% |
| Kestrel with standard wash demand | 461,875.43 | 0 | 461,875.43 | 0 | 18.7480% |
| Kestrel scouting and Ratel washing | 484,717.96 | 128.92 | 484,589.04 | 22,713.61 | 19.6695% |
| Hypothetical light drone wash only | 478,358.66 | 5.59 | 478,353.07 | 16,477.65 | 19.4164% |
| Ratel plus hypothetical light drone wash | 484,882.27 | 128.96 | 484,753.31 | 22,877.88 | 19.6762% |

Means over seeds. Gross is simulated AC export after clipping and curtailment. Net subtracts meter-side vehicle charging. The annual gain uses the same year's no-clean baseline. Efficiency divides energy by integrated plane-of-array irradiance times module face area (480 modules, 2.278 × 1.134 m). Net efficiency includes robot demand and is distinct from module conversion efficiency. Ratel cleaning raised net efficiency by 0.9215 percentage points. Mean within-year relative net gain was 4.9343%. Ratios are averaged after calculation within seeds.

## What the planner decides

The power-only blend combines ten SolarFusion GRUs and ten MLPs with equal weights. For each row the planner computes max(0, 1 − mean − 1.96 SD) from the preceding seven observations including today. It requires at least 1% estimated loss. The multiplier is a heuristic because mission interval coverage was poor. A wash leaves 0.5% loss before next-day rain and deposition.

Each evening a separate assignment MILP maximises estimated avoided loss minus charging energy. It multiplies loss above the residual by recent average clean AC per row and up to seven remaining days. This is a one-night dispatch with a seven-day benefit estimate. It differs from the seven-night MPC in the [estimator comparison](../comparison/README.md). It excludes the reference, duplicate assignments, terminal-night actions, rows 11–20 on days 100–109 and rows 31–40 on days 250–256 (inclusive, zero-based days). It checks the route fit and gap against rover width. Rows have 12 portrait modules at 25° and 10 m pitch.

- Ratel X uses a 480 Wh battery, 10% reserve, 0.5 m/s, 60 W drive plus 10 W payload. Travel is a depot round trip to the farthest selected row along the headland. Each wash adds 25 minutes and 60.3 Wh including within-row work. The model permits seven nearby rows or six distant rows if feasible. Peak draw was 431.43 Wh. The 360-minute shared window includes travel, washing and flight, with no concurrent operations. Each vehicle starts charged and uses an assumed 89% charger efficiency.
- Kestrel 7 uses a 31.1 Wh pack and 25% reserve. The SolarLab CPU flight controller flew from a west-side central pad across one row at 3.2 m and returned. All 40 row sorties completed on seed 9300, drawing 1.12–7.24 Wh. Route costs were reused across the five small layout jitters. No battery swap is allowed. A standard wash already exceeds 23.325 Wh usable before flight or hover. Zero drone-standard recovery means no feasible wash could be assigned.
- The light tool scenario assumes 10 Wh per row plus a minute at 155 W hover and payload demand on top of the flight. At most one drone row per night is allowed. The assumed cleaning result matches a ground wash. No fluid, payload mass, wash contact, wind, obstacle-rich navigation or field calibration was simulated. These are optimistic engineering assumptions.
- In the scouting arm the drone visits the highest-scoring eligible row. No camera-derived measurement enters the estimator. Scouting therefore tests overhead only. It consumed 1.23 extra kWh/year on average. The joint light-tool gain over ground alone averaged 163.04 kWh/year (121.76–200.83 across seeds), about 0.034% of UGV net export.

## Connection to the archived Isaac Sim runs

The linked thesis work provided Europe and Desert inspection passes. The [view audit](views.csv) counts annotated whole panels, checks frame numbering and 5 Hz timestamps and cross-checks the side-camera counts against the recorded ROS checks. Europe had 2,553 of 2,573 side frames with a whole panel and Desert 1,867 of 2,290. Both nadir and oblique virtual drone passes had a whole panel in 150 of 150 frames per site. Routes, framing and clip lengths differ, so these counts cannot rank sensor performance. The inspection clips have no matched wash or electrical ground truth. Their synthetic dust classes were never converted to power loss. Annual results use the SolarLab CPU plant, independently of these clips. No new Isaac renders or real cleaning trials were performed.

## Sensitivity and verification

The [sensitivity runs](sensitivity.csv) reuse the same seeds. The joint arm gained 52.63 kWh/year over Ratel alone when aerial cleaning removed half the excess above residual. Raising tool demand to 18 Wh while retaining full effectiveness left only 11 of 40 rows accessible by air and gave 161.33 kWh/year more than ground alone. Raising ground reserve to 20% in the UGV-only arm reduced net energy by 124.81 kWh/year. These are conditional scenarios, not forecasts of field performance.

The [replay audit](audit.txt) checked all 18,250 daily records, including the repeated no-clean control in sensitivity runs. It reconstructed next-day loss and AC power, checked per-night assignments, time, access, energy and battery accounting, and reconciled totals within 1.17e-10 kWh. The [four regression checks](tests.txt) exercise unavailable vehicles, blocked rows, short nights, near versus distant rows and tighter reserves. Replaying the records checks internal consistency only.

## Reproduction on the ZBOX

Use the [v2 environment](../../docs/REPRODUCE.md), the original estimator checkpoints and SolarLab thesis checkout 2ba84d0. The vehicle profiles and CPU flight code are in ~/Desktop/SolarLab-72h/SolarLab-drone ([checksums](profiles.sha256)). The archived camera records are in sibling directory leul_runs_side. Run from the SolarVesper root in a fresh checkout. Preserve existing run folders before repeating because the scripts write named outputs.

    bash comparison/train.sh
    bash comparison/run.sh
    bash comparison/blend.sh
    bash comparison/vehicle.sh flight
    bash comparison/vehicle.sh years
    bash comparison/vehicle.sh sensitivity
    bash comparison/vehicle.sh check

Raw files on the ZBOX are under ~/solarvesper/runs/vehicles. Run `sha256sum -c ../../results/vehicles/daily.sha256` from there to verify the [archived logs](daily.sha256). The annual results in this report copy years.csv and sensitivity/years.csv from that directory. All tests use synthetic data. The new assignments are an experimental planner in comparison/vehicles.py, separate from the released v1.0 CLI.
