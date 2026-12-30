#!/usr/bin/env python3
"""Run the open-loop PWM set-margin experiment on the klt batch fleet."""
import argparse
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "lib")]
import genkit
import margin
import rawgrade
import recordkit

RAILS = [2.97, 3.30, 3.63]
CAL_VC = 1.5
STEP_NS, FINE_NS = 0.25, 0.1
# Each retry gets a fresh genkit.CAPACITY_WAIT_S budget, so a saturated fleet drains.
CAPACITY_RETRIES = 6
# One job per request. Matches genkit.BATCH's fleet concurrency.
MAX_IN_FLIGHT = 12
GRID = [(p["name"], v, t) for p, v, t in itertools.product(genkit.PROCESS, RAILS, genkit.TEMP)]
TYPICAL = ("typical", 3.30, 27)
NORMAL = HERE / "bench.spice"


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=1, allow_nan=False) + "\n")


def vc_levels(lo, hi):
    """Include both loaded ramp ends, eight equal intervals and two guard points."""
    if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
        raise ValueError("invalid calibration range")
    levels = [round(lo + i * (hi - lo) / 8, 3) for i in range(-1, 10)]
    if len(set(levels)) != len(levels):
        raise ValueError("VC levels coincide at 1 mV resolution")
    return levels


def corners(levels, point=None):
    if point is None:
        processes, rails, temperatures = genkit.PROCESS, RAILS, genkit.TEMP
    else:
        proc, vdd, temp = point
        processes = [p for p in genkit.PROCESS if p["name"] == proc]
        rails, temperatures = [vdd], [temp]
    return {"process": processes, "supply_v": {"vdd33": rails}, "temperature_c": temperatures,
            "params": {"vcset": levels}}


def request(build, name, matrix, *, deck=NORMAL, step=STEP_NS, wave=True):
    """All dynamically generated inputs live together in this run's scratch directory."""
    first, last = margin.START_US, margin.STOP_US
    measurements = [{"name": key, "unit": "V",
                     "spice": f".meas tran {key} {op} v(ramp) FROM={first}u TO={last}u"}
                    for key, op in (("ramp_min", "MIN"), ("ramp_max", "MAX"))]
    options = {"waveforms": wave, "keep_artifacts": wave, "timeout_s": 180, "threads_per_worker": 1}
    if wave:
        options["save_vectors"] = margin.SIGNALS
    req = genkit.request(matrix, f"{step}n {last}u {first}u {step}n", measurements, options)
    req["netlist"] = os.path.relpath(deck, build)
    # A VC sweep (11 short units) fits in one job. Split the larger calibration request.
    req["batch"] = {**genkit.BATCH_WAIT, "max_units_per_job": 11, "max_concurrent_jobs": 4}
    path = build / f"{name}.request.json"
    save(path, req)
    save(build / f"{name}.matrix.json", genkit.matrix(matrix))
    return path


def shortened_clock(build):
    """Test copy. A matched 2 ns line ends the latch clock as its delayed replica rises."""
    text = NORMAL.read_text()
    osc = "Xosc ibosc 0 0 vdd33 clk ramp vdd33 0 osc_ramp"
    if text.count(osc) != 1:
        raise ValueError("cannot locate oscillator in reference bench")
    text = text.replace(osc, """Xosc ibosc 0 0 vdd33 osc_clk ramp vdd33 0 osc_ramp
Ebuf tx 0 osc_clk 0 1
Tdelay tx 0 rx 0 Z0=50 TD=2n
Rterm rx 0 50
Bshort clk 0 V=max(0,min(v(osc_clk),v(vdd33)-v(rx)))""")
    lines = []
    for line in text.splitlines():
        if line.startswith(".include "):
            line = ".include " + os.path.relpath(HERE / line.split()[1], build)
        lines.append(line)
    dest = build / "shortened.spice"
    dest.write_text("\n".join(lines) + "\n")
    return dest


def simulate(build, paths, local_models, resume=False):
    if local_models is not None:
        for path in paths:
            out = build / "reports" / path.name.removesuffix(".request.json")
            out.mkdir(parents=True)
            args = ["klt", "sim", str(path), "--backend", "local-parallel", "--max-workers", "2",
                    "--pdk-root", local_models, "-o", str(out), "--report-out", str(out / "report.json")]
            with (out / "sim.log").open("w") as log:
                subprocess.run(args, check=True, stdout=log)
        return
    name = paths[0].stem
    if resume:
        # A finished single-job member keeps no checkpoint, so klt would submit it again.
        paths = [p for p in paths if not collected(build, p.name.removesuffix(".request.json"))]
        if not paths:
            return
    # Each batch-set member keeps its own report and waveform directory even if a sibling fails.
    args = ["klt", "sim", "--batch-set", *map(str, paths), "--max-in-flight", str(MAX_IN_FLIGHT),
            "--capacity-retries", str(CAPACITY_RETRIES),
            "-o", str(build / "reports"), "--format", "json", *(["--resume"] if resume else [])]
    with (build / (name + ".batch.json")).open("w") as output:
        result = subprocess.run(args, stdout=output, check=False)
    if result.returncode not in (0, 3):
        raise RuntimeError(f"klt sim exited {result.returncode}. See batch output in {build}")


def verified_report(build, name, provenance, backend):
    path = build / "reports" / name / "report.json"
    report = read(path)
    req = build / f"{name}.request.json"
    coverage = recordkit.corner_matrix_check(str(build / f"{name}.matrix.json"), str(path))
    failures = recordkit.coverage_failures([coverage])
    if failures:
        raise ValueError("; ".join(failures))
    if recordkit.backend_resolved(report) != backend:
        raise ValueError(f"{name}: expected a {backend} report")
    env = report["environment"]
    remote = env.get("remote") or {}
    jobs = remote.get("fleet", [remote] if remote else [])
    models = []
    for job in jobs:
        job = job or {}
        pdk = (job.get("worker_environment") or {}).get("pdk") or {}
        stamp = (pdk.get("stamp_text") or "").split()
        models.append({"revision": (pdk.get("install") or {}).get("version") or (stamp[-1] if stamp else None),
                       "lib_sha256": job.get("runner_models_lib_sha256")})
    provenance[name] = {**recordkit.report_env(report, str(path)), "models": models,
                        "engine_version": env.get("engine_version"), "models_lib_sha256": env.get("models_lib_sha256"),
                        "coverage": coverage, "request_sha256": recordkit.sha256(req)}
    for c in report["corners"]:
        if c["status"] not in recordkit.GRADEABLE_STATUS:
            raise ValueError(f"{name}: {c['corner_id']} has klt status {c['status']}")
    return report["corners"]


def collected(build, name):
    """True when an earlier attempt left a report that already passes verification."""
    try:
        verified_report(build, name, {}, "batch")
    except (OSError, KeyError, ValueError):
        return False
    return True


def identity(c):
    point, params = recordkit.parse_corner(c["corner_id"])
    return (point["process"], point["vin_v"], point["temp_c"]), params["vcset"]


def point_name(point):
    proc, vdd, temp = point
    return f"{proc}_{vdd:.2f}V_{temp:g}C"


def unit(c):
    point, vc = identity(c)
    raw, reason = recordkit.waveform_or_reason(c)
    if reason:
        raise ValueError(f"{c['corner_id']}: {reason}")
    cols = rawgrade.read_ascii_raw(raw, ["time", *margin.SIGNALS])
    return {"id": c["corner_id"], "vc_v": vc, "klt_status": c["status"],
            "klt_diagnostics": [d.get("code") for d in c.get("diagnostics") or []],
            **margin.grade(cols, point[1])}


def summarize(point, calibration, units):
    lo, hi = calibration
    units = sorted(units, key=lambda u: u["vc_v"])
    if [u["vc_v"] for u in units] != vc_levels(lo, hi):
        raise ValueError(f"{point}: incomplete or incorrect VC sweep")
    if not (units[0]["vc_v"] < units[0]["ramp_min_v"] and units[-1]["vc_v"] > units[-1]["ramp_max_v"]):
        raise ValueError(f"{point}: VC guard points do not span the observed ramp")
    lowest = next((u["vc_v"] for u in units if u["all_set"]), None)
    return {"process": point[0], "vdd33_v": point[1], "temperature_c": point[2],
            "cal_ramp_min_v": lo, "cal_ramp_max_v": hi,
            "max_vc_spacing_v": max(b["vc_v"] - a["vc_v"] for a, b in itertools.pairwise(units)),
            "lowest_sampled_vc_all_set_v": lowest, "units": units,
            "n_miss_levels": sum(u["verdict"] == "miss" for u in units),
            "verdict": "miss" if any(u["verdict"] == "miss" for u in units) else "pass"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--typical-smoke", action="store_true",
                        help="run only typical / 3.30 V / 27 C locally on the verified PDK")
    parser.add_argument("--resume", type=Path, metavar="DIR",
                        help="continue an interrupted batch run in its sim/build run directory")
    args = parser.parse_args()
    smoke, resume = args.typical_smoke, args.resume
    if smoke and resume:
        parser.error("--resume applies to the batch run only")
    points = [TYPICAL] if smoke else GRID
    backend = "local-parallel" if smoke else "batch"
    local_models = None
    if smoke:
        local_models = subprocess.check_output(
            ["bash", "-c", 'source "$1" >&2 && dirname "$GF180_VARIANT_DIR"', "pwm-set-margin",
             str(ROOT / "sim/env.sh")], text=True).strip()
    pin = read(ROOT / "manifests/item9-inventory.json")["pins"]["tools"]["klt"]
    ts, sha, env = recordkit.header(HERE)
    if env["klt"] != "klt " + pin:
        raise ValueError(f"use the inventory pin klt {pin} (found {env['klt']})")
    scratch = ROOT / "sim/build/pwm-set-margin"
    scratch.mkdir(parents=True, exist_ok=True)
    if resume and resume.resolve().parent != scratch:
        raise ValueError(f"--resume expects a run directory under {scratch}")
    build = resume.resolve() if resume else Path(tempfile.mkdtemp(dir=scratch, prefix=ts + "-"))
    print(f"PWM set-margin reports: {build}", flush=True)
    reports = {}

    def simulate_requests(*paths):
        simulate(build, paths, local_models, resume is not None)

    def verified(name):
        return verified_report(build, name, reports, backend)

    simulate_requests(request(build, "calibration", corners([CAL_VC], TYPICAL if smoke else None), wave=False))
    calibrated = {}
    for c in verified("calibration"):
        point, _ = identity(c)
        values = {m["name"]: m["value"] for m in c["measurements"]}
        calibrated[point] = values["ramp_min"], values["ramp_max"]
    if set(calibrated) != set(points):
        raise ValueError(f"expected all {len(points)} calibration points")
    simulate_requests(*(request(build, point_name(p), corners(vc_levels(*calibrated[p]), p)) for p in points))
    grid = {}
    for p in points:
        units = [unit(c) for c in verified(point_name(p))]
        grid[p] = summarize(p, calibrated[p], units)

    # Re-run the same VC, rail, temperature and process as the smallest finite margin.
    finite = [(u["min_margin_ns"], p, u["vc_v"]) for p in points for u in grid[p]["units"]
              if u["min_margin_ns"] is not None]
    if not finite:
        raise ValueError("no reset release in any grid unit for the step comparison")
    minimum, worst, worst_vc = min(finite)
    control = next((u for u in grid[TYPICAL]["units"] if u["verdict"] == "pass"), None)
    if control is None:
        raise ValueError("no setting with every latch set at the typical point for the paired control")
    neg = shortened_clock(build)
    simulate_requests(request(build, "fine", corners(vc_levels(*calibrated[worst]), worst), step=FINE_NS),
                      request(build, "short", corners([control["vc_v"]], TYPICAL), deck=neg))
    fine = summarize(worst, calibrated[worst], [unit(c) for c in verified("fine")])
    binding_fine = next(u["min_margin_ns"] for u in fine["units"] if u["vc_v"] == worst_vc)
    fine_min = min((u for u in fine["units"] if u["min_margin_ns"] is not None),
                   key=lambda u: u["min_margin_ns"], default=None)
    short, = [unit(c) for c in verified("short")]
    if (max(e["clk_high_ns"] for e in short["edges"]) >= min(e["clk_high_ns"] for e in control["edges"])
            or all(e["q_set"] for e in short["edges"]) or short["verdict"] != "miss"):
        raise ValueError("shortened clock did not demonstrate a newly skipped latch set")
    root_files = ("design/netlists/osc_ramp.spice", "design/netlists/pwm_comp.spice", "sim/pdk.json")
    files = recordkit.files_sha256(HERE, ("bench.spice", "run.py", "margin.py"), root_files,
                                   ("genkit.py", "rawgrade.py", "buckmeas.py"))
    scope = "typical-smoke" if smoke else "grid"
    rec = {"record": "Simulated pre-layout, open-loop oscillator and PWM comparator",
           "scope": scope, "pvt_points": len(points),
           "environment": {**env, "files_sha256": files, "reports": reports,
                           "pin": read(ROOT / "sim/pdk.json"), "shortened_deck_sha256": recordkit.sha256(neg)},
           "method": {"trim": "100b", "ibias_osc_uA": 12, "ibias_pwm_uA": 10, "ocp_trip_v": 0,
                      "load_fF": 20, "clk_rst_q_pwm_threshold_fraction": 0.5, "cal_vc_v": CAL_VC,
                      "levels": "loaded valley + i * (peak - valley) / 8, i = -1..9, nearest mV",
                      "max_step_ns": STEP_NS, "start_saved_us": margin.START_US, "stop_us": margin.STOP_US,
                      "startup": "discard before 8 us, then require a preceding and following saved CLK rise",
                      "tolerances": {"reltol": 1e-5, "vntol": 1e-8, "abstol": 1e-14, "chgtol": 1e-16}},
           "corners": list(grid.values()),
           "smallest_finite_margin": {"corner": point_name(worst), "vc_v": worst_vc, "margin_ns": minimum},
           "step_check": {"step_ns": FINE_NS, "corner": fine,
                          "at_coarse_binding_vc_ns": binding_fine,
                          "delta_at_coarse_binding_vc_ns": binding_fine - minimum if binding_fine is not None else None,
                          "fine_binding_vc_v": fine_min["vc_v"] if fine_min else None,
                          "delta_corner_min_ns": fine_min["min_margin_ns"] - minimum if fine_min else None},
           "negative_control": {"reference_id": control["id"], "delay_line_ns": 2, "unit": short}}
    return recordkit.write_record(HERE / "records" / f"{ts}-{sha}-{scope}.json", rec)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"PWM set-margin run failed: {error}")
