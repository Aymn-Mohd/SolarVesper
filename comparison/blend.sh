#!/bin/bash
set -e
cd "$(dirname "$0")/.."
export SOLARLAB_ROOT=$HOME/Desktop/SolarLab-72h/solarlab-thesis SOLARFUSION=$HOME/sf-p1
export SOLARLAB=$SOLARLAB_ROOT T1=$PWD/runs/t1.json CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$PWD:$SOLARFUSION:$PWD/runs/deps
py=$HOME/solarfusion-mm/.venv/bin/python
mkdir -p runs/comparison
seq 9300 9304 | xargs -P 5 -n1 "$py" -m comparison.blend
"$py" -m comparison.blend validate
"$py" -m comparison.blend report
