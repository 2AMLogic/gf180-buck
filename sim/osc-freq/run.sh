#!/usr/bin/env bash
# The one documented command: regenerate the requests, run the sweep, step check, negative control and
# 45-unit grid through `klt sim` (batch fleet by default), grade the reports, write the record.
# Usage: sim/osc-freq/run.sh
# The grid is never run as a local ngspice loop. Each request's own batch.capacity_wait_s waits up to
# 600 s before a refused batch launch fails; a submit that still fails exits non-zero — report it, do not
# fall back to --backend local.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
build="$here/build"; rm -rf "$build"; mkdir -p "$build"
command -v klt >/dev/null || { echo "run.sh: MISSING_TOOL: klt not on PATH" >&2; exit 1; }

python3 -I "$here/gen_requests.py"
backend="${KLT_SIM_BACKEND:-batch}"
members=(sweep step neg grid)
declare -A pids=()
for member in "${members[@]}"; do
  klt sim "$here/request_$member.json" --backend "$backend" -o "$build/$member" \
    --report-out "$build/$member.json" --format json >"$build/$member.stdout.json" 2>"$build/$member.stderr.log" &
  pids["$member"]=$!
done
failed=0
args=()
for member in "${members[@]}"; do
  rc=0
  wait "${pids[$member]}" || rc=$?
  # klt exits 3 when it ran and a unit's status is fail: the collector decides what that means.
  if (( (rc == 0 || rc == 3) )) && [[ -s "$build/$member.json" ]]; then
    args+=("--$member" "$build/$member.json")
    continue
  fi
  echo "run.sh: klt sim failed for $member (exit $rc, backend $backend)" >&2
  tail -20 "$build/$member.stderr.log" >&2
  failed=1
done
(( failed == 0 )) || exit 1
exec python3 -I "$here/collect.py" "${args[@]}"
