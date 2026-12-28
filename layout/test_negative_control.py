"""Negative control for the PDK-native 30 kA DRC deck (T1 item 3, #23 / #404).

layout/drc/gen_negative_control.py draws one planted thick-top-metal
violation per shape and declares the rule id and um box of each.  The native
deck was run once on that GDS with the run of record's command options and
pins, and the report is committed as layout/drc/native-30k-negative-control.json.
These tests hold the committed report to the declaration.  They show that the
deck flagged the planted geometries.  They do not show that a rule ran on, or
holds for, layout/buck.gds: the production run only reported zero findings for
those rule ids, with rule execution unmeasured.

- the generator still reproduces the committed GDS, and the report's input
  hash is that GDS;
- the report was produced by the run of record's tools (klt, KLayout, PDK,
  deck content hash);
- the report lists every marker it counts (a truncated report is rejected);
- every planted violation is either flagged under its declared rule id at its
  box, or is declared "not shown to run" (none are, today);
- a marker counts for a plant only if it lies in that plant's box (within
  MARKER_SLACK_UM) and, when the report gives a polygon, the polygon itself
  covers part of the box;
- a rule declared not shown to run has no finding in the rule totals;
- every finding is a planted violation or a die-level density finding.

Needs the klayout Python module (the generator imports klayout.db); no PDK,
no klt, no standalone KLayout.

Run: python3 -m unittest discover -s layout -p 'test_*.py'
(not `-I`: it drops the user site-packages directory, which is where a
no-host-install klayout usually lives)
"""
import collections
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__))
DRC = os.path.join(HERE, "drc")
SCRIPT = os.path.join(DRC, "gen_negative_control.py")
GDS = os.path.join(DRC, "negative-control.gds")
REPORT = os.path.join(DRC, "native-30k-negative-control.json")
RUN_OF_RECORD = os.path.join(DRC, "native-30k-gf180mcuA.json")
GDS_REPO_PATH = "layout/drc/negative-control.gds"
# How far a marker may extend past its plant's box: enclosure markers (MT30.5)
# reach 1 nm beyond the metal edge.  Far less than the gap between plants.
MARKER_SLACK_UM = 0.1


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _load_generator():
    """Import layout/drc/gen_negative_control.py as a module (read-only: its
    PLANTS and NOT_SHOWN_TO_RUN are the declaration these tests hold the
    committed report to)."""
    spec = importlib.util.spec_from_file_location("gen_negative_control", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _overlaps(a, b):
    """Positive-area intersection of two um boxes."""
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _grown(box):
    return (box[0] - MARKER_SLACK_UM, box[1] - MARKER_SLACK_UM,
            box[2] + MARKER_SLACK_UM, box[3] + MARKER_SLACK_UM)


def _marker_at(v, box, dbu):
    """Whether finding v marks the plant drawn in box (um).

    The whole marker must lie in the box, within MARKER_SLACK_UM, so a large
    marker cannot be read as a hit for a plant it merely spans.  Plant boxes
    are disjoint by more than the slack, so a marker belongs to one plant at
    most.  When the report gives a polygon, the polygon (not its bounding box)
    must also cover part of the plant's box.
    """
    b = v["bbox"]
    bbox = (b["left"] * dbu, b["bottom"] * dbu, b["right"] * dbu, b["top"] * dbu)
    g, eps = _grown(box), dbu / 2
    if not (bbox[0] >= g[0] - eps and bbox[1] >= g[1] - eps
            and bbox[2] <= g[2] + eps and bbox[3] <= g[3] + eps):
        return False
    if v.get("polygon") is None:
        return _overlaps(bbox, box)
    marker = db.Region(db.Polygon([db.Point(x, y) for x, y in v["polygon"]]))
    plant = db.Region(db.Box(*[int(round(c / dbu)) for c in box]))
    return (marker & plant).area() > 0


def incomplete_report(report):
    """Why the marker list is not the whole result (empty when it is)."""
    problems = []
    listed = collections.Counter(v["rule"] for v in report["violations"])
    # klt sets the key only on a capped run (--max-violations).
    if report.get("violations_truncated"):
        problems.append("violations_truncated is set")
    if report["violation_count"] != len(report["violations"]):
        problems.append("violation_count %d, %d markers listed"
                        % (report["violation_count"], len(report["violations"])))
    for rule in sorted(set(listed) | set(report["rule_counts"])):
        if listed[rule] != report["rule_counts"].get(rule, 0):
            problems.append("%s: rule_counts %d, %d markers listed"
                            % (rule, report["rule_counts"].get(rule, 0), listed[rule]))
    return problems


def unflagged_plants(report, plants):
    """Planted (rule, plant) pairs that are neither marked nor declared."""
    problems = []
    for plant in plants:
        for rule in plant["rules"]:
            if rule in plant["not_shown_to_run"]:
                if not plant["not_shown_to_run"][rule].strip():
                    problems.append("%s: %s is declared not shown to run without a reason"
                                    % (plant["name"], rule))
            elif not any(v["rule"] == rule and _marker_at(v, plant["box"], report["dbu_um"])
                         for v in report["violations"]):
                problems.append("%s: no %s finding in the report at %s um, and %s is not declared "
                                "not shown to run in gen_negative_control.NOT_SHOWN_TO_RUN"
                                % (plant["name"], rule, plant["box"], rule))
    return problems


def stale_declarations(report, plants):
    """Declarations of "not shown to run" for rules the rule totals count."""
    return ["%s: %s is declared not shown to run but the report counts %d %s findings"
            % (plant["name"], rule, report["rule_counts"][rule], rule)
            for plant in plants for rule in plant["not_shown_to_run"]
            if report["rule_counts"].get(rule, 0)]


def unexplained_findings(report, plants, density):
    """Findings that are neither die-level density nor a plant's marker."""
    return ["%s at %s" % (v["rule"], v["bbox"])
            for v in report["violations"]
            if v["rule"] not in density
            and not any(v["rule"] in p["rules"] and _marker_at(v, p["box"], report["dbu_um"])
                        for p in plants)]


def _fixture_marker(rule, box, polygon=None):
    """A finding in klt's report shape; box and polygon are in 1 nm dbu."""
    return {"rule": rule, "polygon": polygon,
            "bbox": dict(zip(("left", "bottom", "right", "top"), box))}


def _fixture_report(violations):
    """A complete report holding violations, with totals to match."""
    counts = collections.Counter(v["rule"] for v in violations)
    return {"dbu_um": 0.001, "violations": violations,
            "violation_count": len(violations), "rule_counts": dict(counts)}


def _fixture_plant(name, box_um, rule):
    return {"name": name, "box": box_um, "rules": [rule], "not_shown_to_run": {}}


class NegativeControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = _load_generator()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.built = os.path.join(cls.tmp.name, "negative-control.gds")
        cls.build = subprocess.run([sys.executable, SCRIPT, "--out", cls.built],
                                   capture_output=True, text=True)
        if cls.build.returncode == 0:
            _, _, cls.plants = cls.gen.build()
        else:
            cls.plants = []
        with open(REPORT) as fh:
            cls.report = json.load(fh)
        with open(RUN_OF_RECORD) as fh:
            cls.run_of_record = json.load(fh)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_generator_output_matches_committed_gds(self):
        """gen_negative_control.py still reproduces negative-control.gds byte for byte."""
        r = self.build
        self.assertEqual(r.returncode, 0,
                         "gen_negative_control.py failed (%d):\n%s%s" % (r.returncode, r.stdout, r.stderr))
        self.assertEqual(sha256(self.built), sha256(GDS),
                         "gen_negative_control.py no longer reproduces layout/drc/negative-control.gds. "
                         "If the change is intended, regenerate the GDS and re-run the native deck on it "
                         "(layout/drc/README.md), otherwise the committed report is not about the GDS "
                         "the cited generator builds.")

    def test_report_is_the_run_of_record_on_this_gds(self):
        """The report's input hash is this GDS, and its tools are the native run of record's."""
        r = self.build
        self.assertEqual(r.returncode, 0, r.stderr)
        p, ref = self.report["provenance"], self.run_of_record["provenance"]
        self.assertEqual(self.report["file"]["path"], GDS_REPO_PATH)
        self.assertEqual(self.report["status"], "violations")
        self.assertEqual(p["input"]["content_hash"], "sha256:" + sha256(self.built))
        self.assertEqual(p["input"]["content_hash"], "sha256:" + sha256(GDS))
        for key in ("klt_version", "klt_git_commit", "klt_reinstall_spec", "klayout_version",
                    "klayout_module_version"):
            self.assertEqual(p[key], ref[key], key)
        for key in ("content_hash", "options", "preludes", "tree"):
            self.assertEqual(p["deck"][key], ref["deck"][key], "deck." + key)
        for key in ("name", "version"):
            self.assertEqual(p["pdk"][key], ref["pdk"][key], "pdk." + key)
        self.assertEqual(self.report["environment"], self.run_of_record["environment"])
        self.assertEqual(self.report["native_deck"]["preludes"], self.run_of_record["native_deck"]["preludes"])

    def test_report_lists_every_finding(self):
        """A truncated marker list cannot back any statement about a rule."""
        problems = incomplete_report(self.report)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_planted_violation_is_flagged_or_declared_not_shown(self):
        """Every planted rule id has a finding at the plant's box, or the plant
        declares it not shown to run with a reason.  A plant that is neither
        fails (#404)."""
        self.assertEqual(self.build.returncode, 0, self.build.stderr)
        self.assertGreater(len(self.plants), 0)
        problems = unflagged_plants(self.report, self.plants)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_not_shown_to_run_declarations_match_the_report(self):
        """A rule declared not shown to run has no finding in the rule totals;
        one that fires makes the declaration stale."""
        stale = stale_declarations(self.report, self.plants)
        self.assertEqual(stale, [], "\n".join(stale))

    def test_every_finding_is_a_planted_violation_or_die_level_density(self):
        """The report holds nothing the declaration does not account for: each
        finding is a density rule, or lies in a plant's box under a rule that
        plant declares."""
        density = set(self.gen.DENSITY_RULES)
        self.assertEqual(self.build.returncode, 0, self.build.stderr)
        unexplained = unexplained_findings(self.report, self.plants, density)
        self.assertEqual(unexplained, [],
                         "findings that are neither planted nor die-level density:\n" + "\n".join(unexplained))
        for rule in sorted(density):
            self.assertIn(rule, self.report["rule_counts"], "die-level %s no longer reported" % rule)

    def test_planted_boxes_are_disjoint(self):
        """One location, one plant: no plant's box, grown by the marker slack,
        overlaps another's."""
        for i, a in enumerate(self.plants):
            for b in self.plants[i + 1:]:
                self.assertFalse(_overlaps(_grown(a["box"]), _grown(b["box"])),
                                 "%s overlaps %s" % (a["name"], b["name"]))


class CheckerRegressionTests(unittest.TestCase):
    """The checks above, run on reports and plants made up here, so that they
    do not depend on which rules fired in the committed evidence."""

    def test_truncated_report_is_rejected(self):
        """A rule whose markers were all cut from the list is still counted, so
        it cannot be declared not shown to run."""
        plant = _fixture_plant("array", (0.0, 0.0, 10.0, 10.0), "V2.2b")
        report = _fixture_report([_fixture_marker("V2.2b", (1000, 1000, 2000, 2000))])
        self.assertEqual(incomplete_report(report), [])
        report["violations"] = []
        report["violations_truncated"] = True
        plant["not_shown_to_run"] = {"V2.2b": "scratch"}
        self.assertNotEqual(incomplete_report(report), [])
        self.assertNotEqual(stale_declarations(report, [plant]), [])

    def test_marker_spanning_plants_is_not_a_hit(self):
        """One L-shaped marker above and left of two plants covers neither,
        though its bounding box covers both; with or without the polygon it is
        no hit and is unexplained."""
        plants = [_fixture_plant("first", (10.0, 0.0, 20.0, 10.0), "MT30.8"),
                  _fixture_plant("second", (30.0, 0.0, 40.0, 10.0), "MT30.8")]
        inside = _fixture_report([
            _fixture_marker("MT30.8", (12000, 2000, 13000, 3000)),
            _fixture_marker("MT30.8", (32000, 2000, 33000, 3000))])
        self.assertEqual(unflagged_plants(inside, plants), [])
        self.assertEqual(unexplained_findings(inside, plants, set()), [])
        l_shape = [[0, 0], [0, 30000], [50000, 30000], [50000, 25000],
                   [5000, 25000], [5000, 0]]
        for polygon in (l_shape, None):
            report = _fixture_report(
                [_fixture_marker("MT30.8", (0, 0, 50000, 30000), polygon)])
            self.assertEqual(incomplete_report(report), [])
            self.assertEqual(len(unflagged_plants(report, plants)), 2)
            self.assertEqual(len(unexplained_findings(report, plants, set())), 1)

if __name__ == "__main__":
    unittest.main()
