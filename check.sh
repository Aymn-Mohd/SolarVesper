#!/bin/sh
# The whole test suite, as independent parts side by side.
cd "$(dirname "$0")" || exit 1
export OMP_NUM_THREADS=1
pids=""
python3 -m pytest -q -p no:cacheprovider -k "not brute and not season" & pids="$pids $!"
for s in 9150 9151; do python3 -m pytest -q -p no:cacheprovider "tests/test_vesper.py::test_season_end_to_end[$s]" & pids="$pids $!"; done
for i in 0 1 2 3; do
  python3 -m pytest -q -p no:cacheprovider $(seq "$i" 4 47 | sed 's/.*/tests\/test_vesper.py::test_exact_equals_brute_force[&]/') & pids="$pids $!"
done
bad=0
for p in $pids; do wait "$p" || bad=1; done
[ $bad = 0 ] && echo "all parts passed" || echo "FAILED"
exit $bad
