#!/usr/bin/env bash
# The one documented command: regenerate the requests, run the control and the grid through `klt sim`
# (batch fleet by default), grade both reports, write the record.
# Usage: sim/soft-start-follower/run.sh
# The grid is never run as a local ngspice loop. Each request's own batch.capacity_wait_s
# (gen_requests.BATCH) waits up to 600 s with jittered backoff before a refused batch launch fails; a
# submit that still fails exits non-zero — report it, do not fall back to --backend local.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
build="$here/build"; rm -rf "$build"; mkdir -p "$build"
command -v klt >/dev/null || { echo "run.sh: MISSING_TOOL: klt not on PATH" >&2; exit 1; }

python3 -I "$here/gen_requests.py"
backend="${KLT_SIM_BACKEND:-batch}"
# The two requests are independent fleet jobs, so they are submitted together and waited on here.
declare -A pids=()
for member in control grid; do
  klt sim "$here/request_$member.json" --backend "$backend" -o "$build/$member" \
    --report-out "$build/$member.json" --format json >"$build/$member.stdout.json" 2>"$build/$member.stderr.log" &
  pids["$member"]=$!
done
failed=0
for member in control grid; do
  rc=0
  wait "${pids[$member]}" || rc=$?
  if (( rc != 0 )); then
    echo "run.sh: klt sim failed for $member (exit $rc, backend $backend)" >&2
  elif [[ ! -s "$build/$member.json" ]]; then
    echo "run.sh: klt sim produced no $member report (backend $backend)" >&2
  else
    continue
  fi
  tail -20 "$build/$member.stderr.log" >&2
  failed=1
done
(( failed == 0 )) || exit 1
exec python3 -I "$here/collect.py" --control "$build/control.json" --grid "$build/grid.json"
