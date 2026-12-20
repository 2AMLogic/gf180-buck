#!/usr/bin/env python3
"""Fill the 'In flight at the last handoff' section of HANDOFF.md from the shard map.

  python3 finalize-handoff.py "<session id>" "<host>"

Rewrites only the text between the handoff:auto markers; everything else in HANDOFF.md is left alone.
"""
import json
import sys
from datetime import datetime, timedelta, timezone

L = "/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid"
session, host = sys.argv[1], sys.argv[2]
d = json.load(open(L + "/batch-shards.json"))
sh = d["shards"]
col = [s for s in sh if s.get("state") == "collected"]
infl = [s for s in sh if s.get("state") in ("launched", "launching") and s.get("launched_at")]
sub = [s for s in sh if s.get("state") in ("submitted", "launching") and not s.get("launched_at")]
pend = [s for s in sh if s.get("state") == "pending"]
other = [s for s in sh if s not in col and s not in infl and s not in sub and s not in pend]
last = max((datetime.fromisoformat(s["launched_at"]) for s in infl), default=None)
done_by = (last + timedelta(seconds=3300 + 240)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ") if last else "now"
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
out = []
out.append("<!-- handoff:auto-start -->")
out.append("## In flight at the last handoff (%s, %s on `%s`)" % (now, session, host))
out.append("")
out.append("Map state: **%d collected**, **%d running on the fleet**, %d submitted but never "
           "launched, %d never submitted%s." % (
               len(col), len(infl), len(sub), len(pend),
               (", %d in another state (%s)" % (len(other), ", ".join("`%s` %s" % (s["job_id"], s.get("state")) for s in other))) if other else ""))
out.append("")
if infl:
    out.append("The %d running jobs are all terminal by about **%s** (last launch + 3300 s + boot). "
               "Do not `--resume` before then, and read each id until it says `done`:" % (len(infl), done_by))
    out.append("")
    out.append("    " + " ".join(s["job_id"] for s in infl))
    out.append("    klt sim --job-status <job-id> --format json")
    out.append("")
    out.append("| job | unit | launched (UTC) |")
    out.append("|---|---|---|")
    for s in infl:
        out.append("| `%s` | `%s` | %s |" % (s["job_id"], s["units"][0], s["launched_at"][11:19] + "Z"))
    out.append("")
out.append("A shard still `running` at resume time is dispatched again as a new job "
           "(billed twice), which is why the wait matters. The submitted and pending shards "
           "are launched by the next `--resume` under their recorded job ids.")
out.append("<!-- handoff:auto-end -->")
new = "\n".join(out)
p = L + "/HANDOFF.md"
t = open(p).read()
a = t.index("<!-- handoff:auto-start -->")
b = t.index("<!-- handoff:auto-end -->") + len("<!-- handoff:auto-end -->")
open(p, "w").write(t[:a] + new + t[b:])
print(new)
