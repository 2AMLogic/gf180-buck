#!/usr/bin/env bash
# Run the trim sweep first. The step check, negative control and 45-unit grid depend on its result.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
build="$here/build"; rm -rf "$build"; mkdir -p "$build"
command -v klt >/dev/null || { echo "run.sh: MISSING_TOOL: klt not on PATH" >&2; exit 1; }

run_member() {
  local member="$1" request_dir="$2" rc=0
  klt sim "$request_dir/request_$member.json" --backend batch -o "$build/$member" \
    --report-out "$build/$member.json" --format json >"$build/$member.stdout.json" 2>"$build/$member.stderr.log" || rc=$?
  # klt exits 3 for a completed simulation with a failing unit. The collector grades the observations.
  if (( (rc == 0 || rc == 3) )) && [[ -s "$build/$member.json" ]]; then
    return 0
  fi
  echo "run.sh: klt sim failed for $member (exit $rc, batch backend)" >&2
  tail -20 "$build/$member.stderr.log" >&2
  return 1
}

python3 -I "$here/gen_requests.py"
run_member sweep "$here"
python3 -I "$here/collect.py" --sweep "$build/sweep.json" --prepare

members=(step neg grid)
pids=()
args=(--sweep "$build/sweep.json")
for member in "${members[@]}"; do
  run_member "$member" "$build" &
  pids+=("$!")
  args+=("--$member" "$build/$member.json")
done
failed=0
for pid in "${pids[@]}"; do
  wait "$pid" || failed=1
done
(( failed == 0 )) || exit 1
exec python3 -I "$here/collect.py" "${args[@]}"
