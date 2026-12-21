#!/usr/bin/env python3
"""Read every launched-but-uncollected shard's remote job state once (read-only; submits nothing).

  python3 poll.py            one table
  python3 poll.py --wait [MAX_S]   re-read every 60 s until every in-flight job is terminal, then exit 0

Exit 0 when nothing is in flight (or all in-flight are terminal), 3 when MAX_S passed first.
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone

WT = "/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69"
L = WT + "/sim/build/issue-69-grid"
TERMINAL = ("done", "failed", "timeout", "cancelled", "canceled", "interrupted")  # interrupted: nothing to wait for; --resume re-dispatches it


def inflight():
    d = json.load(open(L + "/batch-shards.json"))
    return [s for s in d["shards"] if s.get("state") in ("launched", "launching") and s.get("launched_at")]


def read(job):
    p = subprocess.run(["klt", "sim", "--job-status", job, "--format", "json"], cwd=WT,
                       capture_output=True, text=True, timeout=120)
    try:
        return json.loads(p.stdout)
    except Exception:
        return {"state": "unreadable", "raw": (p.stdout + p.stderr)[-200:]}


wait = "--wait" in sys.argv
max_s = 0
if wait and len(sys.argv) > sys.argv.index("--wait") + 1:
    max_s = int(sys.argv[sys.argv.index("--wait") + 1])
t0 = time.time()
while True:
    now = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
    jobs = inflight()
    rows = []
    for s in jobs:
        st = read(s["job_id"])
        inst = st.get("instance") or {}
        rows.append((s["job_id"], s.get("launched_at", "")[11:19], st.get("state"),
                     (inst.get("instance_type") or "") + ((" t=%ss" % st["elapsed_seconds"]) if st.get("elapsed_seconds") else ""),
                     s["units"][0]))
    open_jobs = [r for r in rows if r[2] not in TERMINAL]
    print("%s in-flight=%d open=%d" % (now, len(rows), len(open_jobs)))
    for r in rows:
        print("  %s launched=%sZ state=%s %s %s" % r)
    if rows:
        from collections import Counter
        print("  states: %s" % dict(Counter(r[2] for r in rows)))
    sys.stdout.flush()
    if not wait or not open_jobs:
        sys.exit(0)
    if max_s and time.time() - t0 > max_s:
        print("MAX_S reached with %d still open" % len(open_jobs))
        sys.exit(3)
    time.sleep(60)
