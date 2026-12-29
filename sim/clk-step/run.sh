#!/usr/bin/env bash
# Regenerate the decks and requests, run every unit on the batch fleet (one job each), then grade them.
# Usage: sim/clk-step/run.sh. A unit that fails or times out is passed to the collector as it is; a
# submit that leaves no report is reported and the collector records that setting as not run.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
build="$here/build"; rm -rf "$build"; mkdir -p "$build"
python3 -I "$here/gen_requests.py" || exit 1
for req in "$here"/request_*.json; do
  m="$(basename "$req" .json)"; m="${m#request_}"
  klt sim "$req" --backend batch -o "$build/$m" --report-out "$build/$m.json" --format json \
    >"$build/$m.stdout.json" 2>"$build/$m.stderr.log" &
done
wait
exec python3 -I "$here/collect.py" --build "$build"
