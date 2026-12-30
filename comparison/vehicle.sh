#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export SOLARLAB_ROOT=$HOME/Desktop/SolarLab-72h/solarlab-thesis SOLARFUSION=$HOME/sf-p1
export SOLARLAB=$SOLARLAB_ROOT T1=$PWD/runs/t1.json CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$PWD:$SOLARFUSION:$PWD/runs/deps
py=$HOME/solarfusion-mm/.venv/bin/python
mkdir -p runs/vehicles
if [ "$1" = flight ]; then
    "$py" -m comparison.flights >runs/vehicles/flights.log
elif [ "$1" = check ]; then
    "$py" -m pytest -q comparison/test_dispatch.py
    "$py" -m comparison.check_vehicles
elif [ "$1" = years ] || [ "$1" = sensitivity ]; then
    "$py" -m comparison.vehicles "$@"
else
    exit 2
fi
