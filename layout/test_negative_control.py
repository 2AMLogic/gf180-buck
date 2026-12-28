"""Negative control for the PDK-native 30 kA DRC deck (T1 item 3, #23 / #404).

layout/drc/gen_negative_control.py draws one planted thick-top-metal
violation per shape and declares the rule id and um box of each.  The native
deck was run once on that GDS with the run of record's command options and
pins, and the report is committed as layout/drc/native-30k-negative-control.json.
These tests hold the committed report to the declaration, so the deck's
silence on a rule at layout/buck.gds is a checked result, not a missing one:

- the generator still reproduces the committed GDS, and the report's input
  hash is that GDS;
- the report was produced by the run of record's tools (klt, KLayout, PDK,
  deck content hash);
- every planted violation is either flagged under its declared rule id at its
  box, or is declared "not shown to run" (none are, today);
- a rule declared not shown to run has no finding anywhere;
- every finding is a planted violation or a die-level density finding.

Needs the klayout Python module (the generator imports klayout.db); no PDK,
no klt, no standalone KLayout.

Run: python3 -m unittest discover -s layout -p 'test_*.py'
(not `-I`: it drops the user site-packages directory, which is where a
no-host-install klayout usually lives)
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DRC = os.path.join(HERE, "drc")
SCRIPT = os.path.join(DRC, "gen_negative_control.py")
GDS = os.path.join(DRC, "negative-control.gds")
REPORT = os.path.join(DRC, "native-30k-negative-control.json")
RUN_OF_RECORD = os.path.join(DRC, "native-30k-gf180mcuA.json")
GDS_REPO_PATH = "layout/drc/negative-control.gds"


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


def _bbox_um(v, dbu):
    """A finding's bbox in um, as (x0, y0, x1, y1)."""
    b = v["bbox"]
    return (b["left"] * dbu, b["bottom"] * dbu, b["right"] * dbu, b["top"] * dbu)


def _overlaps(a, b):
    """Positive-area intersection of two um boxes."""
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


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
        cls.findings = cls.report["violations"]
        cls.dbu = cls.report["dbu_um"]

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

    def test_each_planted_violation_is_flagged_or_declared_not_shown(self):
        """Every planted rule id has a finding at the plant's box, or the plant
        declares it not shown to run with a reason.  A plant that is neither
        fails (#404)."""
        problems = []
        shown = []
        self.assertEqual(self.build.returncode, 0, self.build.stderr)
        for plant in self.plants:
            for rule in plant["rules"]:
                if rule in plant["not_shown_to_run"]:
                    if not plant["not_shown_to_run"][rule].strip():
                        problems.append("%s: %s is declared not shown to run without a reason"
                                        % (plant["name"], rule))
                    continue
                hits = [v for v in self.findings if v["rule"] == rule and _overlaps(_bbox_um(v, self.dbu), plant["box"])]
                if hits:
                    shown.append("%s: %s x%d" % (plant["name"], rule, len(hits)))
                else:
                    problems.append("%s: no %s finding in the report at %s um, and %s is not declared "
                                    "not shown to run in gen_negative_control.NOT_SHOWN_TO_RUN"
                                    % (plant["name"], rule, plant["box"], rule))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(len(shown), 0)

    def test_not_shown_to_run_declarations_match_the_report(self):
        """A rule declared not shown to run has no finding anywhere in the report;
        one that fires makes the declaration stale."""
        stale = []
        for plant in self.plants:
            for rule in plant["not_shown_to_run"]:
                if any(v["rule"] == rule for v in self.findings):
                    stale.append("%s: %s is declared not shown to run but the report has %d %s findings"
                                 % (plant["name"], rule, self.report["rule_counts"].get(rule, 0), rule))
        self.assertEqual(stale, [], "\n".join(stale))

    def test_every_finding_is_a_planted_violation_or_die_level_density(self):
        """The report holds nothing the declaration does not account for: each
        finding is a density rule, or lies in a plant's box under a rule that
        plant declares."""
        density = set(self.gen.DENSITY_RULES)
        unexplained = []
        self.assertEqual(self.build.returncode, 0, self.build.stderr)
        for v in self.findings:
            if v["rule"] in density:
                continue
            box = _bbox_um(v, self.dbu)
            if not any(v["rule"] in p["rules"] and _overlaps(box, p["box"]) for p in self.plants):
                unexplained.append("%s at %s" % (v["rule"], tuple(round(c, 3) for c in box)))
        self.assertEqual(unexplained, [],
                         "findings that are neither planted nor die-level density:\n" + "\n".join(unexplained))
        for rule in sorted(density):
            self.assertIn(rule, self.report["rule_counts"], "die-level %s no longer reported" % rule)

    def test_planted_boxes_are_disjoint(self):
        """One location, one plant: no plant's box overlaps another's, so a
        finding at a box cannot be read as a hit for a neighbouring plant."""
        for i, a in enumerate(self.plants):
            for b in self.plants[i + 1:]:
                self.assertFalse(_overlaps(a["box"], b["box"]), "%s overlaps %s" % (a["name"], b["name"]))


if __name__ == "__main__":
    unittest.main()
