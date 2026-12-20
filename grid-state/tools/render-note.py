#!/usr/bin/env python3
"""Render the builder note for the device-stress grid session from the shard map (read-only)."""
import json
import sys
from datetime import datetime, timedelta, timezone

L = "/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid"
OUT = L + "/note.md"
HOST = "loom-crew-8"
SESSION = sys.argv[1] if len(sys.argv) > 1 else "step-builder-69-1797716411"
GRADE = sys.argv[2] if len(sys.argv) > 2 else ""
d = json.load(open(L + "/batch-shards.json"))
sh = d["shards"]


def ts(s):
    return datetime.fromisoformat(s) if s else None


collected = [s for s in sh if s.get("state") == "collected"]
inflight = [s for s in sh if s.get("state") in ("launched", "launching") and s.get("launched_at")]
submitted = [s for s in sh if s.get("state") in ("submitted", "launching") and not s.get("launched_at")]
pending = [s for s in sh if s.get("state") == "pending"]
other = [s for s in sh if s not in collected and s not in inflight and s not in submitted and s not in pending]
last = max((ts(s["launched_at"]) for s in inflight), default=None)
done_by = (last + timedelta(seconds=3300 + 240)).astimezone(timezone.utc) if last else None
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")

ids = ", ".join("`%s`" % s["job_id"] for s in inflight)
lines = []
lines.append("**Builder note (grid in progress on the fleet, no PR yet)**: the 135-unit grid is running and is "
             "resumable across sessions. This step ended with **%d of 135 units collected**, %d still running on the "
             "fleet and %d never launched. No result is claimed; nothing is graded until one report holds all 135." %
             (len(collected), len(inflight), len(submitted) + len(pending)))
lines.append("")
lines.append("- Launched 2026-12-19T21:47Z (%s, host `%s`) with the authorized command: `klt sim --backend batch "
             "--wait-for-capacity 600 --resume -o <outdir> sim/device-stress/request_grid.json` (135 units, one per "
             "job, `max_concurrent_jobs` 12, `.tran 100p 600u 540u 100p`, `timeout_s` 3300). Cold start: the earlier "
             "partial launches left no map on any host." % (SESSION, HOST))
lines.append("- Measured: one unit is 2000-2190 s on `c7i.4xlarge` and 2800-2950 s on `m6i.4xlarge` (`runtime_s`, "
             "cap 3300), whatever the corner. The grid is roughly 80-110 fleet-hours, 7-11 h at 12 in flight, and "
             "4-12 of the 12 slots sat on `batch_no_capacity` for most of this step (fleet at 288 of 224 vCPU, shared "
             "with other sweeps). A 3-hour step cannot hold it: expect three or four more sessions of this size.")
lines.append("- State at %s: collected %d; in flight %d (%s), all terminal by about **%s**; waiting on capacity or "
             "never launched %d." % (now, len(collected), len(inflight), ids,
                                      done_by.strftime("%Y-%m-%dT%H:%MZ") if done_by else "now",
                                      len(submitted) + len(pending)))
if other:
    lines.append("- Other shard states in the map (%d): %s" % (
        len(other), ", ".join("`%s` %s" % (s["job_id"], s.get("state")) for s in other)))
lines.append("- Durable state: branch `grid-state/issue-69`, path `grid-state/batch-shards.json` (every job id), with "
             "`grid-state/HANDOFF.md` (resume, collect and grade commands, the finish-line PR checklist). The full "
             "outdir with the collected raw files is `%s:%s` (gitignored scratch)." % (HOST, L))
lines.append("- Resume from any host: copy `grid-state/batch-shards.json` into an empty outdir under that exact name "
             "and run the same command with `--resume`. It harvests the finished shards from S3 (never re-billed) and "
             "launches only the unrun ones. A shard whose job is still `running` at resume time is dispatched again "
             "as a new job, so wait for the in-flight ids above to read `done` "
             "(`klt sim --job-status <job-id> --format json`) before resuming.")
lines.append("- Verified on this run, not assumed: a bare copy of the map in an empty directory with `--attach <map> "
             "--collect-partial` harvested 8 finished shards in 35 s; `klt corner-matrix check --report` on the "
             "partial report reads `coverage_complete: true` with the unrun units under `not_simulated`; "
             "`collect.py --set grid --dry` grades about 3.5 s per unit (8-10 min for the grid).")
if GRADE:
    lines.append("- Partial dry-run grade at step end (%s): klt ran every collected unit to a verdict; %s. "
                 "Recorded only as an expectation for the full grid, not as a result." % (now, GRADE))
lines.append("- Nothing ran locally. No batch submit failed with anything other than `batch_no_capacity` back-pressure.")
lines.append("- Parked `transient=capacity:batch`: the cause clears by itself (fleet capacity and fleet-hours).")
lines.append("")
lines.append("<!-- loom:builder-note -->")
open(OUT, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
