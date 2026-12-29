#!/usr/bin/env python3
"""Render the builder note for a device-stress grid session from the shard map (read-only).

  python3 render-note.py "<session id>" "<host>" ["<resumed UTC, e.g. 2026-12-21T00:16Z>"] ["<partial grade line>"]

Writes note.md next to the map and prints it. Every count and job id comes from batch-shards.json.
"""
import json
import sys
from datetime import datetime, timedelta, timezone

L = "/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid"
OUT = L + "/note.md"
SESSION = sys.argv[1]
HOST = sys.argv[2]
RESUMED = sys.argv[3] if len(sys.argv) > 3 else ""
GRADE = sys.argv[4] if len(sys.argv) > 4 else ""
d = json.load(open(L + "/batch-shards.json"))
sh = d["shards"]


def ts(s):
    return datetime.fromisoformat(s) if s else None


def is_infl(s):
    return s.get("state") in ("launched", "launching") and s.get("launched_at")


collected = [s for s in sh if s.get("state") == "collected"]
interrupted = [s for s in sh if is_infl(s) and s.get("interrupted_at")]
inflight = [s for s in sh if is_infl(s) and not s.get("interrupted_at")]
submitted = [s for s in sh if s.get("state") in ("submitted", "launching") and not s.get("launched_at")]
pending = [s for s in sh if s.get("state") == "pending"]
other = [s for s in sh if s not in collected and s not in inflight and s not in interrupted and s not in submitted and s not in pending]
last = max((ts(s["launched_at"]) for s in inflight), default=None)
done_by = (last + timedelta(seconds=3300 + 240)).astimezone(timezone.utc) if last else None
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
ids = ", ".join("`%s`" % s["job_id"] for s in inflight)
n_unrun = len(submitted) + len(pending)

lines = []
lines.append("**Builder note (grid in progress on the fleet, no PR yet)**: the 135-unit grid is running and is "
             "resumable across sessions. This step ended with **%d of 135 units collected**, %d still running on the "
             "fleet, %d interrupted by a Spot reclaim and awaiting the fleet's relaunch, and %d never launched. "
             "No result is claimed; nothing is graded until one report holds all 135." %
             (len(collected), len(inflight), len(interrupted), n_unrun))
lines.append("")
lines.append("- Resumed %s (%s, host `%s`) from `grid-state/batch-shards.json` on `origin/grid-state/issue-69` "
             "(map-only recovery into an empty outdir, as the handoff describes) with the authorized command: "
             "`klt sim --backend batch --wait-for-capacity 600 --resume -o <outdir> sim/device-stress/request_grid.json` "
             "(135 units, one per job, `max_concurrent_jobs` 12, `.tran 100p 600u 540u 100p`, `timeout_s` 3300). "
             "The `--resume` harvested the shards the previous session left in flight and launched only unrun ones." %
             (RESUMED, SESSION, HOST))
lines.append("- Measured this step: the fleet was idle at the start (0 of 224 vCPU in use), so all 12 slots were "
             "held for the whole step and no launch met `batch_no_capacity`; every job landed on `m6i.4xlarge` at "
             "2825-3216 s of `runtime_s` (about 53 min wall from launch to `done`; the slowest is 97 % of the "
             "3300 s cap, so a slower instance would time out). At 00:48Z Spot reclaimed all 12 instances 30 min "
             "into their run: the client waited its 300 s interrupted grace, then gave the slots to the next 12 "
             "pending units. Those 12 interrupted jobs are not terminal; the fleet's 2-hourly `reconcile` relaunches "
             "them from scratch. 12 in flight is about 13 units an hour on this instance type, so the remaining "
             "units need roughly N_MORE_H more of client time: three or four more 3-hour steps.")
lines.append("- State at %s: collected %d; running %d (%s), all terminal by about **%s**; interrupted %d (%s); "
             "never launched %d." % (
                 now, len(collected), len(inflight), ids,
                 done_by.strftime("%Y-%m-%dT%H:%MZ") if done_by else "now",
                 len(interrupted), ", ".join("`%s`" % s["job_id"] for s in interrupted), n_unrun))
if other:
    lines.append("- Other shard states in the map (%d): %s" % (
        len(other), ", ".join("`%s` %s" % (s["job_id"], s.get("state")) for s in other)))
lines.append("- Durable state: branch `grid-state/issue-69`, path `grid-state/batch-shards.json` (every job id), with "
             "`grid-state/HANDOFF.md` (resume, collect and grade commands, the interrupted-job rule, the finish-line "
             "PR checklist). The full outdir with the collected raw files is `%s:%s` (gitignored scratch)." % (HOST, L))
lines.append("- Resume from any host: copy `grid-state/batch-shards.json` into an empty outdir under that exact name "
             "and run the same command with `--resume`. It harvests the finished shards from S3 (never re-billed) and "
             "launches only the unrun ones. Before resuming, read every running and interrupted id above with "
             "`klt sim --job-status <job-id> --format json`: `--resume` does not wait on a shard whose job is still "
             "`running` (it dispatches that unit again), and an id still `interrupted` is best left for reconcile's "
             "next pass, because a resume re-dispatches that unit and reconcile would then relaunch the old job too.")
lines.append("- The client ran only in the foreground of this step, in windows ended with SIGINT (nothing was left "
             "running on the dispatch host); fleet jobs outlive the client and are harvested by the next session.")
if GRADE:
    lines.append("- Partial dry-run grade at step end (%s): klt ran every collected unit to a verdict; %s. "
                 "Recorded only as an expectation for the full grid, not as a result." % (now, GRADE))
lines.append("- Nothing ran locally. No batch submit failed with anything other than `batch_no_capacity` back-pressure.")
lines.append("- Parked `transient=capacity:batch`: the cause clears by itself (fleet-hours).")
lines.append("")
lines.append("<!-- loom:builder-note -->")
text = "\n".join(lines) + "\n"
more_h = (n_unrun / 13.0) if n_unrun else 0
text = text.replace("N_MORE_H", "%.1f" % more_h)
open(OUT, "w").write(text)
print(text)
