# Reproducing the SolarFusion transfer study

Run from a fresh SolarVesper checkout on the ZBOX. The original study
revision is `5120bea`. The release adds audit scripts, tests and reports.
Use Python 3.12.16. The package versions in
[environment.txt](../results/v2/environment.txt) record the CPU run.
The torch wheel supports CUDA, but the wrapper hides GPUs.

The wrapper expects the existing private inputs in these locations.

- `~/sf-p1` at `eb7a263` with the frozen P6 result, predictions, tuned
  settings, layout data and validation weights 498–507. Original P6 result
  revision `b67bd77`. See [T1 hashes](../results/v2/t1.json).
- `~/Desktop/SolarLab-72h/solarlab-thesis` at `2ba84d0` with the original
  SolarLab data tree. This is both the P6 input root and mission simulator.
- `~/solarfusion-mm/.venv/bin/python` with SolarFusion dependencies.
  Add pvlib and h5py locally in the fresh checkout as below.

```bash
~/.local/bin/uv pip install --python ~/solarfusion-mm/.venv/bin/python \
  --target runs/deps --no-deps pvlib==0.16.1 h5py==3.16.0
./mission.sh t1
./mission.sh tests
./mission.sh run configs/v2.json --jobs 10
./mission.sh run configs/v2.json --seed 9300 --out runs/v2-repeat --jobs 5
./mission.sh audit configs/v2.json
./mission.sh verify
```

T1 runs the frozen P6 calculations in memory. It checks exact equality of
the full results object including the verdict, excluding timing and host
metadata. A separate test compares the mission adapter directly with P6
power inference. The v2 transfer policy and ensemble are new.

Completed policy years under `runs/v2` each have a manifest. Resume a
missing policy year with, for example,
`./mission.sh run configs/v2.json --seed 9300 --policy vesper`.
Move an interrupted directory without a manifest to a separate archive
first. No run overwrites existing evidence. Use the same source revision
for all years. Run the audit once all manifests exist. The verifier checks
the audit and compares the repeat, excluding solver timing and machine
metadata from byte equality. To rerun the audit, use a fresh output
directory with links to the original policy folders and pass `--out`.

The private repository stores summaries and hashes. The raw daily files,
weights and original P6 results stay on the ZBOX.
