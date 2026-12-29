"""Tests for sim/soft-start-follower (issue #362): the settled test, the control verdict, the margin and
R4 arithmetic of collect.py, and request / bench drift guards.

Run: python3 -m unittest discover sim/lib
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SSF = os.path.join(ROOT, "sim", "soft-start-follower")
sys.path.insert(0, HERE)
from test_recordkit import load_collector  # noqa: E402

collect = load_collector("soft-start-follower")


def corner(process="typical", vdd33=3.3, temp=27, vref_in=1.5, rdiv=1e12, v=None, v690=None, tail=None):
    """A klt corner with this bench's measurements at one settled output level `v` (default: 17 mV low)."""
    v = vref_in - 0.017 if v is None else v
    v690 = v if v690 is None else v690
    tail = 0.0 if tail is None else tail
    vals = {"vss_690": v690, "vss_990": v, "vss_tail_max": v + tail / 2, "vss_tail_min": v - tail / 2,
            "vss_max": v, "vref_990": v / 2, "vbg_990": vref_in, "vdd_990": vdd33}
    cid = "%s/%.3fV/%dC/params:rdiv=%s,vref_in=%s" % (process, vdd33, temp, int(rdiv), vref_in)
    return {"corner_id": cid, "status": "pass", "diagnostics": [],
            "measurements": [{"name": k, "value": x, "unit": "V", "status": "pass"} for k, x in vals.items()]}


class SettledTest(unittest.TestCase):
    def test_a_flat_output_carries_its_signed_error_and_the_r4_term(self):
        u = collect.unit_record(corner())
        self.assertTrue(u["settled"])
        self.assertAlmostEqual(u["error_v"], -0.017)
        self.assertAlmostEqual(u["vout_error_v"], -0.017 * 1.2)       # x (1 + Rtop/Rbot) at the 0.2 ratio
        self.assertAlmostEqual(u["vout_error_pct"], 100 * -0.017 * 1.2 / 1.8)
        self.assertEqual((u["process"], u["vdd33_v"], u["temp_c"], u["vref_in_v"], u["load"]),
                         ("typical", 3.3, 27, 1.5, "none"))
        self.assertFalse(u["allowance_exhausted"])

    def test_an_output_still_moving_is_not_settled_and_carries_no_error(self):
        for kwargs in ({"tail": 2e-3}, {"v690": 1.4815}):
            u = collect.unit_record(corner(**kwargs))
            self.assertFalse(u["settled"], kwargs)
            self.assertNotIn("error_v", u)
            self.assertIn("not flat", u["reason"])

    def test_an_output_that_never_ramped_is_flat_but_not_settled(self):
        u = collect.unit_record(corner(v=0.0))
        self.assertEqual(u["tail_pp_v"], 0.0)
        self.assertFalse(u["settled"])
        self.assertNotIn("error_v", u)
        self.assertIn("ramp did not complete", u["reason"])

    def test_the_allowance_is_exceeded_strictly_beyond_100_mv(self):
        self.assertFalse(collect.unit_record(corner(v=1.5 - 0.0999))["allowance_exhausted"])
        self.assertTrue(collect.unit_record(corner(v=1.5 - 0.1001))["allowance_exhausted"])
        self.assertTrue(collect.unit_record(corner(v=1.5 + 0.101))["allowance_exhausted"])

    def test_a_unit_without_measurements_is_unsettled(self):
        u = collect.unit_record({"corner_id": "ss/2.970V/125C/params:rdiv=1000000000000,vref_in=1.47",
                                 "status": "timeout", "diagnostics": [{"code": "unit_timeout"}]})
        self.assertFalse(u["settled"])
        self.assertIsNone(u["vss_990_v"])
        self.assertEqual(u["klt_diagnostics"], ["unit_timeout"])


class ControlTest(unittest.TestCase):
    def test_each_load_reproduces_its_published_endpoint_within_half_a_millivolt(self):
        rows = [collect.control_row(collect.unit_record(corner(vref_in=1.2, v=v, rdiv=r)))
                for v, r in ((1.19804, 1e12), (1.18277, 1e6))]
        self.assertEqual([r["load"] for r in rows], ["none", "divider"])
        self.assertEqual([r["published_v"] for r in rows], [1.19804, 1.18277])
        self.assertTrue(all(r["reproduced"] for r in rows))
        self.assertEqual([r["difference_v"] for r in rows], [0.0, 0.0])
        self.assertAlmostEqual(rows[1]["divider_ratio"], 0.5)

    def test_a_millivolt_off_is_not_a_reproduction_and_the_difference_is_signed(self):
        row = collect.control_row(collect.unit_record(corner(vref_in=1.2, v=1.1970)))
        self.assertFalse(row["reproduced"])
        self.assertAlmostEqual(row["difference_v"], 1.1970 - 1.19804)
        self.assertAlmostEqual(collect.CONTROL_TOL_V, 0.5e-3)


class CharacterizeTest(unittest.TestCase):
    ERRORS = {"typical": -0.017, "ss": -0.098, "ff": 0.020}     # one error per process, every reference value

    def grid(self):
        units = [collect.unit_record(corner(process=p, vref_in=vref_in, v=vref_in + err))
                 for p, err in self.ERRORS.items() for vref_in in (1.47, 1.5, 1.53)]
        units.append(collect.unit_record(corner(process="fs", vref_in=1.5, v=1.5 - 0.2)))   # exhausts the allowance
        units.append(collect.unit_record(corner(process="sf", vref_in=1.5, v690=1.4)))      # still moving
        return units

    def test_lowest_and_highest_settled_output_and_their_corners(self):
        g = collect.characterize(self.grid())
        self.assertEqual((g["n_units"], g["n_settled"], g["n_unsettled"]), (11, 10, 1))
        self.assertAlmostEqual(g["lowest_settled"]["vss_990_v"], 1.3)        # the fs unit, 200 mV low
        self.assertTrue(g["lowest_settled"]["id"].startswith("fs/3.300V/27C/params:rdiv=1000000000000,vref_in=1.5"))
        self.assertAlmostEqual(g["highest_settled"]["vss_990_v"], 1.53 + 0.020)
        self.assertTrue(g["highest_settled"]["id"].startswith("ff/3.300V/27C/params:rdiv=1000000000000,vref_in=1.53"))

    def test_the_two_margins_are_recomputed_from_the_measured_outputs(self):
        g = collect.characterize(self.grid())
        self.assertAlmostEqual(g["low_corner_node"]["assumed_v"], 1.370)
        self.assertAlmostEqual(g["low_corner_node"]["measured_v"], 1.47 - 0.098)
        self.assertAlmostEqual(g["floor_margin"]["assumed_v"], 0.170)
        self.assertAlmostEqual(g["floor_margin"]["measured_v"], 1.47 - 0.098 - 1.20)
        self.assertAlmostEqual(g["node_high"]["assumed_v"], 1.630)
        self.assertAlmostEqual(g["node_high"]["measured_v"], 1.53 + 0.020)
        self.assertAlmostEqual(g["vout_min_margin"]["assumed_v"], 0.098)
        self.assertAlmostEqual(g["vout_min_margin"]["measured_v"], 1.728 - 1.53 - 0.020)

    def test_error_range_per_reference_value_and_the_nominal_corner(self):
        g = collect.characterize(self.grid())
        at = g["by_reference_v"]["1.5"]
        self.assertEqual(at["n_settled"], 4)               # three processes at this reference, and the fs unit
        self.assertAlmostEqual(at["error_v"]["min"], -0.2)
        self.assertAlmostEqual(at["error_v"]["max"], 0.020)
        self.assertAlmostEqual(at["error_v"]["nominal"], -0.017)
        self.assertAlmostEqual(at["vout_error_pct"]["nominal"], 100 * -0.017 * 1.2 / 1.8)
        self.assertAlmostEqual(g["by_reference_v"]["1.47"]["error_v"]["min"], -0.098)
        self.assertEqual(g["allowance_exhausted_units"],
                         ["fs/3.300V/27C/params:rdiv=1000000000000,vref_in=1.5"])
        self.assertEqual(g["unsettled_units"], ["sf/3.300V/27C/params:rdiv=1000000000000,vref_in=1.5"])
        self.assertIn("not flat", g["unsettled_reasons"][g["unsettled_units"][0]])

    def test_nothing_settled_gives_no_envelope(self):
        units = [collect.unit_record(corner(v=0.0))]
        g = collect.characterize(units)
        self.assertEqual((g["n_settled"], g["n_unsettled"]), (0, 1))
        self.assertNotIn("lowest_settled", g)
        self.assertNotIn("floor_margin", g)


class ModelsTest(unittest.TestCase):
    PIN = {"revision": "c6d73a35", "model_files": {collect.MODEL_LIB: "6edba54d"}}

    def report(self, version, sha, stamp="open_pdks c6d73a35"):
        worker = {"pdk": {"variant": "gf180mcuD", "stamp_scheme": "sources-sha256", "stamp_sha256": "ab" * 32,
                          "stamp_text": stamp, "install": {"version": version}},
                  "simulator": {"version_banner": "******\n** ngspice-47 : Circuit level simulation program\n"}}
        return {"environment": {"models_lib_sha256": "f6f4a96e", "remote": {"runner_models_lib_sha256": sha,
                                                                            "worker_environment": worker,
                                                                            "runner_klt_version": "0.10.0",
                                                                            "runner_compatibility": "match"}}}

    def test_the_runner_is_judged_against_the_pin_on_revision_and_model_bytes(self):
        m = collect.models(self.report("c6d73a35", "6edba54d"), self.PIN)
        self.assertEqual(m["runner_matches_pin"], {"revision": True, "models_lib": True})
        self.assertEqual(m["runner"]["ngspice_banner"], "** ngspice-47 : Circuit level simulation program")
        m = collect.models(self.report("f6eeac7d", "f6f4a96e"), self.PIN)
        self.assertEqual(m["runner_matches_pin"], {"revision": False, "models_lib": False})
        self.assertEqual(m["client_models_lib_sha256"], "f6f4a96e")

    def test_a_missing_fact_stays_unknown_never_a_match(self):
        m = collect.models({"environment": {}}, self.PIN)
        self.assertEqual(m["runner_matches_pin"], {"revision": None, "models_lib": None})
        self.assertIsNone(m["runner"]["revision"])


class RunnerTest(unittest.TestCase):
    def test_only_successful_jobs_with_reports_reach_the_collector(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = Path(tmp)
            shutil.copy(Path(SSF) / "run.sh", bench)
            (bench / "gen_requests.py").touch()
            (bench / "collect.py").write_text("print('collector ran')\n")
            klt = bench / "klt"
            klt.write_text("""#!/usr/bin/env python3
import os
from pathlib import Path
import sys

report = Path(sys.argv[sys.argv.index('--report-out') + 1])
if report.stem != os.environ['EMPTY_REPORT']:
    report.write_text('{}')
if report.stem in os.environ['FAILED_JOBS'].split():
    print(f'{report.stem} submit failed', file=sys.stderr)
    sys.exit(7)
""")
            klt.chmod(0o755)
            for failed, empty in [("", ""), ("control", ""), ("grid", ""), ("control grid", ""), ("", "grid")]:
                with self.subTest(failed=failed, empty=empty):
                    env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"],
                               FAILED_JOBS=failed, EMPTY_REPORT=empty)
                    run = subprocess.run([bench / "run.sh"], env=env, capture_output=True, text=True)
                    self.assertEqual(run.returncode == 0, not (failed or empty), run.stderr)
                    self.assertEqual("collector ran" in run.stdout, not (failed or empty))
                    for member in failed.split():
                        self.assertIn(f"{member} submit failed", run.stderr)


class DriftTest(unittest.TestCase):
    def load(self, name):
        with open(os.path.join(SSF, name)) as fh:
            return json.load(fh)

    def test_the_deck_is_the_soft_start_block_with_the_smoke_stimulus_and_the_direct_drive_load(self):
        with open(os.path.join(SSF, "bench.spice")) as fh:
            deck = fh.read()
        self.assertIn(".include ../../design/netlists/soft_start.spice", deck)
        self.assertNotIn("netlists/buck_top.spice", deck)
        self.assertIn("Xdut ibias vbg en vref_ss css vdd33 0 soft_start", deck)
        self.assertIn("Ib 0 ibias {ibias}", deck)
        self.assertIn("Vbg vbg 0 {vref_in}", deck)
        self.assertIn("PULSE(0 1 {t_en} 10n 10n 1 2)", deck)
        self.assertIn(".param ibias=10u cea=2p t_en=1u", deck)
        self.assertIn(".param vref_in=1.5 rdiv=1e12", deck)
        self.assertIn("Cea vref_ss 0 {cea}", deck)
        self.assertIn("Rref1 vref_ss vref {rdiv}", deck)
        self.assertIn("Rref2 vref 0 {rdiv}", deck)
        self.assertIn("sha256 091cb530bf85160a1f07878fb81f789ca367d018991c8ab41a584cd1a85c6692", deck)

    def test_the_requests_are_what_the_generator_writes(self):
        tmp = tempfile.mkdtemp()
        try:
            bench = os.path.join(tmp, "sim", "soft-start-follower")
            os.makedirs(bench)
            os.symlink(os.path.join(ROOT, "sim", "lib"), os.path.join(tmp, "sim", "lib"))
            shutil.copy(os.path.join(SSF, "gen_requests.py"), bench)
            subprocess.run([sys.executable, "-I", os.path.join(bench, "gen_requests.py")], check=True, capture_output=True)
            for name in ("request_grid.json", "matrix_grid.json", "request_control.json", "matrix_control.json"):
                with open(os.path.join(bench, name)) as fh:
                    self.assertEqual(self.load(name), json.load(fh), name)
        finally:
            shutil.rmtree(tmp)

    def test_the_grid_is_135_direct_drive_units_and_the_control_is_two(self):
        req = self.load("request_grid.json")
        c = req["corners"]
        n = len(c["process"]) * len(c["supply_v"]["vdd33"]) * len(c["temperature_c"]) * len(c["params"]["vref_in"])
        self.assertEqual(n, collect.EXPECTED["grid"])
        self.assertEqual(c["supply_v"], {"vdd33": [2.97, 3.3, 3.63]})
        self.assertEqual(c["params"], {"vref_in": [1.47, 1.5, 1.53], "rdiv": [1e12, 1e12, 1e12]})
        ctl = self.load("request_control.json")
        k = ctl["corners"]
        self.assertEqual(len(k["params"]["vref_in"]), collect.EXPECTED["control"])
        self.assertEqual(k["params"], {"vref_in": [1.2, 1.2], "rdiv": [1e12, 1e6]})
        for r in (req, ctl):
            self.assertEqual(r["analysis"], {"kind": "tran", "args": "100n 1m"})
            self.assertEqual(r["batch"]["capacity_wait_s"], 600)
            self.assertLess(r["batch"]["job_timeout_s"], 3600)

    def test_every_measurement_the_collector_reads_is_in_the_request(self):
        names = {m["name"] for m in self.load("request_grid.json")["measurements"]}
        self.assertEqual(names, set(collect.MEASURES))
