#!/bin/bash
set -eu
cd "$(dirname "$0")"
export SOLARLAB_ROOT=$HOME/Desktop/SolarLab-72h/solarlab-thesis SOLARFUSION=$HOME/sf-p1
export SOLARLAB=$SOLARLAB_ROOT T1=$PWD/runs/t1.json CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$PWD:$SOLARFUSION:$PWD/runs/deps
py=$HOME/solarfusion-mm/.venv/bin/python
mkdir -p runs
if [ "$1" = t1 ]; then
    cd "$SOLARFUSION"
    exec "$py" -m vesper.fusion
fi
if [ "$1" = tests ]; then exec "$py" -m pytest -q; fi
if [ "$1" = verify ]; then exec "$py" -m vesper.verify; fi
exec "$py" -m vesper.study "$@"
