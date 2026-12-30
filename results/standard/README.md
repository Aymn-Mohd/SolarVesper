# Standardised calendar cleaning in SolarLab

This exploratory benchmark compares a fixed cleaning calendar with the existing adaptive Ratel X dispatch. All values are simulated. “Standard” here means a common service specification within this experiment. It does not imply an industry standard or measured cleaning performance.

## Paired results

Annual means over SolarLab seeds 9300–9304. All arms use the same 40 operating rows, 480 panels, clean reference excluded, weather, dust, 365 days and access closures. A wash sets loss to 0.5% before the next day's rain reset and deposition. Gross AC includes the inverter and export limits. Net AC subtracts charger demand. Net efficiency is net AC divided by incident plane-of-array energy over panel face area. Each gain is relative to the same seed without cleaning.

| Schedule | Gross AC kWh | Charging kWh | Net AC kWh | Net gain kWh | Net efficiency | Row washes |
|---|---:|---:|---:|---:|---:|---:|
| None | 461,875.43 | 0 | 461,875.43 | 0 | 18.7480% | 0 |
| 30 days | 479,179.79 | 39.46 | 479,140.33 | 17,264.90 | 19.4484% | 486 |
| 14 days | 482,748.37 | 77.33 | 482,671.04 | 20,795.61 | 19.5916% | 1,040 |
| 7 days | 484,563.76 | 148.38 | 484,415.37 | 22,539.95 | 19.6624% | 2,080 |
| Adaptive blended estimate | 484,717.96 | 127.69 | 484,590.27 | 22,714.84 | 19.6695% | 1,760.4 |

The [adaptive comparison](../vehicles/README.md) uses the previous vehicle assignment MILP, not the earlier seven-night MPC. Adaptive dispatch beat weekly cleaning by 82.81–276.78 kWh across the five years, averaging 174.90 kWh, or 0.036% of weekly net AC. It used 15.4% fewer row washes. This is a descriptive comparison on previously examined seeds. The result does not establish a financial benefit. Equipment wear, water and labour were not priced.

## Calendar and constraints

The schedule does not observe power or soiling. Row i is first due on night 1 + floor((i−1) × interval / 40), then at the stated period. The 364 actionable nights precede days 1–364. Jobs are staggered across the interval, not concentrated on a single night. An inaccessible or over-budget job retains its due date and takes priority when feasible. Subsequent dates stay anchored to the calendar, so a delayed wash may be followed by a shorter gap. Rows 11–20 close on days 100–109 and rows 31–40 on days 250–256. Maximum gaps between completed visits were 17, 23 and 40 days for weekly, fortnightly and monthly rotations respectively. Each row received 52, 26 and 12–13 washes respectively.

Matched profiles use 25 minutes and 60.3 Wh per wash, 360 minutes per night, 480 Wh with 10% reserve and 89% charging efficiency. The rover travels out and back to the farthest assigned row at 0.5 m/s, 10 m pitch and 70 W while travelling. Charging is accounted for at the meter outside this service window. Highest battery draw was 430.66 Wh. The replay uses the actual farthest row because the earlier fixed 42.7 Wh trip approximation incorrectly rejected nine short weekly trips per year.

## Other controls

- The stock Kestrel 7 cannot execute the same wash. Its 31.1 Wh pack allows 23.325 Wh after reserve. Adding 25 minutes at 155 W hover and payload demand, the wash and the [40 simulated flights](../vehicles/flights.csv) gives a nominal battery requirement of 168.00–176.16 Wh at 25% reserve. This is an energy-only calculation at unchanged mass. A larger battery would change flight power. The drone-only monthly arm executed no washes. The joint standard arm assigned every wash to the rover and exactly matched monthly rover energy. The earlier hypothetical light cleaner is excluded.
- SolarLab's own fixed policy was also run with the park closures. Its default four-row batches, 30-day period, 45 minutes including recharging, separate central-depot trips, 50 Wh and four minutes per service differ from the matched rig. It revisited only eight distinct rows, completing 100 washes and recovering 3,817.26 kWh/year. This is an under-coverage diagnostic, not a fair comparator for monthly full coverage.

## Verification and reproduction

[Annual results](years.csv), [means](means.csv) and [daily log hashes](daily.sha256). The five matched no-clean totals reproduce the earlier simulation within 1e-9 kWh. Independent loss evaluation across 35 policy years differed by at most 6.19e-11 kWh. The battery, charger, time, access, uniqueness, reference and terminal-day checks passed. The adaptive row above is taken from the earlier vehicle experiment.

On the ZBOX use the [existing environment and flight library](../vehicles/README.md). The generator writes named files under runs/standard. Preserve previous outputs before rerunning.

    cd ~/solarvesper
    source runs/env.sh
    "$py" -m comparison.standard
    cd runs/standard
    sha256sum -c ../../results/standard/daily.sha256
