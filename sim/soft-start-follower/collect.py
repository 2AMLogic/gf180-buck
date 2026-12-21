#!/usr/bin/env python3
"""Grade the soft-start follower bench (issue #362) into one record.

  python3 -I sim/soft-start-follower/collect.py --control CONTROL.json --grid GRID.json [--dry]

control  klt sim report of request_control.json: the 1.20 V control on each existing smoke load. It
         reproduces the published endpoint when its 690 us value is within CONTROL_TOL_V of the number in
         design/smoke/records; otherwise the record states the difference and the run exits 1.
grid     klt sim report of request_grid.json (135 units): the signed settled error per unit, the lowest
         and highest settled output and their corners, the margin to the 1.20 V amplifier floor, the
         follower's term of R4, every unit that fails to settle and every one that exhausts the 100 mV
         allowance of decision record 0008.

A unit's settled value is v(vref_ss) at 990 us. It counts as settled only when the output is flat --
peak to peak over 890..990 us, and its move from 690 us to 990 us, both within SETTLE_V -- and ended
within half of the reference: an output that never ramped is flat too. An unsettled unit carries no
error and enters no margin. The record also states which models ran (the worker's PDK revision and
model-library sha256) against the pin in sim/pdk.json. Simulated, never measured.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import recordkit  # noqa: E402

MEMBERS = ("control", "grid")
EXPECTED = {"control": 2, "grid": 135}
VREF_IN = (1.47, 1.50, 1.53)       # V: the grid's reference axis
VREF_NOMINAL_V = 1.50
FB_GAIN = 1.2                      # 1 + Rtop/Rbot at the proposed 0.2 ratio (decision record 0008, section 3)
VOUT_V = 1.8                       # V: the output the R4 percentage is taken against
VOUT_MIN_V = 1.728                 # V: R4 minimum
EA_FLOOR_V = 1.20                  # V: the amplifier's input floor
ALLOWANCE_V = 0.10                 # V: the record's allowance for follower offset and drift
REF_TOL = 0.02                     # the reference's - / + 2 %, the ends of the grid's reference axis
SETTLE_V = 1e-3                    # V: flatness of a settled output
CONTROL_TOL_V = 0.5e-3             # V: half of the 1 mV the published endpoints are stated to
PUBLISHED_V = {"none": 1.19804, "divider": 1.18277}   # V at 690 us, design/smoke/records
NOMINAL = ("typical", 3.3, 27)     # process, control supply (V), temperature (C)
MEASURES = ("vss_690", "vss_990", "vss_tail_max", "vss_tail_min", "vss_max", "vref_990", "vbg_990", "vdd_990")
MODEL_LIB = "libs.tech/ngspice/sm141064.ngspice"


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def meas(corner, name):
    for m in corner.get("measurements") or []:
        if m.get("name") == name:
            return m.get("value")
    return None


def unit_record(corner):
    key, params = recordkit.parse_corner(corner["corner_id"])
    vref_in, rdiv = params["vref_in"], params["rdiv"]
    u = {"id": corner["corner_id"], "process": key["process"], "vdd33_v": key["vin_v"], "temp_c": key["temp_c"],
         "vref_in_v": vref_in, "load": "divider" if rdiv < 1e9 else "none",
         "klt_status": corner.get("status"),
         "klt_diagnostics": [d.get("code") for d in corner.get("diagnostics") or []]}
    vals = {n: meas(corner, n) for n in MEASURES}
    u.update({n + "_v": vals[n] for n in MEASURES})
    if not all(number(vals[n]) for n in MEASURES):
        u.update(settled=False, reason="no measurement: klt status %s" % corner.get("status"))
        return u
    tail = vals["vss_tail_max"] - vals["vss_tail_min"]
    drift = abs(vals["vss_990"] - vals["vss_690"])
    u["tail_pp_v"], u["drift_690_990_v"], u["overshoot_v"] = tail, drift, vals["vss_max"] - vals["vss_990"]
    err = vals["vss_990"] - vref_in
    if tail > SETTLE_V or drift > SETTLE_V:
        u.update(settled=False, reason="not flat: %.3g V peak to peak over 890..990 us, %.3g V from 690 to 990 us"
                 % (tail, drift))
    elif abs(err) > vref_in / 2:
        u.update(settled=False, reason="flat, but %.3g V from the reference: the ramp did not complete" % err)
    else:
        u.update(settled=True, error_v=err, vout_error_v=err * FB_GAIN,
                 vout_error_pct=100.0 * err * FB_GAIN / VOUT_V, allowance_exhausted=abs(err) > ALLOWANCE_V)
    return u


def control_row(u):
    """One 1.20 V control unit against the endpoint the smokes published for its load."""
    row = {"id": u["id"], "load": u["load"], "published_v": PUBLISHED_V[u["load"]], "vss_690_v": u["vss_690_v"],
           "vss_990_v": u["vss_990_v"]}
    v = u["vss_690_v"]
    row["difference_v"] = v - row["published_v"] if number(v) else None
    row["reproduced"] = row["difference_v"] is not None and abs(row["difference_v"]) <= CONTROL_TOL_V
    if u["load"] == "divider" and number(u["vref_990_v"]) and number(v):
        row["divider_ratio"] = u["vref_990_v"] / v
    return row


def settled_at(units, vref_in):
    """The settled units at one reference value, by rising error."""
    return sorted((u for u in units if u["settled"] and u["vref_in_v"] == vref_in), key=lambda u: u["error_v"])


def spread(units, vref_in):
    """Error range of the settled units at one reference value: min / nominal-corner / max."""
    s = settled_at(units, vref_in)
    if not s:
        return {"n_settled": 0}
    nom = next((u for u in s if (u["process"], u["vdd33_v"], u["temp_c"]) == NOMINAL), None)
    return {"n_settled": len(s), "most_negative": s[0]["id"], "most_positive": s[-1]["id"],
            "error_v": {"min": s[0]["error_v"], "nominal": None if nom is None else nom["error_v"], "max": s[-1]["error_v"]},
            "vout_error_pct": {"min": s[0]["vout_error_pct"], "nominal": None if nom is None else nom["vout_error_pct"],
                               "max": s[-1]["vout_error_pct"]}}


def characterize(units):
    """The grid: settled error per reference value, the output envelope, the two margins the 1.50 V
    decision assumed (decision record 0008, section 3), and the units that break a rule."""
    s = [u for u in units if u["settled"]]
    lost = [u for u in units if not u["settled"]]
    out = {"n_units": len(units), "n_expected": EXPECTED["grid"], "n_settled": len(s), "n_unsettled": len(lost),
           "unsettled_units": [u["id"] for u in lost], "unsettled_reasons": {u["id"]: u.get("reason") for u in lost}}
    if not s:
        return out
    low = min(s, key=lambda u: u["vss_990_v"])
    high = max(s, key=lambda u: u["vss_990_v"])
    out["lowest_settled"] = {"id": low["id"], "vss_990_v": low["vss_990_v"], "error_v": low["error_v"]}
    out["highest_settled"] = {"id": high["id"], "vss_990_v": high["vss_990_v"], "error_v": high["error_v"]}
    out["allowance_exhausted_units"] = [u["id"] for u in s if u["allowance_exhausted"]]
    out["overshoot_max_v"] = max(u["overshoot_v"] for u in units if number(u.get("overshoot_v")))
    out["by_reference_v"] = {("%g" % v): spread(units, v) for v in VREF_IN}
    # The record's low-corner node is the output at the reference's -2 % end less the allowance; its node-high
    # the output at the +2 % end plus it. Here both are measured, allowance not assumed.
    lo = settled_at(units, VREF_NOMINAL_V * (1 - REF_TOL))
    hi = settled_at(units, VREF_NOMINAL_V * (1 + REF_TOL))
    out["low_corner_node"] = {"assumed_v": VREF_NOMINAL_V * (1 - REF_TOL) - ALLOWANCE_V,
                              "measured_v": None if not lo else lo[0]["vss_990_v"], "id": None if not lo else lo[0]["id"]}
    out["node_high"] = {"assumed_v": VREF_NOMINAL_V * (1 + REF_TOL) + ALLOWANCE_V,
                        "measured_v": None if not hi else hi[-1]["vss_990_v"], "id": None if not hi else hi[-1]["id"]}
    out["floor_margin"] = {"what": "output at the -2 % reference less the 1.20 V amplifier floor",
                           "assumed_v": out["low_corner_node"]["assumed_v"] - EA_FLOOR_V,
                           "measured_v": None if not lo else lo[0]["vss_990_v"] - EA_FLOOR_V}
    out["vout_min_margin"] = {"what": "Vout,min 1.728 V less the output at the +2 % reference",
                              "assumed_v": VOUT_MIN_V - out["node_high"]["assumed_v"],
                              "measured_v": None if not hi else VOUT_MIN_V - hi[-1]["vss_990_v"]}
    return out


def models(report, pin):
    """Which models a report ran on, against the pin: the worker's PDK revision and the model-library
    sha256 on the runner and on the submitting host. None where the report carries no value."""
    env = report.get("environment") or {}
    remote = env.get("remote") or {}
    pdk = (remote.get("worker_environment") or {}).get("pdk") or {}
    sim = (remote.get("worker_environment") or {}).get("simulator") or {}
    stamp = pdk.get("stamp_text") or ""
    revision = (pdk.get("install") or {}).get("version") or (stamp.split()[-1] if stamp else None)
    runner_sha = remote.get("runner_models_lib_sha256")
    pinned_sha = pin["model_files"][MODEL_LIB]
    banner = sim.get("version_banner") or ""
    return {"pinned": {"revision": pin["revision"], "models_lib_sha256": pinned_sha},
            "runner": {"revision": revision, "models_lib_sha256": runner_sha, "variant": pdk.get("variant"),
                       "stamp_scheme": pdk.get("stamp_scheme"), "ngspice_banner": banner.splitlines()[1] if "\n" in banner else (banner or None),
                       "runner_klt_version": remote.get("runner_klt_version"),
                       "runner_compatibility": remote.get("runner_compatibility")},
            "client_models_lib_sha256": env.get("models_lib_sha256"),
            "runner_matches_pin": {"revision": None if revision is None else revision == pin["revision"],
                                   "models_lib": None if runner_sha is None else runner_sha == pinned_sha}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--control", required=True, help="klt sim report of request_control.json")
    ap.add_argument("--grid", required=True, help="klt sim report of request_grid.json")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    paths = {"control": a.control, "grid": a.grid}
    reps = {k: json.load(open(p)) for k, p in paths.items()}
    cm = [recordkit.corner_matrix_check(os.path.join(HERE, "matrix_%s.json" % k), p) for k, p in paths.items()]
    units = {k: [unit_record(c) for c in reps[k]["corners"]] for k in MEMBERS}
    control = [control_row(u) for u in units["control"]]
    grid = characterize(units["grid"])
    ts, sha, env = recordkit.header(HERE)
    with open(os.path.join(ROOT, "sim", "pdk.json")) as fh:
        pin = json.load(fh)
    reproduced = all(r["reproduced"] for r in control) and len(control) == EXPECTED["control"]
    rec = {
        "record": "simulated, not measured; pre-layout; soft_start standalone at the 1.50 V reference (decision record 0008, section 7.2): "
                  "control %d units, grid %d of %d units" % (len(control), grid["n_units"], EXPECTED["grid"]),
        "environment": {**env, "local_grader_python": sys.version.split()[0], "local_ngspice_banner": recordkit.ngspice_banner(),
                        "reports": {k: recordkit.report_env(reps[k], paths[k], path_key="file") for k in MEMBERS},
                        "models": {k: models(reps[k], pin) for k in MEMBERS},
                        "corner_matrix": cm,
                        "files_sha256": recordkit.files_sha256(
                            HERE, ("bench.spice", "gen_requests.py", "request_control.json", "request_grid.json"),
                            ("design/netlists/soft_start.spice", "sim/pdk.json"))},
        "method": {
            "analysis": ".tran 100n 1m (max step 100 ns, the smoke's step), default ngspice tolerances; no waveform is saved, every number is a .meas",
            "stimulus": "control supply = the corner's source (2.97 / 3.30 / 3.63 V); IBIAS 10 uA; reference = ideal step at t = 0 to vref_in; "
                        "EN 0 -> the control rail at 1 us, 10 ns edges (design/smoke/soft_start.spice, whose 3.3 V high is the rail at 3.30 V)",
            "load": "2 pF at VREF_SS and no DC current: the error-amplifier input the follower drives directly once RREF1 / RREF2 are removed "
                    "(decision record 0008, section 1; design/smoke/vref_div.spice). The control's divider unit adds RREF1 / RREF2, 1 Meg per leg",
            "settled": "v(vref_ss) at 990 us, counted only when the peak-to-peak over 890..990 us and the move from 690 us to 990 us are both "
                       "<= %g V and the output ended within half of the reference; an unsettled unit carries no error" % SETTLE_V,
            "error": "signed: settled output less vref_in. At Vout it is x %g (1 + Rtop/Rbot of the proposed 0.2 ratio) and is stated as %% of %g V"
                     % (FB_GAIN, VOUT_V),
            "control": "v(vref_ss) at 690 us, the smokes' read point, against %s V (design/smoke/records) within %g V"
                       % (", ".join("%s for the %s load" % (PUBLISHED_V[k], k) for k in ("none", "divider")), CONTROL_TOL_V),
            "corners": "control: typical, 3.30 V, 27 C, 1.20 V, each load. grid: 5 process x 3 control supplies x 3 temperatures x "
                       "reference {1.47, 1.50, 1.53 V}, direct drive"},
        "control": control, "control_reproduced": reproduced, "grid": grid,
        "units": {k: units[k] for k in MEMBERS}}
    rc = recordkit.write_record(os.path.join(HERE, "records", "%s-%s.json" % (ts, sha)), rec, a.dry)
    if not reproduced:
        print("collect.py: the 1.20 V control does not reproduce the published endpoints", file=sys.stderr)
        rc |= 1
    rc |= recordkit.coverage_exit(cm)
    if a.dry:
        print(json.dumps({"control": control, "control_reproduced": reproduced,
                          "grid": {k: v for k, v in grid.items() if not k.startswith("unsettled_reasons")},
                          "models": rec["environment"]["models"], "corner_matrix": cm}, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
