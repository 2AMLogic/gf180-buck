"""Tests for sim/device-stress: verdict rules of collect.py, request/bench drift guards.

Run: python3 -m unittest discover sim/lib
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DS = os.path.join(ROOT, "sim", "device-stress")
sys.path.insert(0, HERE)
import recordkit  # noqa: E402
from test_collect_step_gate import DS_FAULT_V, DS_FINE_DT, OK_DT, corner, write_ds_raw  # noqa: E402
from test_recordkit import KLT, load_collector, run_collector  # noqa: E402

collect = load_collector("device-stress")


def unit(uid, sw_min=0.0, term=5.0, settled=True, edge_ok=True, dead=(2e-9, 4e-9), overlap=0.0):
    p = {"sw_min_v": sw_min, "sw_max_v": 5.0, "terminal_max": {"abs_v": term}}
    d = {"min_s": dead[0], "max_s": dead[1], "overlap_s": overlap}
    return {"id": uid, "peaks": p, "settled": settled, "edge": {"ok": edge_ok}, "dead_time": d,
            "dead_time_saved_window": d}


def row(units, fn, expected, coverage=()):
    return collect.judge(units, fn, expected, "t", {}, coverage)


class VerdictTest(unittest.TestCase):
    def test_interpolated_overlap_fails_r14_even_outside_the_measurement_window(self):
        # The first handoff overlaps from 1/3 to 2/3 of the 100 ps step.
        # The two later handoffs have dead times within the 1..6 ns band.
        t = [ps * 1e-12 for ps in (0, 100, 200, 300, 2200, 2300, 2400, 2500, 4400, 4500)]
        outgoing = [2, 0.5, 0.5, 0.5, 0.5, 2, 2, 0.5, 0.5, 0.5]
        incoming = [0.5, 2, 2, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 2]
        for vgs, vsg in ((outgoing, incoming), (incoming, outgoing)):
            gates = (t, [5.0] * len(t), [0.0] * len(t), [5.0 - v for v in vsg], vgs, 1.0, 1.0)
            saved = collect.sm.dead_time(*gates, t[0], t[-1])
            for start in (0, 2):
                with self.subTest(ls_first=vgs is outgoing, window_start=t[start]):
                    measured = collect.sm.dead_time(*gates, t[start], t[-1])
                    self.assertEqual(measured["n_pairs"], [1, 1])
                    self.assertGreaterEqual(measured["min_s"], collect.R14_MIN)
                    self.assertLessEqual(measured["max_s"], collect.R14_MAX)
                    self.assertEqual(measured["overlap_s"], t[1] if start == 0 else 0.0)
                    u = unit("handoff")
                    u.update(dead_time=measured, dead_time_saved_window=saved)
                    self.assertEqual(collect.r14_margin(u), -t[1])
                    self.assertEqual(row([u], collect.r14_margin, 1)["unit_status"][u["id"]], "fail")

    def test_complete_clean_set_passes(self):
        n = collect.EXPECTED["grid"]
        r = row([unit("u%d" % i) for i in range(n)], collect.r2_margin, n)
        self.assertEqual(r["verdict"], "pass")
        self.assertTrue(r["corner_set_complete"])
        self.assertFalse(r["coverage_failures"])

    def test_a_coverage_failure_keeps_a_full_length_clean_set_from_passing(self):
        """135 clean units whose report did not cover the grid: one corner missing, another doubled.
        The length is the grid's; the set is not."""
        n = collect.EXPECTED["grid"]
        cov = ["matrix_grid.json: coverage incomplete: 1 missing, 1 duplicate"]
        for fn in (collect.r2_margin, collect.r14_margin):
            r = row([unit("u%d" % i) for i in range(n)], fn, n, cov)
            with self.subTest(margin=fn.__name__):
                self.assertEqual((r["verdict"], r["corner_set_complete"], r["n_pass"], r["n_fail"]),
                                 ("not_demonstrated", False, n, 0))
                self.assertEqual(r["coverage_failures"], cov)

    def test_exact_coverage_does_not_lift_the_ctyp_subset(self):
        """A C-typ report covers its own three-unit matrix exactly and is still a subset of the grid."""
        n = collect.EXPECTED["ctyp"]
        for fn in (collect.r2_margin, collect.r14_margin):
            r = row([unit("u%d" % i) for i in range(n)], fn, n, [])
            with self.subTest(margin=fn.__name__):
                self.assertEqual((r["verdict"], r["corner_set_complete"], r["coverage_failures"]),
                                 ("not_demonstrated", False, []))

    def test_an_observed_violation_fails_on_an_incomplete_set_too(self):
        """A limit exceeded anywhere is a fail whatever the corner-matrix check said; a refusal
        (no verdict at all) withholds only the pass."""
        n = collect.EXPECTED["grid"]
        cov = ["matrix_grid.json: corner-matrix refused the report (report has no corners[] array)"]
        for fn, bad in ((collect.r2_margin, unit("bad", sw_min=-0.71)),
                        (collect.r14_margin, unit("bad", overlap=1e-12))):
            us = [unit("u%d" % i) for i in range(n - 1)] + [bad]
            r = row(us, fn, n, cov)
            with self.subTest(margin=fn.__name__):
                self.assertEqual((r["verdict"], r["failing_units"], r["corner_set_complete"]),
                                 ("fail", ["bad"], False))

    def test_clean_ctyp_subset_is_not_demonstrated(self):
        n = collect.EXPECTED["ctyp"]
        for fn in (collect.r2_margin, collect.r14_margin):
            r = row([unit("u%d" % i) for i in range(n)], fn, n)
            self.assertEqual(r["verdict"], "not_demonstrated")
            self.assertFalse(r["corner_set_complete"])

    def test_ctyp_subset_with_a_failure_still_fails(self):
        n = collect.EXPECTED["ctyp"]
        us = [unit("u%d" % i) for i in range(n - 1)] + [unit("bad", sw_min=-0.71)]
        self.assertEqual(row(us, collect.r2_margin, n)["verdict"], "fail")

    def test_134_of_135_clean_is_not_demonstrated(self):
        n = collect.EXPECTED["grid"] - 1
        self.assertEqual(row([unit("u%d" % i) for i in range(n)], collect.r2_margin, 135)["verdict"], "not_demonstrated")

    def test_135_with_one_no_value_unit_is_not_demonstrated(self):
        n = collect.EXPECTED["grid"]
        us = [unit("u%d" % i) for i in range(n - 1)] + [unit("x", settled=False)]
        self.assertEqual(row(us, collect.r2_margin, n)["verdict"], "not_demonstrated")

    def test_subset_cannot_pass_the_row(self):
        r = row([unit("a"), unit("b")], collect.r2_margin, 135)
        self.assertEqual(r["verdict"], "not_demonstrated")
        self.assertFalse(r["corner_set_complete"])

    def test_unsettled_run_yields_no_value(self):
        r = row([unit("a"), unit("b", settled=False)], collect.r2_margin, 2)
        self.assertEqual(r["verdict"], "not_demonstrated")
        self.assertEqual(r["no_value_units"], ["b"])

    def test_unresolved_edges_cannot_pass(self):
        r = row([unit("a", edge_ok=False)], collect.r2_margin, 1)
        self.assertEqual(r["verdict"], "not_demonstrated")

    def test_exceedance_fails_even_when_unsettled_and_unresolved(self):
        r = row([unit("a"), unit("b", sw_min=-0.71, settled=False, edge_ok=False)], collect.r2_margin, 2)
        self.assertEqual(r["verdict"], "fail")
        self.assertEqual(r["failing_units"], ["b"])
        self.assertEqual(r["binding"]["id"], "b")

    def test_six_volts_exactly_is_not_a_failure(self):
        self.assertGreaterEqual(collect.r2_margin(unit("a", term=6.0)), 0)
        self.assertLess(collect.r2_margin(unit("a", term=6.01)), 0)

    def test_dead_time_band_and_overlap(self):
        full = collect.EXPECTED["grid"]
        self.assertEqual(row([unit("u%d" % i, dead=(1e-9, 6e-9)) for i in range(full)], collect.r14_margin, full)["verdict"], "pass")
        self.assertEqual(row([unit("a", dead=(0.9e-9, 5e-9))], collect.r14_margin, 1)["verdict"], "fail")
        self.assertEqual(row([unit("a", dead=(2e-9, 6.1e-9))], collect.r14_margin, 1)["verdict"], "fail")
        self.assertEqual(row([unit("a", overlap=1e-12)], collect.r14_margin, 1)["verdict"], "fail")

    def test_missing_threshold_gives_no_value(self):
        u = unit("a")
        u["dead_time"] = None
        self.assertEqual(row([u], collect.r14_margin, 1)["verdict"], "not_demonstrated")

    def test_corner_id_parse(self):
        k = collect.parse_id("sf/5.500V/-40C/params:iload=0.05")
        self.assertEqual((k["process"], k["vin_v"], k["temp_c"], k["iload_a"]), ("sf", 5.5, -40.0, 0.05))


def matrix_ids(matrix):
    """The corner ids `klt corner-matrix check` expands a device-stress matrix to, in its order and
    its format: process x Vin x temperature x load."""
    with open(os.path.join(DS, matrix)) as fh:
        m = json.load(fh)
    return ["%s/%.3fV/%gC/params:iload=%g" % (p["name"], v, t, l)
            for p in m["process"] for v in m["supply_v"]["vsrc"]
            for t in m["temperature_c"] for l in m["params"]["iload"]]


GRID_IDS = matrix_ids("matrix_grid.json")        # the committed 135-unit grid
CTYP_IDS = matrix_ids("matrix_ctyp.json")        # the committed three-unit C-typ subset
LAST, BOGUS = GRID_IDS[-1], "zz/9.000V/0C/params:iload=0.5"
DUP_IDS = GRID_IDS[:-1] + [GRID_IDS[-2]]         # the last corner replaced by a duplicate of the one before it
BOGUS_IDS = GRID_IDS[:-1] + [BOGUS]              # the last corner replaced by an id the matrix does not declare
EXACT = {"matrix_size": 135, "observed_count": 135, "missing": [], "extra": [], "duplicate": [],
         "not_simulated": [], "non_finite": [], "out_of_bounds": []}
# what `klt corner-matrix check` reports for each report against matrix_grid.json (CoverageVerdictKltTest)
DUP_MSG = "matrix_grid.json: coverage incomplete: 1 missing, 1 duplicate"
BOGUS_MSG = "matrix_grid.json: coverage incomplete: 1 missing, 1 extra"
REFUSED_MSG = "matrix_grid.json: corner-matrix refused the report (report has no corners[] array)"
DUP_ENTRY = dict(EXACT, missing=[LAST], duplicate=[GRID_IDS[-2]])
INCOMPLETE = [("a corner replaced by a duplicate", DUP_IDS, DUP_ENTRY, DUP_MSG),
              ("a corner replaced by an unexpected id", BOGUS_IDS, dict(EXACT, missing=[LAST], extra=[BOGUS]), BOGUS_MSG),
              ("a refused matrix check", GRID_IDS, {"error": "report has no corners[] array"}, REFUSED_MSG)]


class CoverageVerdictTest(unittest.TestCase):
    """One collector run, both records: a row reports `corner_set_complete` only when the report covers
    the full grid exactly once (recordkit.coverage_failures of the corner-matrix verdict), so clean
    units on an incomplete grid read `not_demonstrated` while the process still reports the coverage
    error after writing both records. Every corner is handed one real grade of a synthetic waveform
    under its own id; the verdict is faked with the shapes the binary reports."""

    VTH_V = 1.0
    CYCLES = 48
    CID = "typical/5.000V/27C/params:iload=0.5"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        grades = []
        for name, fault in (("clean", None), ("fault", DS_FAULT_V)):
            raw = write_ds_raw(os.path.join(cls.tmp.name, name + ".raw"), cls.CYCLES, OK_DT, DS_FINE_DT, fault_v=fault)
            c = corner(cls.CID, raw)
            c["measurements"] = [{"name": "vthn", "value": cls.VTH_V}, {"name": "vthp", "value": cls.VTH_V}]
            grades.append(collect.unit_record(c))
        cls.clean, cls.fault = grades

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def collect_records(self, set_name, ids, entry, violating=None):
        """main() on a report of `ids` named for `set_name`; the corner `violating` names gets the
        fault grade. Returns (rc, {row: the record's row}, the collector's own stderr lines)."""
        path = os.path.join(self.tmp.name, "report.json")
        with open(path, "w") as fh:
            json.dump({"corners": [{"corner_id": i, "status": "pass"} for i in ids]}, fh)

        def graded(c):
            u = dict(self.fault if c["corner_id"] == violating else self.clean, id=c["corner_id"])
            u.update(recordkit.parse_id(c["corner_id"]))
            return u

        err = io.StringIO()
        with redirect_stderr(err):
            rc, written, _ = run_collector(collect, ["--report", path, "--set", set_name], [entry],
                                           [mock.patch.object(collect, "unit_record", graded)])
        self.assertEqual(len(written), 2, "the R2 record and the R14 record are both written")
        reported = "".join(line + "\n" for line in err.getvalue().splitlines() if line.startswith("collect.py: "))
        return rc, {rec["row"]: rec["rows"][rec["row"]] for rec in written}, reported

    def test_the_grades_are_a_clean_pass_and_an_r2_violation(self):
        self.assertEqual((len(GRID_IDS), len(CTYP_IDS)), (collect.EXPECTED["grid"], collect.EXPECTED["ctyp"]))
        for fn in (collect.r2_margin, collect.r14_margin):
            self.assertEqual(collect.status_of(self.clean, fn(self.clean)), "pass")
        self.assertEqual(collect.status_of(self.fault, collect.r2_margin(self.fault)), "fail")

    def test_an_incomplete_grid_is_not_demonstrated_in_both_records_and_fails_the_run(self):
        for name, ids, entry, msg in INCOMPLETE:
            with self.subTest(case=name):
                rc, rows, stderr = self.collect_records("grid", ids, entry)
                self.assertEqual((rc, stderr), (1, "collect.py: %s\n" % msg))
                self.assertEqual(sorted(rows), ["R14", "R2"])
                for row_name, row in rows.items():
                    self.assertEqual((row["verdict"], row["corner_set_complete"], row["n_pass"], row["n_fail"]),
                                     ("not_demonstrated", False, 135, 0), row_name)
                    self.assertEqual(row["coverage_failures"], [msg])

    def test_an_observed_violation_fails_r2_on_an_incomplete_grid(self):
        first = GRID_IDS[0]
        rc, rows, _ = self.collect_records("grid", DUP_IDS, DUP_ENTRY, violating=first)
        self.assertEqual(rc, 1)
        r2, r14 = rows["R2"], rows["R14"]
        self.assertEqual((r2["verdict"], r2["failing_units"], r2["corner_set_complete"]), ("fail", [first], False))
        self.assertEqual((r14["verdict"], r14["corner_set_complete"]), ("not_demonstrated", False),
                         "the gate spike leaves the dead time alone: R14 is only incomplete")

    def test_an_exact_clean_grid_passes_both_rows(self):
        rc, rows, stderr = self.collect_records("grid", GRID_IDS, EXACT)
        self.assertEqual((rc, stderr), (0, ""))
        for row_name, row in rows.items():
            self.assertEqual((row["verdict"], row["corner_set_complete"], row["coverage_failures"]),
                             ("pass", True, []), row_name)

    def test_an_exact_ctyp_report_remains_a_subset(self):
        rc, rows, stderr = self.collect_records("ctyp", CTYP_IDS, dict(EXACT, matrix_size=3, observed_count=3))
        self.assertEqual((rc, stderr), (0, ""))
        for row_name, row in rows.items():
            self.assertEqual((row["verdict"], row["corner_set_complete"], row["n_pass"], row["coverage_failures"]),
                             ("not_demonstrated", False, 3, []), row_name)


# Two real report shapes the collector cannot read a whole grid from: a committed record handed back as
# --report (no corners[] array, sim/README.md), and a grid report carrying a soft-start corner id.
NOT_A_REPORT = os.path.join(DS, "records", "20261102T083205Z-c8af5c655ffb.json")
SOFT_START_ID = "ff/5.500V/-40C/params:rload=3.6"
FOREIGN_IDS = GRID_IDS[:-1] + [SOFT_START_ID]
FOREIGN_MSG = BOGUS_MSG
NO_CORNERS = "report has no corners[] array: " + os.path.basename(NOT_A_REPORT)   # klt names the file
NO_CORNERS_MSG = "matrix_grid.json: corner-matrix refused the report (%s)" % NO_CORNERS


class UnreadableReportTest(unittest.TestCase):
    """The collector with its real `unit_record`: a report it cannot fully read still yields both
    records, each carrying the coverage diagnostic, before the run exits nonzero."""

    def run_main(self, report, entry):
        err = io.StringIO()
        with redirect_stderr(err):
            rc, written, _ = run_collector(collect, ["--report", report, "--set", "grid"], [entry])
        return rc, {rec["row"]: rec for rec in written}, err.getvalue()

    def test_a_report_with_no_corners_array_writes_both_rows(self):
        rc, recs, stderr = self.run_main(NOT_A_REPORT, {"error": NO_CORNERS})
        self.assertEqual((rc, sorted(recs)), (1, ["R14", "R2"]))
        self.assertIn("collect.py: %s\n" % NO_CORNERS_MSG, stderr)
        for name, rec in recs.items():
            row = rec["rows"][name]
            self.assertEqual((rec["units"], row["verdict"], row["corner_set_complete"], row["coverage_failures"]),
                             ([], "not_demonstrated", False, [NO_CORNERS_MSG]), name)

    def test_a_foreign_corner_id_is_not_graded_and_a_violation_elsewhere_still_fails(self):
        with tempfile.TemporaryDirectory() as d:
            raw = write_ds_raw(os.path.join(d, "fault.raw"), CoverageVerdictTest.CYCLES, OK_DT, DS_FINE_DT,
                               fault_v=DS_FAULT_V)
            corners = [{"corner_id": i, "status": "pass"} for i in FOREIGN_IDS]
            corners[0] = corner(GRID_IDS[0], raw)
            path = os.path.join(d, "report.json")
            with open(path, "w") as fh:
                json.dump({"corners": corners}, fh)
            rc, recs, stderr = self.run_main(path, dict(EXACT, missing=[LAST], extra=[SOFT_START_ID]))
        self.assertEqual((rc, sorted(recs)), (1, ["R14", "R2"]))
        self.assertIn("collect.py: %s\n" % FOREIGN_MSG, stderr)
        r2, r14 = recs["R2"]["rows"]["R2"], recs["R14"]["rows"]["R14"]
        self.assertEqual((r2["verdict"], r2["failing_units"]), ("fail", [GRID_IDS[0]]))
        self.assertEqual(r14["verdict"], "not_demonstrated")
        for row in (r2, r14):
            self.assertEqual((row["corner_set_complete"], row["coverage_failures"]), (False, [FOREIGN_MSG]))
            self.assertIn(SOFT_START_ID, row["no_value_units"])
        self.assertIn("not a device-stress corner", recs["R2"]["units"][-1]["reason"])


@unittest.skipUnless(KLT, "klt not on PATH (CI runs this suite before installing it)")
class CoverageVerdictKltTest(unittest.TestCase):
    """The real `klt corner-matrix check` on the committed grid: the id expansion the tests are built
    from (every other id is a declared corner, or `missing` / `extra` would name it) and the verdict
    shape CoverageVerdictTest fakes for a duplicated corner."""

    def test_a_duplicated_corner_is_one_missing_and_one_duplicate_at_full_length(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "report.json")
            with open(path, "w") as fh:
                json.dump({"corners": [{"corner_id": i, "status": "pass"} for i in DUP_IDS]}, fh)
            e = recordkit.corner_matrix_check(os.path.join(DS, "matrix_grid.json"), path)
        self.assertEqual((e["matrix_size"], e["observed_count"], e["missing"], e["duplicate"], e["extra"]),
                         (135, 135, [LAST], [GRID_IDS[-2]], []))
        self.assertEqual(recordkit.coverage_failures([e]), [DUP_MSG])

    def test_the_unreadable_report_shapes_get_the_faked_diagnostics(self):
        matrix = os.path.join(DS, "matrix_grid.json")
        e = recordkit.corner_matrix_check(matrix, NOT_A_REPORT)
        self.assertEqual(recordkit.coverage_failures([e]), [NO_CORNERS_MSG])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "report.json")
            with open(path, "w") as fh:
                json.dump({"corners": [{"corner_id": i, "status": "pass"} for i in FOREIGN_IDS]}, fh)
            e = recordkit.corner_matrix_check(matrix, path)
        self.assertEqual(recordkit.coverage_failures([e]), [FOREIGN_MSG])


HARNESS = os.path.join(ROOT, "sim", "lib", "bench_harness.spice")
CLOSED_LOOP_BENCHES = ("steady-state", "current-limit", "device-stress", "load-step", "soft-start")


# What the shared harness reads from the deck that includes it.
HARNESS_PARAMS = ("r_wire", "l_wire", "wires", "c_die", "esr_die", "vdd3", "vbg",
                  "t_en", "l_ind", "dcr", "c_wind", "r_wind", "c_out", "esr", "esl")

# Values that must mean the same thing in every closed-loop bench: the spec 0.2 external parts,
# the spec 0.3 package, the control-domain rails, and the inlined design.ngspice switches.
SHARED_ASSUMPTIONS = HARNESS_PARAMS + (
    "sw_stat_global", "sw_stat_mismatch", "mc_skew", "res_mc_skew", "cap_mc_skew", "fnoicor")

PARAM_ASSIGN = re.compile(r"(\w+)\s*=\s*(\S+)")


def params(path):
    """{name: value-as-written} over every .param line of a SPICE deck, continuations included."""
    out = {}
    for line in open(path).read().splitlines():
        s = line.strip()
        if not (s.startswith(".param") or s.startswith("+")):
            continue
        s = s[len(".param"):] if s.startswith(".param") else s[1:]
        out.update(PARAM_ASSIGN.findall(s))
    return out


def element_cards(path):
    """Lower-cased instance names of the element cards in a SPICE file (no directives,
    no comments, no continuations)."""
    names = []
    for line in open(path).read().splitlines():
        s = line.strip()
        if not s or s[0] in "*.+":
            continue
        names.append(s.split()[0].lower())
    return names


class DriftTest(unittest.TestCase):
    """Every closed-loop bench shares one harness instead of copying it (issue #151).

    This replaces the line-for-line comparison of the device-stress deck against the
    steady-state deck: the package, die decoupling, control-domain sources, buck_top
    instance and external L/C now live once in sim/lib/bench_harness.spice, and the
    guard covers all five decks rather than device-stress alone.
    """

    def test_harness_holds_the_shared_element_cards(self):
        names = element_cards(HARNESS)
        self.assertEqual(sorted(names), sorted(set(names)), "duplicate element name in the harness")
        for card in ("rwv", "lwv", "rws", "lws", "rwg", "lwg", "cdie", "rdie",
                     "vdd33", "vbg", "ipwm", "iss", "iocp", "iea",
                     "vt0", "vt1", "vt2", "ven", "xtop",
                     "lind", "rdcr", "cwind", "rwind", "cout", "resr", "lesl"):
            self.assertIn(card, names, "shared harness lost element card %r" % card)

    def test_every_closed_loop_bench_includes_the_harness(self):
        for bench in CLOSED_LOOP_BENCHES:
            deck = open(os.path.join(ROOT, "sim", bench, "bench.spice")).read()
            self.assertIn(".include ../lib/bench_harness.spice", deck,
                          "%s bench does not include the shared harness" % bench)

    def test_no_bench_redeclares_a_harness_card(self):
        shared = set(element_cards(HARNESS))
        for bench in CLOSED_LOOP_BENCHES:
            for name in element_cards(os.path.join(ROOT, "sim", bench, "bench.spice")):
                self.assertNotIn(name, shared,
                                 "%s bench re-declares harness card %r: the copy is back" % (bench, name))

    def test_vsrc_and_iosc_stay_in_every_top_level_deck(self):
        """The two cards the harness deliberately does not own.

        Vsrc: klt rescales that PWL per corner, which it can only do in the top-level deck
        (sim/device-stress/README.md). Iosc: current-limit sweeps the oscillator bias as
        osc_k, and ngspice does not re-parse `{12u*osc_k}` to the same double as the literal
        `12u`, so a single shared expression form would move every other deck's trajectory.
        """
        harness = element_cards(HARNESS)
        for card in ("vsrc", "iosc"):
            self.assertNotIn(card, harness, "%r does not belong in the shared harness" % card)
            for bench in CLOSED_LOOP_BENCHES:
                self.assertIn(card, element_cards(os.path.join(ROOT, "sim", bench, "bench.spice")),
                              "%s bench has no top-level %r" % (bench, card))

    def test_the_osc_bias_card_is_the_same_wherever_it_is_not_swept(self):
        """Only current-limit sweeps osc_k; the other four must write the identical literal."""
        cards = {}
        for bench in CLOSED_LOOP_BENCHES:
            for line in open(os.path.join(ROOT, "sim", bench, "bench.spice")).read().splitlines():
                if line.strip().lower().startswith("iosc "):
                    cards[bench] = line.strip()
        self.assertEqual(cards["current-limit"], "Iosc gnd_d ib_osc PWL(0 0 5u {12u*osc_k})")
        fixed = {b: c for b, c in cards.items() if b != "current-limit"}
        self.assertEqual(set(fixed.values()), {"Iosc gnd_d ib_osc PWL(0 0 5u 12u)"},
                         "the oscillator-bias card has drifted between decks: %r" % fixed)

    def test_every_bench_defines_the_params_the_harness_reads(self):
        # The harness is pure element cards; each deck declares the values it reads.
        for bench in CLOSED_LOOP_BENCHES:
            declared = params(os.path.join(ROOT, "sim", bench, "bench.spice"))
            for name in HARNESS_PARAMS:
                self.assertIn(name, declared,
                              "%s bench does not define %r, which the shared harness reads" % (bench, name))

    def test_the_shared_assumptions_agree_across_every_bench(self):
        """The P-T part and package values stay in each top-level deck, so guard them by value.

        They are not moved into the harness on purpose: `c_out` and `esr` are request axes in
        sim/load-step/request_{tol,full}.json and `c_wind` in sim/soft-start/probe_single3.json,
        while the same names are fixed assumptions in the other decks -- a deck's own axis
        defaults belong to that deck. (A `klt sim` corners.params override does reach a .param
        declared in an included file: probed on issue #151 with lfac=0.8, which gave l_ind
        2.64 uH. The mechanism is not the reason these lines stayed put.)
        """
        ref = params(os.path.join(ROOT, "sim", CLOSED_LOOP_BENCHES[0], "bench.spice"))
        for bench in CLOSED_LOOP_BENCHES[1:]:
            other = params(os.path.join(ROOT, "sim", bench, "bench.spice"))
            for name in SHARED_ASSUMPTIONS:
                self.assertEqual(ref[name], other[name],
                                 "%s bench has drifted on %r: %r vs %r in %s"
                                 % (bench, name, other[name], ref[name], CLOSED_LOOP_BENCHES[0]))

    def test_device_stress_keeps_its_own_includes_and_replicas(self):
        ds = open(os.path.join(DS, "bench.spice")).read()
        self.assertIn(".include ../steady-state/opamp_two_stage.spice", ds)
        for card in ("Xvthn", "Ithn", "Xvthp", "Vthp_s", "Ithp", "Bvthp"):
            self.assertIn(card, ds, "device-stress bench lost Vth replica card %r" % card)

    def test_generated_requests_match_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            # the generator imports sim/lib/genkit.py as ../lib/genkit.py: mirror that layout under tmp
            out = os.path.join(tmp, "device-stress")
            os.makedirs(out)
            shutil.copy(os.path.join(DS, "gen_requests.py"), out)
            shutil.copytree(os.path.join(ROOT, "sim", "lib"), os.path.join(tmp, "lib"))
            subprocess.run([sys.executable, "-I", os.path.join(out, "gen_requests.py")], check=True)
            for f in ("request_grid.json", "request_ctyp.json", "matrix_grid.json", "matrix_ctyp.json"):
                self.assertEqual(json.load(open(os.path.join(out, f))), json.load(open(os.path.join(DS, f))), f)

    def test_request_states_the_100ps_step_and_c_full(self):
        req = json.load(open(os.path.join(DS, "request_grid.json")))
        self.assertTrue(req["analysis"]["args"].startswith("100p "))
        self.assertEqual(req["analysis"]["args"].split()[-1], "100p")        # tmax
        c = req["corners"]
        self.assertEqual(len(c["process"]) * len(c["temperature_c"]) * len(c["supply_v"]["vsrc"]), 45)
        self.assertEqual(c["params"]["iload"], [0.0, 0.05, 0.5])


if __name__ == "__main__":
    unittest.main()
