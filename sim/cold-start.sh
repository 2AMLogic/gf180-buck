#!/usr/bin/env bash
# The one cold-start command for T1 item 9: the smoke bench, the ideal-buck
# bench and the sim/lib and design/averaged unit tests, in order.
# Usage: sim/cold-start.sh
# Not every attested bench: the rest are hashed in
# manifests/item9-inventory.json but not run here (see sim/README.md). The
# averaged-model grid is one of them: design/averaged/run.sh stays its one
# command, but it needs klt and the batch fleet (issue #328).
# The smoke bench (issue #180) and the ideal-buck bench (issue #257) append
# a record only when their evidence is new: the same simulator, deck sha256
# and numbers as the newest record means no write, failing open (the smoke
# bench also compares PDK and model file, the ideal-buck bench its params
# sha256, settled flag and stop time); the other benches append a record per
# run. All records are append-only evidence.
# Needs the pinned PDK (sim/pdk.json), ngspice, jq and python3.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

echo "cold-start: smoke bench"
sim/smoke/run.sh
echo "cold-start: ideal-buck bench"
sim/buck-ideal/run.sh
echo "cold-start: unit tests"
python3 -m unittest discover sim/lib
python3 -m unittest discover -s design/averaged -p "test_*.py"
echo "cold-start: OK"
