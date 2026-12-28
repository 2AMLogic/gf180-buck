#!/usr/bin/env python3
"""Generate the standalone oscillator bench inputs.

The calibration sweep crosses all five process bundles with all eight codes at 27 C / 3.30 V.
collect.py uses its settled frequencies to select a code for each process, then calls
write_calibrated_requests() for the 45-unit grid and the two typical-point controls.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import genkit  # noqa: E402
from genkit import PROCESS, TEMP  # noqa: E402

BUILD = os.path.join(HERE, "build")
F_TARGET_HZ = 2.0e6                     # R7 typical
VDD33 = [2.97, 3.30, 3.63]              # V: the control rail - / + 10 % (decision record 0003)
# 130 us holds 130 CLK rises down to 1.0 MHz. The fourth argument bounds the step (spec 0.4: <= T/200).
TSTOP_US, TMAX_NS, TMAX_FINE_NS = 130, 0.25, 0.1
# CLK rise indices: 29 cycles are discarded as startup, then two 50-cycle windows, 100 cycles in all.
N0, N1, N2 = 30, 80, 130
LEVEL_FROM_US = 20
NEG_LINE = "XCR RAMP VSS cap_mim_2f0fF c_width=45u c_length=45u m=1"
NEG_REPL = "XCR RAMP VSS cap_mim_2f0fF c_width=65u c_length=65u m=1"


def _when(name, kind, n):
    return {"name": name, "spice": ".meas tran %s WHEN v(clkn)=0.5 %s=%d" % (name, kind, n), "unit": "s"}


def _level(name, op, node):
    return {"name": name, "spice": ".meas tran %s %s v(%s) FROM=%du TO=%du"
            % (name, op, node, LEVEL_FROM_US, TSTOP_US), "unit": "V"}


# The pulse that rises at N1 ends at the first fall after it. Whether that is FALL=N1 or FALL=N1+1 depends
# on the level CLK starts at, so both are measured and the grader takes the first one after the rise.
MEAS = [_when("t_rise_n0", "RISE", N0), _when("t_rise_n1", "RISE", N1), _when("t_rise_n2", "RISE", N2),
        _when("t_fall_a", "FALL", N1), _when("t_fall_b", "FALL", N1 + 1),
        _level("ramp_hi", "MAX", "ramp"), _level("ramp_lo", "MIN", "ramp"),
        _level("clk_hi", "MAX", "clkn"), _level("clk_lo", "MIN", "clkn")]
# A unit is a ~30-device circuit over ~150 k points. One job holds the whole request; the stated bounds
# keep it under the fleet's 3600 s ceiling, and the poll is bounded with it.
OPTIONS = {"keep_artifacts": False, "waveforms": False, "timeout_s": 900, "threads_per_worker": 1}
BATCH = {"capacity_wait_s": genkit.CAPACITY_WAIT_S, "job_timeout_s": 1800, "poll_timeout_s": 2400}


def tran(tmax_ns):
    return "%gn %du 0 %gn" % (tmax_ns, TSTOP_US, tmax_ns)


def bits(codes):
    return {"b%d" % i: [(c >> i) & 1 for c in codes] for i in range(3)}


def write_request(directory, name, corners, netlist="bench.spice", tmax_ns=TMAX_NS, exclude=None):
    req = genkit.request(corners, tran(tmax_ns), MEAS, OPTIONS, exclude)
    req["netlist"] = os.path.relpath(os.path.join(HERE, netlist), directory)
    req["batch"] = BATCH
    genkit.dump(directory, "request_%s.json" % name, req)
    genkit.dump(directory, "matrix_%s.json" % name, genkit.matrix(corners, exclude))


def choose_code(freq_by_code):
    """The rule: the code whose calibration frequency is closest to 2.0 MHz (lower code on a tie).
    None unless all eight codes carry a frequency."""
    if sorted(freq_by_code) != list(range(8)) or any(f is None for f in freq_by_code.values()):
        return None
    return min(range(8), key=lambda c: (abs(freq_by_code[c] - F_TARGET_HZ), c))


def calibration_point(codes, processes):
    return {"process": processes, "supply_v": {"vdd33": [3.30]}, "temperature_c": [27], "params": bits(codes)}


def write_calibrated_requests(codes, directory=BUILD):
    """Keep only each process's selected bit pattern at every rail and temperature."""
    os.makedirs(directory, exist_ok=True)
    grid = {"process": PROCESS, "supply_v": {"vdd33": VDD33}, "temperature_c": TEMP, "params": bits(range(8))}
    # klt zips the three bit arrays and crosses those codes with the process bundles.
    # Excluding the opposite value of each bit leaves one of the eight codes per process.
    exclude = [{"process": process, "params": {"b%d" % bit: 1 - ((code >> bit) & 1)}}
               for process, code in codes.items() for bit in range(3)]
    write_request(directory, "grid", grid, exclude=exclude)
    typical = calibration_point([codes["typical"]], [PROCESS[0]])
    write_request(directory, "step", typical, tmax_ns=TMAX_FINE_NS)
    write_request(directory, "neg", typical, netlist="bench_neg.spice")


def swap_one(text, old, new):
    if text.count(old) != 1:
        raise SystemExit("gen_requests.py: expected exactly one %r" % old)
    return text.replace(old, new)


def write_text(name, text):
    with open(os.path.join(HERE, name), "w") as fh:
        fh.write(text)


def main():
    with open(os.path.join(ROOT, "design", "netlists", "osc_ramp.spice")) as fh:
        netlist = fh.read()
    with open(os.path.join(HERE, "bench.spice")) as fh:
        bench = fh.read()
    write_text("osc_ramp_neg.spice", "* GENERATED by gen_requests.py: negative-control copy, NOT the design.\n"
               + swap_one(netlist, NEG_LINE, NEG_REPL))
    write_text("bench_neg.spice", "* GENERATED by gen_requests.py: bench.spice on the negative-control netlist.\n"
               + swap_one(bench, ".include ../../design/netlists/osc_ramp.spice", ".include osc_ramp_neg.spice"))
    write_request(HERE, "sweep", calibration_point(range(8), PROCESS))


if __name__ == "__main__":
    main()
