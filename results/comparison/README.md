# SolarVesper estimator and schedule comparison

Exploratory follow-up, 29 December 2026. The five previously examined SolarLab years 9300–9304 share a plant design. Treat each seed as a paired comparison. Forty policy years do not constitute forty independent replicates.

## Estimators

Ten feed-forward networks (18 inputs, hidden widths 64 and 32, ReLU, Gaussian mean and log variance) replaced the ten frozen SolarFusion v5 power GRUs. Both ensembles used seven measured ratios and availability flags plus daily weather. The MLP used the SolarFusion training procedure on 18,240 ordinary and dry windows from layouts 200–215, augmented with missing readings. Training used 40 epochs, AdamW, learning rate 0.003, batches of 512 and seeds 498–507. Model sizes and architectures differ. No camera observations were used.

On 4,560 held-out windows from 300–303, pooled MAE / RMSE in percentage points were 0.195 / 0.376 for the MLP and 0.220 / 0.570 for SolarFusion. See validation.csv for each layout and scenario. For mission transfer, both received the original v2 meter stream without reference normalisation. Raw ensemble intervals use mean ± 1.96 mixture standard deviations. These intervals are poorly calibrated on the mission distribution.

## Controllers

Both optimisation arms solve the same seven-night reset-arc MILP. Weekly executes the full plan. MPC executes one night and replans every evening. Both truncate at year end. Each uses trailing clean export, current estimates, a constant dust increment and known access restrictions. Neither uses future weather. This wash-only comparison excludes inspections and differs from the original 30-night controller. The threshold arm ranks losses at or above 1%. The risk arm applies this rule to the loss remaining at the upper interval endpoint.

| Annual net recovery (kWh) | SolarFusion | MLP |
|---|---:|---:|
| Weekly MILP | 22,625.98 | 22,651.67 |
| Nightly MPC | 22,637.95 | 22,660.54 |
| 1% threshold | 22,653.07 | 22,666.19 |
| Risk rule | 22,668.34 | 22,653.97 |

Recovery measures export gained over no cleaning less charger energy. The MPC gain over weekly scheduling changed sign between seeds, with three improvements in five for each estimator. The leading two combinations differ by 2.15 kWh per year on average. The results do not establish a reliable winner.

## Checks and reproduction

All 4,160 optimisations returned optimal under the existing solver tolerance. No schedule violated a constraint. Maximum absolute ledger discrepancy was 6.60e-10 kWh or less. The ten SolarFusion baseline policy years matched stored v2 net recovery within 1e-9 kWh. See years.csv for individual runs and means.csv for aggregates. Coverage and capture are fractions.

From a fresh ZBOX checkout with the v2 environments, frozen inputs and passed T1 record in place, run the following commands from the project root. Use a fresh output folder for reruns since the scripts replace matching files.

    bash comparison/train.sh
    bash comparison/run.sh
    source runs/env.sh
    "$py" -m comparison.report

Training and daily records reside in runs/comparison on the ZBOX. No sealed seeds were used.

## Terminology

The [targeted Anara search](https://anara.com/ayman-mohammed/b/mcp-4c0aeaa5-fb04-5978-acff-a482ec24cd0c?chatId=mcp-4c0aeaa5-fb04-5978-acff-a482ec24cd0c) found no distinct MLIP controller for PV cleaning. The alternate word order “mixed linear integer program” occurs in [Sherif et al.](https://doi.org/10.1109/83.413169). Here MLIP is grouped with MILP. MPC describes the feedback strategy and MILP describes the optimisation problem.

## Equal-weight blend follow-up

The [validation](blend-validation.csv) and [annual results](blend-years.csv) use all 20 models, ten per family, without retraining or adjusting weights. The mixture variance includes both the mean predicted variance and variance between model means. Annual means for the same five seeds follow.

| Policy | Blended net kWh/year | Change vs SolarFusion | Change vs MLP |
|---|---:|---:|---:|
| Weekly MILP | 22,637.41 | +11.42 | −14.26 |
| Nightly MPC | 22,651.95 | +14.00 | −8.60 |
| 1% threshold | 22,660.43 | +7.37 | −5.76 |
| Risk rule | 22,663.79 | −4.55 | +9.82 |

Validation MAE was 0.207 percentage points, RMSE 0.469 points and coverage 96.71%. Mission coverage fell to 46.3–48.5% depending on policy. The blend never beat both individual means for the same policy. All 2,080 solves passed, with zero constraint violations and maximum ledger discrepancy below 4.8e-10 kWh. Use `bash comparison/blend.sh` after the two single-model runs. The separate [vehicle experiment](../vehicles/README.md) changes the dispatch and travel model, so compare vehicle arms within that experiment only.
