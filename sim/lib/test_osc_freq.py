"""Tests for sim/osc-freq (issues #405, #409): the unit verdict, the R7 grid verdict, the trim-code rule, the
evidence checks and request / negative-control drift guards of collect.py and gen_requests.py.

Run: python3 -m unittest discover sim/lib
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OSC = os.path.join(ROOT, "sim", "osc-freq")
sys.path.insert(0, HERE)
from test_recordkit import load_collector, run_collector  # noqa: E402

collect = load_collector("osc-freq")
gen = collect.gen


def corner(f=2.0e6, f_b=None, code=4, drop=None, clk_hi=1.0, process="typical", rail=3.3, temp=27, status="pass"):
    """A klt corner whose two 50-cycle windows run at `f` and `f_b` (Hz), with an 8 ns CLK pulse."""
    t0 = 15e-6
    t1 = t0 + 50 / f
    t2 = t1 + 50 / (f if f_b is None else f_b)
    vals = {"t_rise_n0": t0, "t_rise_n1": t1, "t_rise_n2": t2, "t_fall_a": t1 - 1 / f, "t_fall_b": t1 + 8e-9,
            "ramp_hi": 1.8, "ramp_lo": 1.17, "clk_hi": clk_hi, "clk_lo": 0.0}
    if drop:
        vals[drop] = None
    cid = "%s/%.3fV/%dC/params:b0=%d,b1=%d,b2=%d" % (process, rail, temp, code & 1, code >> 1 & 1, code >> 2 & 1)
    return {"corner_id": cid, "status": status, "diagnostics": [],
            "measurements": [{"name": k, "value": v} for k, v in vals.items()]}


def unit(**kwargs):
    return collect.unit_record(corner(**kwargs))


class UnitVerdict(unittest.TestCase):
    def test_in_band_passes_with_frequency_width_and_code(self):
        u = unit(f=2.0e6, code=4)
        self.assertEqual((u["verdict"], u["code"], u["run_cycles"]), ("pass", 4, 100))
        self.assertAlmostEqual(u["f_hz"], 2.0e6, delta=1)
        self.assertAlmostEqual(u["clk_width_s"], 8e-9)

    def test_band_edges(self):
        for f, want in ((1.69e6, "miss"), (1.71e6, "pass"), (2.29e6, "pass"), (2.31e6, "miss")):
            self.assertEqual(unit(f=f)["verdict"], want, f)

    def test_a_unit_without_a_trustworthy_frequency_is_ungraded(self):
        for kwargs in ({"drop": "t_rise_n2"}, {"f_b": 2.01e6}, {"clk_hi": 0.3}, {"drop": "t_fall_b"},
                       {"status": "error"}):
            u = unit(**kwargs)
            self.assertEqual((u["verdict"], u["f_hz"]), ("ungraded", None), kwargs)
            self.assertTrue(u["reason"])


class GridVerdict(unittest.TestCase):
    def test_pass_needs_all_45_units_and_coverage(self):
        units = [unit() for _ in range(45)]
        self.assertEqual(collect.grade_grid(units, True)["r7_standalone"], "pass")
        self.assertEqual(collect.grade_grid(units, False)["r7_standalone"], "not_demonstrated")
        self.assertEqual(collect.grade_grid(units[:44], True)["r7_standalone"], "not_demonstrated")
        lost = units[:44] + [unit(drop="t_rise_n0")]
        self.assertEqual(collect.grade_grid(lost, True)["r7_standalone"], "not_demonstrated")

    def test_one_miss_is_a_miss(self):
        out = collect.grade_grid([unit() for _ in range(44)] + [unit(f=1.5e6)], True)
        self.assertEqual((out["r7_standalone"], out["n_pass"], out["n_miss"]), ("miss", 44, 1))


# Synthetic calibration targets for exercising the rule and grid mapping.
CODES = {"typical": 4, "ff": 7, "ss": 0, "fs": 3, "sf": 2}


def sweep():
    return [corner(f=2e6 + 1e5 * (target - code), code=code, process=p)
            for p, target in CODES.items() for code in range(8)]


class TrimAndEvidence(unittest.TestCase):
    F = [2.65e6, 2.42e6, 2.23e6, 2.07e6, 1.94e6, 1.82e6, 1.71e6, 1.61e6]

    def test_the_code_closest_to_2mhz_is_chosen_and_needs_all_eight(self):
        self.assertEqual(gen.choose_code(dict(enumerate(self.F))), 4)
        self.assertIsNone(gen.choose_code(dict(enumerate(self.F[:7]))))

        tie = dict(enumerate(self.F))
        tie.update({3: 2.05e6, 4: 1.95e6})
        self.assertEqual(gen.choose_code(tie), 3)

    def test_each_process_needs_eight_graded_nominal_codes(self):
        units = [collect.unit_record(c) for c in sweep()]
        trim = collect.calibration(units)
        self.assertEqual({p: t["chosen_code"] for p, t in trim.items()}, CODES)
        for replacement in ([], [units[-2]], [unit(code=7, process="sf", drop="t_rise_n1")],
                            [unit(code=7, process="sf", temp=125)], [unit(code=7, process="sf", rail=2.97)]):
            partial = collect.calibration(units[:-1] + replacement)
            self.assertIsNone(partial["sf"]["chosen_code"])
            self.assertEqual(partial["ff"], trim["ff"])

    def test_collector_rejects_an_in_band_grid_unit_at_another_process_code(self):
        grid = [corner(code=c, process=p, temp=t, rail=v) for p, c in CODES.items()
                for t in gen.TEMP for v in gen.VDD33]
        grid[-1] = corner(code=CODES["ff"], process="sf", temp=125, rail=3.63)
        reports = {"sweep": sweep(), "step": [corner()], "neg": [corner(f=1.2e6)], "grid": grid}
        with tempfile.TemporaryDirectory() as tmp:
            argv = []
            for member, corners in reports.items():
                path = os.path.join(tmp, member + ".json")
                with open(path, "w") as fh:
                    json.dump({"corners": corners}, fh)
                argv.extend(["--" + member, path])
            # Even if the declared matrices match, the observation must agree with the calibration.
            with redirect_stderr(io.StringIO()):
                rc, records, _ = run_collector(collect, argv, [{}], extra=(
                    mock.patch.object(collect.recordkit, "files_sha256", return_value={}),))
        self.assertEqual(rc, 1)
        record, = records
        self.assertEqual(record["grid"]["r7_standalone"], "not_demonstrated")
        self.assertEqual(record["evidence_failures"], [grid[-1]["corner_id"] + " ran code 7, sweep selects 2"])

    def test_controls_are_evidence_gates(self):
        self.assertEqual(collect.evidence_failures(CODES, [unit()], {"agrees": True}, {"check_fails": True}), [])
        self.assertEqual(len(collect.evidence_failures(CODES, [unit()], {"agrees": False}, {"check_fails": False})), 2)

    def test_step_check(self):
        self.assertTrue(collect.step_check([unit(process="ff", f=2.3e6), unit()], [unit()], 4)["agrees"])
        self.assertFalse(collect.step_check([unit()], [unit(f=1.99e6)], 4)["agrees"])
        self.assertFalse(collect.step_check([unit()], [], 4)["agrees"])


class Requests(unittest.TestCase):
    def test_committed_requests_are_what_the_generator_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("sim/osc-freq", "sim/lib", "design/netlists"):
                shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d),
                                ignore=shutil.ignore_patterns("build", "records", "__pycache__"))
            subprocess.run([sys.executable, "-I", os.path.join(tmp, "sim", "osc-freq", "gen_requests.py")], check=True)
            for name in os.listdir(os.path.join(tmp, "sim", "osc-freq")):
                with open(os.path.join(OSC, name)) as a, open(os.path.join(tmp, "sim", "osc-freq", name)) as b:
                    self.assertEqual(a.read(), b.read(), name)

    def test_grid_is_nine_points_at_the_selected_code_per_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            gen.write_calibrated_requests(CODES, tmp)
            with open(os.path.join(tmp, "matrix_grid.json")) as fh:
                m = json.load(fh)
            with open(os.path.join(tmp, "request_grid.json")) as fh:
                req = json.load(fh)
        self.assertEqual(m, {**req["corners"], "exclude": req["exclude"]})
        self.assertEqual(m["temperature_c"], [-40, 27, 125])
        self.assertEqual(m["supply_v"], {"vdd33": [2.97, 3.30, 3.63]})
        self.assertEqual(m["process"], gen.PROCESS)
        for p in m["process"]:
            rules = [e["params"] for e in m["exclude"] if e["process"] == p["name"]]
            retained = []
            for values in zip(*(m["params"]["b%d" % i] for i in range(3))):
                bits = {"b%d" % i: v for i, v in enumerate(values)}
                if not any(rule.items() <= bits.items() for rule in rules):
                    retained.append(sum(v << i for i, v in enumerate(values)))
            self.assertEqual(retained, [CODES[p["name"]]])

    def test_negative_control_netlist_differs_only_in_the_ramp_capacitor(self):
        with open(os.path.join(ROOT, "design", "netlists", "osc_ramp.spice")) as fh:
            design = fh.read().splitlines()
        with open(os.path.join(OSC, "osc_ramp_neg.spice")) as fh:
            neg = fh.read().splitlines()[1:]
        self.assertEqual([(a, b) for a, b in zip(design, neg) if a != b], [(gen.NEG_LINE, gen.NEG_REPL)])
        self.assertEqual(len(design), len(neg))


if __name__ == "__main__":
    unittest.main()
