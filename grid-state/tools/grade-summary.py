#!/usr/bin/env python3
"""One-line summary of a partial dry-run grade of a device-stress report (writes no record).

  python3 grade-summary.py <report.json>

Uses collect.py's own unit_record / judge so the counts are the collector's, not a second grader.
"""
import json
import os
import sys

WT = "/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69"
sys.path.insert(0, os.path.join(WT, "sim", "device-stress"))
sys.path.insert(0, os.path.join(WT, "sim", "lib"))
import collect  # noqa: E402

rep = json.load(open(sys.argv[1]))
units = [collect.unit_record(c) for c in rep["corners"]]
ran = [u for u in units if u.get("klt_status") in ("pass", "fail") and u.get("peaks")]
no_value = [u for u in units if not u.get("peaks")]
r2 = collect.judge(units, collect.r2_margin, 135, "R2", {})
r14 = collect.judge(units, collect.r14_margin, 135, "R14", {})
settled = [u for u in ran if u.get("settled")]
codes = sorted({c for u in units for c in (u.get("klt_diagnostics") or [])})
sw = [u["peaks"]["sw_min_v"] for u in ran]
tm = [max(u["peaks"]["terminal_max"]["abs_v"], u["peaks"]["sw_max_v"]) for u in ran]
print("%d collected units: R2 fails on %d of %d, R14 fails on %d of %d, %d settled, "
      "SW min %.2f to %.2f V, worst terminal %.2f to %.2f V, %d units with no value "
      "(never ran), klt diagnostic codes %s" % (
          len(ran), r2["n_fail"], r2["n_units"] - len(no_value),
          r14["n_fail"], r14["n_units"] - len(no_value), len(settled),
          min(sw), max(sw), min(tm), max(tm), len(no_value), codes or "none"))
