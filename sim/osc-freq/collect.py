#!/usr/bin/env python3
"""Grade the standalone oscillator bench (issue #405) into one record.

  python3 -I sim/osc-freq/collect.py --sweep S.json --step T.json --neg N.json --grid G.json [--dry]

sweep  klt sim report of request_sweep.json: the eight trim codes at the typical point (range and step).
step   klt sim report of request_step.json: the chosen code at the typical point with a finer max step.
neg    klt sim report of request_neg.json: the negative control (enlarged ramp capacitor). The R7 check
       must report a miss on it.
grid   klt sim report of request_grid.json (45 units): each frequency against R7's 1.7 to 2.3 MHz.

A unit carries a frequency only when all its CLK edges were found, the two consecutive 50-cycle windows
agree within SETTLE_REL, CLK swung past the threshold both ways and its pulse width was found. A unit
without one is "ungraded", never a pass. A miss is a result and does not fail the run; the run exits 1
when the evidence itself is bad: incomplete coverage, a negative control that does not miss, a step
check that disagrees, or a grid at another code than the sweep selects. Simulated, never measured.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import gen_requests as gen  # noqa: E402
import recordkit  # noqa: E402

MEMBERS = ("sweep", "step", "neg", "grid")
EXPECTED = {"sweep": 8, "step": 1, "neg": 1, "grid": 45}
F_MIN_HZ, F_MAX_HZ = 1.7e6, 2.3e6      # spec/target-spec.md R7
SETTLE_REL = 1e-3                      # the two 50-cycle windows
STEP_REL = 1e-3                        # max step 0.25 ns against 0.1 ns
MODEL_LIB = "libs.tech/ngspice/sm141064.ngspice"


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def unit_record(corner):
    key, params = recordkit.parse_corner(corner["corner_id"])
    m = {x.get("name"): x.get("value") for x in corner.get("measurements") or []}
    u = {"id": corner["corner_id"], "process": key["process"], "vdd33_v": key["vin_v"], "temp_c": key["temp_c"],
         "code": sum(int(params["b%d" % i]) << i for i in range(3)), "klt_status": corner.get("status"),
         "klt_diagnostics": [d.get("code") for d in corner.get("diagnostics") or []],
         "f_hz": None, "verdict": "ungraded"}
    need = ("t_rise_n0", "t_rise_n1", "t_rise_n2", "ramp_hi", "ramp_lo", "clk_hi", "clk_lo")
    if not all(number(m.get(n)) for n in need):
        u["reason"] = "missing measurement: %s" % ", ".join(n for n in need if not number(m.get(n)))
        return u
    t0, t1, t2 = m["t_rise_n0"], m["t_rise_n1"], m["t_rise_n2"]
    u.update(ramp_hi_v=m["ramp_hi"], ramp_lo_v=m["ramp_lo"], clk_hi_rail=m["clk_hi"], clk_lo_rail=m["clk_lo"])
    if not t0 < t1 < t2:
        u["reason"] = "CLK edge times out of order"
        return u
    fa, fb = (gen.N1 - gen.N0) / (t1 - t0), (gen.N2 - gen.N1) / (t2 - t1)
    f = (gen.N2 - gen.N0) / (t2 - t0)
    u.update(f_window_a_hz=fa, f_window_b_hz=fb, run_cycles=gen.N2 - gen.N0)
    falls = [m[n] - t1 for n in ("t_fall_a", "t_fall_b") if number(m.get(n)) and m[n] > t1]
    if abs(fa - fb) > SETTLE_REL * f:
        u["reason"] = "not steady: the two 50-cycle windows differ by %.3g %%" % (100 * abs(fa - fb) / f)
    elif not (m["clk_hi"] > 0.9 and m["clk_lo"] < 0.1):
        u["reason"] = "CLK does not swing the rail"
    elif not falls or min(falls) >= 1 / f:
        u["reason"] = "no CLK pulse width"
    else:
        u.update(f_hz=f, clk_width_s=min(falls), verdict="pass" if F_MIN_HZ <= f <= F_MAX_HZ else "miss",
                 margin_pct=100 * min(f - F_MIN_HZ, F_MAX_HZ - f) / gen.F_TARGET_HZ)
    return u


def grade_grid(units, covered):
    """R7 over the grid. "pass" needs every one of the 45 units graded and in band on an exactly covered
    matrix; any miss is a "miss"; otherwise "not_demonstrated"."""
    graded = sorted((u for u in units if u["f_hz"] is not None), key=lambda u: u["f_hz"])
    miss = [u["id"] for u in units if u["verdict"] == "miss"]
    out = {"band_hz": [F_MIN_HZ, F_MAX_HZ], "n_units": len(units), "n_expected": EXPECTED["grid"],
           "n_pass": sum(u["verdict"] == "pass" for u in units), "n_miss": len(miss),
           "n_ungraded": sum(u["verdict"] == "ungraded" for u in units), "miss_units": miss,
           "ungraded_units": {u["id"]: u.get("reason") for u in units if u["verdict"] == "ungraded"}}
    if miss:
        out["r7_standalone"] = "miss"
    elif covered and out["n_pass"] == EXPECTED["grid"] == len(units):
        out["r7_standalone"] = "pass"
    else:
        out["r7_standalone"] = "not_demonstrated"
    for name, key in (("f_hz", "f_hz"), ("ramp_hi_v", "ramp_hi_v"), ("ramp_lo_v", "ramp_lo_v"),
                      ("clk_width_s", "clk_width_s")):
        if graded:
            lo, hi = min(graded, key=lambda u: u[key]), max(graded, key=lambda u: u[key])
            out[name] = {"min": lo[key], "min_id": lo["id"], "max": hi[key], "max_id": hi["id"]}
    return out


def trim_table(units):
    """The sweep: frequency per code, the range, and the step from each code to the next."""
    f = {u["code"]: u["f_hz"] for u in units}
    out = {"f_hz_by_code": {format(c, "03b"): f[c] for c in sorted(f)}, "chosen_code": gen.choose_code(f),
           "rule": "the code whose typical-point (27 C, 3.30 V) frequency is closest to 2.0 MHz, lower code on a tie"}
    if out["chosen_code"] is not None:
        out["range_hz"] = [min(f.values()), max(f.values())]
        out["step_pct_of_2mhz"] = {"%s->%s" % (format(c, "03b"), format(c + 1, "03b")):
                                   100 * (f[c + 1] - f[c]) / gen.F_TARGET_HZ for c in range(7)}
        out["monotonic_decreasing"] = all(f[c + 1] < f[c] for c in range(7))
    return out


def evidence_failures(trim, grid_units, step, neg):
    """Why the run itself cannot be trusted (not why a row misses)."""
    out = []
    if trim["chosen_code"] is None:
        out.append("the sweep does not carry all eight codes")
    elif {u["code"] for u in grid_units} != {trim["chosen_code"]}:
        out.append("the grid did not run the code the sweep selects (%d)" % trim["chosen_code"])
    if not step["agrees"]:
        out.append("the max-step check does not agree within %g" % STEP_REL)
    if not neg["check_fails"]:
        out.append("the negative control did not make the R7 check report a miss")
    return out


def step_check(sweep_units, step_units, code):
    a = next((u["f_hz"] for u in sweep_units if u["code"] == code), None)
    b = next((u["f_hz"] for u in step_units if u["code"] == code), None)
    rel = None if a is None or b is None else (a - b) / b
    return {"code": code, "f_hz_0p25ns": a, "f_hz_0p1ns": b, "relative_difference": rel,
            "agrees": rel is not None and abs(rel) <= STEP_REL}


def models(report, pin):
    """Which models the runner used, against the pin in sim/pdk.json."""
    env = report.get("environment") or {}
    remote = env.get("remote") or {}
    pdk = (remote.get("worker_environment") or {}).get("pdk") or {}
    stamp = pdk.get("stamp_text") or ""
    revision = (pdk.get("install") or {}).get("version") or (stamp.split()[-1] if stamp else None)
    sha = remote.get("runner_models_lib_sha256")
    return {"pinned_revision": pin["revision"], "pinned_models_lib_sha256": pin["model_files"][MODEL_LIB],
            "runner_revision": revision, "runner_models_lib_sha256": sha,
            "runner_matches_pin": None if sha is None else sha == pin["model_files"][MODEL_LIB]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for k in MEMBERS:
        ap.add_argument("--" + k, required=True, help="klt sim report of request_%s.json" % k)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    paths = {k: getattr(a, k) for k in MEMBERS}
    reps = {k: json.load(open(p)) for k, p in paths.items()}
    cm = [recordkit.corner_matrix_check(os.path.join(HERE, "matrix_%s.json" % k), p) for k, p in paths.items()]
    units = {k: [unit_record(c) for c in reps[k]["corners"]] for k in MEMBERS}
    trim = trim_table(units["sweep"])
    grid = grade_grid(units["grid"], not recordkit.coverage_failures(cm))
    step = step_check(units["sweep"], units["step"], gen.TRIM_CODE)
    neg = {"change": "XCR ramp capacitor 45 x 45 um -> 65 x 65 um in a test copy of the netlist",
           "f_hz": units["neg"][0]["f_hz"] if units["neg"] else None,
           "check_fails": [u["verdict"] for u in units["neg"]] == ["miss"]}
    failures = evidence_failures(trim, units["grid"], step, neg)
    ts, sha, env = recordkit.header(HERE)
    with open(os.path.join(ROOT, "sim", "pdk.json")) as fh:
        pin = json.load(fh)
    rec = {
        "record": "simulated, not measured; pre-layout; osc_ramp standalone (row R7, not the closed-loop grade on V(sw)): "
                  "%s, %d pass / %d miss / %d ungraded of %d" % (grid["r7_standalone"], grid["n_pass"], grid["n_miss"],
                                                                 grid["n_ungraded"], EXPECTED["grid"]),
        "environment": {**env, "local_grader_python": sys.version.split()[0],
                        "reports": {k: recordkit.report_env(reps[k], paths[k], path_key="file") for k in MEMBERS},
                        "models": {k: models(reps[k], pin) for k in MEMBERS},
                        "corner_matrix": cm,
                        "files_sha256": recordkit.files_sha256(
                            HERE, ("bench.spice", "bench_neg.spice", "osc_ramp_neg.spice", "gen_requests.py", "collect.py")
                            + tuple("request_%s.json" % k for k in MEMBERS),
                            ("design/netlists/osc_ramp.spice", "sim/pdk.json"))},
        "method": {
            "analysis": ".tran, %g ns max step, %d us run (step check: %g ns); .options reltol=1e-5 vntol=1e-8 abstol=1e-14 "
                        "chgtol=1e-16; no waveform saved, every number is a .meas" % (gen.TMAX_NS, gen.TSTOP_US, gen.TMAX_FINE_NS),
            "frequency": "100 cycles, CLK rise %d to rise %d; the first %d rises are startup" % (gen.N0, gen.N2, gen.N0 - 1),
            "steady_state": "rises %d-%d and %d-%d, two consecutive 50-cycle windows, agree within %g"
                            % (gen.N0, gen.N1, gen.N1, gen.N2, SETTLE_REL),
            "clk": "threshold 0.5 x VDD33, rising and falling; width of the pulse at rise %d" % gen.N1,
            "ramp": "max and min of v(ramp) over %d..%d us" % (gen.LEVEL_FROM_US, gen.TSTOP_US),
            "bias": "IBIAS is an ideal 12 uA source; no bias generator is designed, so its spread is NOT included",
            "supply": "VDD33 2.97 / 3.30 / 3.63 V (decision record 0003); osc_ramp has no VIN port",
            "corners": "typical, ff, ss, fs, sf x -40, 27, 125 C x VDD33; MIM and resistor sections per spec 0.1"},
        "trim_sweep": trim, "step_check": step, "negative_control": neg, "grid": grid,
        "evidence_failures": failures, "units": units}
    rc = recordkit.write_record(os.path.join(HERE, "records", "%s-%s.json" % (ts, sha)), rec, a.dry)
    for f in failures:
        print("collect.py: %s" % f, file=sys.stderr)
        rc |= 1
    rc |= recordkit.coverage_exit(cm)
    if a.dry:
        print(json.dumps({k: rec[k] for k in ("record", "trim_sweep", "step_check", "negative_control", "grid")}, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
