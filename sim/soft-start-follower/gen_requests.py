#!/usr/bin/env python3
"""Write the klt sim requests and corner matrices of the soft-start follower bench (issue #362).

  request_grid.json     C-full (5 process x 3 T = 15 corner points) x control supply {2.97, 3.30, 3.63 V}
                        x reference {1.47, 1.50, 1.53 V} = 135 units; the follower drives the amplifier
                        input directly (2 pF, no divider)
  request_control.json  typical, 27 C, 3.30 V, reference 1.20 V, each existing smoke load (none; the
                        1 Meg / 1 Meg divider of design/smoke/vref_div.spice) = 2 units
  (corners.params arrays are zipped by index, never crossed: each array is as long as the unit list)
  matrix_grid.json, matrix_control.json   the matrices `klt corner-matrix check` diffs them against

Process bundles as in sim/steady-state/gen_requests.py (spec 0.1).
Run: python3 -I sim/soft-start-follower/gen_requests.py   (deterministic)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import genkit  # noqa: E402
from genkit import PROCESS, TEMP  # noqa: E402

VREF_IN = [1.47, 1.50, 1.53]            # V: the 1.50 V reference - / + 2 % (decision record 0008, section 3)
VDD33 = [2.97, 3.30, 3.63]              # V: the control rail - / + 10 % (decision record 0003)
RDIV_NONE, RDIV_DIVIDER = 1e12, 1e6     # ohm per leg: no divider; RREF1 / RREF2 of buck_top
# The smoke reads its endpoint at 690 us; the run goes to 1 ms, the settled value is read at 990 us and
# the last 100 us is the settling window. 100 ns is the smoke's max step.
TRAN = "100n 1m"
MEAS = [
    {"name": "vss_690", "spice": ".meas tran vss_690 FIND v(vref_ss) AT=690u", "unit": "V"},
    {"name": "vss_990", "spice": ".meas tran vss_990 FIND v(vref_ss) AT=990u", "unit": "V"},
    {"name": "vss_tail_max", "spice": ".meas tran vss_tail_max MAX v(vref_ss) FROM=890u TO=990u", "unit": "V"},
    {"name": "vss_tail_min", "spice": ".meas tran vss_tail_min MIN v(vref_ss) FROM=890u TO=990u", "unit": "V"},
    {"name": "vss_max", "spice": ".meas tran vss_max MAX v(vref_ss)", "unit": "V"},
    {"name": "vref_990", "spice": ".meas tran vref_990 FIND v(vref) AT=990u", "unit": "V"},
    {"name": "vbg_990", "spice": ".meas tran vbg_990 FIND v(vbg) AT=990u", "unit": "V"},
    {"name": "vdd_990", "spice": ".meas tran vdd_990 FIND v(vdd33) AT=990u", "unit": "V"},
]
# A unit is about 10 k points of a 15-device circuit: seconds. One job holds the whole request; the
# stated whole-job bound keeps it under the fleet's 3600 s ceiling, and the poll is bounded with it.
OPTIONS = {"keep_artifacts": False, "waveforms": False, "timeout_s": 120, "threads_per_worker": 1}
BATCH = {"capacity_wait_s": genkit.CAPACITY_WAIT_S, "job_timeout_s": 900, "poll_timeout_s": 1500}


def request(corners):
    req = genkit.request(corners, TRAN, MEAS, OPTIONS)
    req["batch"] = BATCH
    return req


def main():
    # corners.params arrays are zipped by index, not crossed, so every array carries the unit count.
    grid = {"process": PROCESS, "supply_v": {"vdd33": VDD33}, "temperature_c": TEMP,
            "params": {"vref_in": VREF_IN, "rdiv": [RDIV_NONE] * len(VREF_IN)}}
    control = {"process": [PROCESS[0]], "supply_v": {"vdd33": [3.30]}, "temperature_c": [27],
               "params": {"vref_in": [1.20, 1.20], "rdiv": [RDIV_NONE, RDIV_DIVIDER]}}
    genkit.dump(HERE, "request_grid.json", request(grid))
    genkit.dump(HERE, "matrix_grid.json", genkit.matrix(grid))
    genkit.dump(HERE, "request_control.json", request(control))
    genkit.dump(HERE, "matrix_control.json", genkit.matrix(control))


if __name__ == "__main__":
    main()
