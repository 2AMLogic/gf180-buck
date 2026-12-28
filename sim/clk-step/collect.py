#!/usr/bin/env python3
"""Grade the closed-loop clock step / tolerance check (issue #410) into one append-only record.

  python3 -I sim/clk-step/collect.py --build sim/clk-step/build [--dry]

`--build` holds `<setting>_<length>.json` klt sim reports (request_<setting>_<length>.json). The clock is
read two ways from each unit's saved window: rising crossings of Vin/2 on V(sw) (the benches' R7 reading,
rawgrade) and rising crossings of 1.65 V on the oscillator's CLK net (xtop.clk). The frequency error of the
bench settings is bench / ref - 1. The reference counts as converged for a run length only if BOTH
refinements present for it (`step`: finer max step, `tol`: tighter tolerances) move f by no more than
CONVERGED_REL; a length with a missing bench, ref or refinement value is stated as such. Diagnostic clock
`bench_rel_to_mid` compares
with reltol=1e-4, which finishes at full length but is not the reference. Diagnostic clock
observations (the loop does not regulate, #82): no R7 grade, simulated, never measured.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sys.path.insert(0, HERE)
import buckmeas  # noqa: E402
import gen_requests as gen  # noqa: E402
import rawgrade  # noqa: E402
import recordkit  # noqa: E402

VIN = 5.0
CLK_LEVEL = 1.65                # V, VDD33 / 2
CONVERGED_REL = 2e-3            # a refinement moves f by no more than 0.2 %
MIN_CYCLES = 20                 # whole cycles needed for a value (the 20 us window holds about 36)
REFINEMENTS = ("step", "tol")


def mean_f(xs):
    """Mean rate over rising crossings, or None below MIN_CYCLES whole cycles."""
    return None if len(xs) - 1 < MIN_CYCLES else (len(xs) - 1) / (xs[-1] - xs[0])


def read_clock(cols):
    t = cols["time"]
    out = {"saved_window_s": [t[0], t[-1]], "points": len(t),
           "step_max_observed_s": max(b - a for a, b in zip(t, t[1:]))}
    for key, xs in (("sw", rawgrade.sw_rising_crossings(t, cols["v(sw_d)"], VIN)),
                    ("clk", buckmeas.crossings(t, cols["v(xtop.clk)"], CLK_LEVEL))):
        gaps = [b - a for a, b in zip(xs, xs[1:])]
        out[key] = {"cycles": len(gaps), "f_hz": mean_f(xs),
                    "period_min_s": min(gaps) if gaps else None, "period_max_s": max(gaps) if gaps else None}
    out["vout_range_v"] = [min(cols["v(out)"]), max(cols["v(out)"])]
    out["il_range_a"] = [min(cols["i(lind)"]), max(cols["i(lind)"])]
    return out


def unit_record(path):
    if not os.path.exists(path):
        return {"reason": "no klt sim report"}, None
    with open(path) as fh:
        rep = json.load(fh)
    if "corners" not in rep:   # klt's error envelope: the unit never ran
        return {"reason": "klt sim failed: %s" % (rep.get("error") or {}).get("code")}, None
    corner = rep["corners"][0]
    u = {"id": corner["corner_id"], "klt_status": corner.get("status"),
         "klt_diagnostics": [d.get("code") for d in corner.get("diagnostics") or []]}
    raw, reason = recordkit.waveform_or_reason(corner)
    if reason:
        u["reason"] = reason
    else:
        needed = ("time",) + tuple(gen.SAVE)
        u.update(read_clock(rawgrade.read_ascii_raw(raw, needed)))
    return u, rep


def rel(a, b):
    return None if a is None or b is None else a / b - 1.0


def compare(units, length):
    """Bench error against the reference for one run length, and the reference's convergence, per clock reading."""
    out = {}
    for key in ("sw", "clk"):
        f = {s: units.get("%s_%s" % (s, length), {}).get(key, {}).get("f_hz") for s in gen.SETTINGS}
        moves = {s: rel(f[s], f["ref"]) for s in REFINEMENTS if (s, length) in gen.RUNS}
        converged = bool(moves) and all(v is not None and abs(v) <= CONVERGED_REL for v in moves.values())
        out[key] = {"f_hz": {s: v for s, v in f.items() if (s, length) in gen.RUNS},
                    "refinement_rel_to_ref": moves, "reference_converged": converged,
                    "bench_error_rel": rel(f["bench"], f["ref"]),
                    "bench_rel_to_mid": rel(f["bench"], f["mid"])}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    units, reports = {}, {}
    for setting, length in gen.RUNS:
        name = "%s_%s" % (setting, length)
        path = os.path.join(a.build, name + ".json")
        units[name], rep = unit_record(path)
        if rep:
            reports[name] = recordkit.report_env(rep, path, path_key="file")
            reports[name]["models"] = (rep.get("environment") or {}).get("models")
    ts, sha, env = recordkit.header(HERE)
    decks = tuple("deck_%s.spice" % n for n in gen.OPTIONS)
    reqs = tuple("request_%s_%s.json" % r for r in gen.RUNS)
    rec = {
        "record": "simulated, not measured; pre-layout; closed-loop clock observation for the step / tolerance "
                  "bias (issue #410); not an R7 grade (the loop does not regulate, #82)",
        "environment": {**env, "local_grader_python": sys.version.split()[0], "reports": reports,
                        "files_sha256": recordkit.files_sha256(
                            HERE, decks + reqs + ("gen_requests.py", "collect.py"),
                            ("design/netlists/buck_top.spice", "sim/steady-state/bench.spice",
                             "sim/steady-state/opamp_two_stage.spice", "sim/pdk.json"),
                            ("bench_harness.spice", "buckmeas.py", "rawgrade.py"))},
        "method": {
            "unit": "buck_top closed loop, typical, 27 C, Vin 5.0 V, 250 mA load from 260 us (short runs end before it: no load)",
            "settings": {s: {"options": gen.OPTIONS[o], "max_step": step} for s, (o, step) in gen.SETTINGS.items()},
            "run_length": {k: {"stop": v[0], "saved_from": v[1]} for k, v in gen.LENGTHS.items()},
            "frequency": "mean rate over all rising crossings in the saved window: V(sw) at Vin/2 and xtop.clk at %g V" % CLK_LEVEL,
            "steady_state": "none claimed: the free-running oscillator is read, not a regulated output",
            "converged_rel": CONVERGED_REL},
        "comparison": {length: compare(units, length) for length in gen.LENGTHS},
        "units": units}
    rc = recordkit.write_record(os.path.join(HERE, "records", "%s-%s.json" % (ts, sha)), rec, a.dry)
    if a.dry:
        print(json.dumps({"comparison": rec["comparison"], "units": units}, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
