import cmath
import contextlib
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import extract


def sweep(fn, f0=1e3, f1=1e8, per_dec=200):
    n = int(round(math.log10(f1 / f0) * per_dec))
    fs = [f0 * 10 ** (i / per_dec) for i in range(n + 1)]
    return fs, [fn(f) for f in fs]


class IntegratorDelay(unittest.TestCase):
    """T = (fu/jf) * exp(-j*2*pi*f*tau): closed-form margins.
    fc = fu; PM = 90 - 360*fu*tau; -180 crossing at f = 1/(4*tau);
    GM = 20*log10(1/(4*tau*fu))."""
    fu, tau = 100e3, 0.5e-6

    def test_known_fc_pm_gm(self):
        fs, t = sweep(lambda f: self.fu / (1j * f) * cmath.exp(-2j * math.pi * f * self.tau))
        m = extract.margins(fs, t)
        self.assertAlmostEqual(m["fc_hz"], self.fu, delta=self.fu * 1e-3)
        self.assertAlmostEqual(m["pm_deg"], 90 - 360 * self.fu * self.tau, delta=0.05)
        self.assertAlmostEqual(m["gm_db"], 20 * math.log10(1 / (4 * self.tau * self.fu)), delta=0.05)
        self.assertEqual((m["n_unity"], m["n_180"]), (1, 1))

    def test_grade_pass_fail_and_rounding(self):
        fs, t = sweep(lambda f: self.fu / (1j * f) * cmath.exp(-2j * math.pi * f * self.tau))
        g = extract.grade(extract.margins(fs, t))
        self.assertEqual(g["pass"], {"fc": True, "pm": True, "gm": True, "all": True})
        self.assertAlmostEqual(g["pm_deg"], 72.0, delta=0.05)
        self.assertAlmostEqual(g["gm_db"], 13.98, delta=0.05)
        # same loop gain with a long delay: PM 90-360*100e3*2e-6 = 18 deg fails
        fs, t = sweep(lambda f: 100e3 / (1j * f) * cmath.exp(-2j * math.pi * f * 2e-6))
        g = extract.grade(extract.margins(fs, t))
        self.assertFalse(g["pass"]["pm"])
        self.assertFalse(g["pass"]["all"])

    def test_deterministic(self):
        fs, t = sweep(lambda f: self.fu / (1j * f) * cmath.exp(-2j * math.pi * f * self.tau))
        self.assertEqual(extract.grade(extract.margins(fs, t)), extract.grade(extract.margins(fs, t)))


class EdgeCases(unittest.TestCase):
    def test_pure_integrator_has_no_180_crossing(self):
        fs, t = sweep(lambda f: 200e3 / (1j * f))
        m = extract.margins(fs, t)
        self.assertIsNone(m["gm_db"])
        self.assertAlmostEqual(m["pm_deg"], 90.0, delta=1e-6)
        self.assertEqual(extract.grade(m)["gm_db"], "none")
        self.assertTrue(extract.grade(m)["pass"]["gm"])

    def test_gain_never_reaches_unity(self):
        fs, t = sweep(lambda f: 0.5 / (1j * f / 1e3))
        m = extract.margins(fs, t)
        self.assertIsNone(m["fc_hz"])
        g = extract.grade(m)
        self.assertIsNone(g["fc_khz"])
        self.assertFalse(g["pass"]["fc"])
        self.assertFalse(g["pass"]["all"])

    def test_fc_outside_band_fails_only_fc(self):
        fs, t = sweep(lambda f: 50e3 / (1j * f))
        g = extract.grade(extract.margins(fs, t))
        self.assertFalse(g["pass"]["fc"])
        self.assertTrue(g["pass"]["pm"])

    def test_unwrap_through_minus_180(self):
        out = extract.unwrap_deg([-170.0, 179.0, 170.0])
        self.assertEqual(out, [-170.0, -181.0, -190.0])


class RecordEnvelope(unittest.TestCase):
    """The issue #169 consolidation invariant: results_sha256 covers `points`
    alone, so growing the provenance envelope (repo_commit, klt, files_sha256)
    cannot move the graded numbers -- and every committed record reproduces it.
    The ngspice banner is the one envelope field that is checked rather than
    copied (issue #332): a record never quotes a banner that contradicts its
    own ngspice version."""

    PARAMS = {"vin": 5.0, "lfac": 1.0, "ceff": 4.7e-6, "esr": 0.005, "iload": 0.25}
    WORKER_BANNER = "******\n** ngspice-%s : Circuit level simulation program\n******\n"
    WORKER_LINE = "** ngspice-%s : Circuit level simulation program"
    FAILED_PROBE = "wrapper diagnostic\nngspice-wrapper: version probe unavailable"

    @staticmethod
    def write_sidecar(path, fs, t):
        """A klt complex_vectors artifact for T = t(f): v(b) = 1, v(vo) = -T."""
        with open(path, "w") as fh:
            json.dump({"frequency_hz": fs,
                       "data": {"v(vo)": {"real": [-x.real for x in t], "imag": [-x.imag for x in t]},
                                "v(b)": {"real": [1.0] * len(fs), "imag": [0.0] * len(fs)}}}, fh)

    def fixture(self, d, banner="ngspice-47", remote=None, worker=None, version=None):
        """A one-corner klt sim report. `banner` is the submitting host's
        engine_build.version_banner line, `version` the report's engine_version
        (the banner's digits unless given) and `worker`, when set, the runner's
        own banner under environment.remote.worker_environment."""
        fs, t = sweep(lambda f: 100e3 / (1j * f) * cmath.exp(-2j * math.pi * f * 0.5e-6))
        p = os.path.join(d, "point.json")
        self.write_sidecar(p, fs, t)
        remote = dict(remote or {})
        if worker is not None:
            remote["worker_environment"] = {"simulator": {"version_banner": worker}}
        return {"environment": {"engine_version": version or banner.split("-")[1],
                                "engine_build": {"version_banner": "x\n%s\ny" % banner},
                                "netlist_sha256": "deadbeef", "remote": remote},
                "corners": [{"corner_id": "typical/5.0V/27C/params:" + ",".join(
                                "%s=%r" % (k, v) for k, v in self.PARAMS.items()),
                             "status": "pass", "params": dict(self.PARAMS),
                             "artifacts": {"complex_vectors": p}}]}

    def test_results_sha_covers_points_alone(self):
        with tempfile.TemporaryDirectory() as d:
            rec = extract.build_record(self.fixture(d), self.request_file(d))
        self.assertEqual(rec["results_sha256"],
                         hashlib.sha256(json.dumps(rec["points"], sort_keys=True).encode()).hexdigest())

    def test_envelope_cannot_move_the_hash(self):
        with tempfile.TemporaryDirectory() as d:
            req = self.request_file(d, "{}")
            a = extract.build_record(self.fixture(d, banner="ngspice-44", remote={"job_id": "a"}), req)
            b = extract.build_record(self.fixture(d, banner="ngspice-47", remote={"job_id": "b"}), req)
        self.assertEqual(a["results_sha256"], b["results_sha256"])
        self.assertEqual(a["points"], b["points"])
        self.assertNotEqual((a["ngspice_banner"], a["deck_sha256"]), (b["ngspice_banner"], b["deck_sha256"]))

    def test_request_bytes_do_not_move_the_hash(self):
        with tempfile.TemporaryDirectory() as d:
            a = extract.build_record(self.fixture(d), self.request_file(d, '{"netlist": "a"}'))
            b = extract.build_record(self.fixture(d), self.request_file(d, '{"netlist": "b"}'))
        self.assertNotEqual(a["request_sha256"], b["request_sha256"])
        self.assertEqual(a["results_sha256"], b["results_sha256"])

    def test_committed_records_reproduce_their_hash(self):
        """Append-only evidence: every committed record's results_sha256 is the
        formula over its own points, and the newest record still carries the
        781e1a29003d prefix the whole history shares."""
        records = sorted(os.listdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "records")))
        newest = None
        for name in records:
            if not name.endswith(".json"):
                continue
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "records", name)) as fh:
                rec = json.load(fh)
            self.assertEqual(rec["results_sha256"],
                             hashlib.sha256(json.dumps(rec["points"], sort_keys=True).encode()).hexdigest(),
                             name)
            newest = rec
        self.assertTrue(newest and newest["results_sha256"].startswith("781e1a29003d"), records[-1])

    def test_runner_banner_over_the_submitting_hosts(self):
        """Klt 0.9.0 (the previous pin, issue #356) reports engine_build from
        the submitting host, so a fleet run quotes the worker's banner. The
        first two pairs reproduce banner conflicts from committed records
        (issue #332), each with its own recorded client version."""
        for client, runner in (("42", "46"), ("46", "47"), ("42", "47"), ("47", "47.x")):
            with self.subTest(client=client, runner=runner), tempfile.TemporaryDirectory() as d:
                report = self.fixture(d, banner="ngspice-" + client, version=runner, remote={"job_id": "a"},
                                      worker=self.WORKER_BANNER % runner)
                rec = extract.build_record(report, self.request_file(d))
            self.assertEqual(rec["ngspice"], runner)
            self.assertEqual(rec["ngspice_banner"], [self.WORKER_LINE % runner])
        with tempfile.TemporaryDirectory() as d:
            report = self.fixture(d, worker=self.WORKER_BANNER % "47")
            report["environment"]["engine_build"] = None
            rec = extract.build_record(report, self.request_file(d))
        self.assertEqual(rec["ngspice_banner"], [self.WORKER_LINE % "47"])

    def test_client_banner_when_the_report_has_no_runner_banner(self):
        """A local run, or a remote report whose worker capture carries no version line
        (no capture, a failed --version probe, a non-string): the client's banner, as before."""
        no_version_line = "******\nprobe failed\n"
        failed_worker = self.worker_capture(self.FAILED_PROBE)
        for remote in ({}, {"job_id": "a"}, {"worker_environment": None}, {"worker_environment": {"simulator": None}},
                       self.worker_capture(None), self.worker_capture(47), self.worker_capture(no_version_line),
                       failed_worker, {"fleet": [failed_worker]}):
            with self.subTest(remote=remote), tempfile.TemporaryDirectory() as d:
                rec = extract.build_record(self.fixture(d, remote=remote), self.request_file(d))
                self.assertEqual((rec["ngspice"], rec["ngspice_banner"]), ("47", ["ngspice-47"]))

    def shards(self, *versions):
        """A sharded run's environment.remote: one fleet member per version, plus a lost slot."""
        return {"fleet": [{"worker_environment": {"simulator": {"version_banner": self.WORKER_BANNER % v}}}
                          for v in versions] + [None]}

    def test_sharded_run_quotes_the_banner_every_shard_reported(self):
        with tempfile.TemporaryDirectory() as d:
            report = self.fixture(d, banner="ngspice-46", version="47", remote=self.shards("47"))
            rec = extract.build_record(report, self.request_file(d))
        self.assertEqual(rec["ngspice_banner"], [self.WORKER_LINE % "47"])

    def test_non_list_fleet_preserves_direct_worker_banner(self):
        with tempfile.TemporaryDirectory() as d:
            report = self.fixture(d, banner="ngspice-42", version="47", remote={"fleet": 2},
                                  worker=self.WORKER_BANNER % "47")
            rec = extract.build_record(report, self.request_file(d))
        self.assertEqual(rec["ngspice_banner"], [self.WORKER_LINE % "47"])

    def test_banner_contradicting_engine_version_is_refused(self):
        """build_record raises naming both values: the worker's banner disagrees, the shards
        disagree, or -- the client's being only a fallback -- with no runner banner it does."""
        no_capture, client = {"job_id": "a"}, {"banner": "ngspice-42", "version": "47"}
        refused = ["ngspice-42", "'47'", "no runner banner"]
        no_version_line = self.worker_capture("******\nprobe failed\n")
        cases = [
            ("worker", {"worker": self.WORKER_BANNER % "46"}, ["ngspice-46", "'47'"]),
            ("shards", {"remote": self.shards("46", "47")}, ["ngspice-46", "ngspice-47"]),
            ("client, no worker capture", {**client, "remote": no_capture}, refused),
            ("client, null worker banner", {**client, "remote": self.worker_capture(None)}, refused),
            ("client, non-string worker banner", {**client, "remote": self.worker_capture(47)}, refused),
            ("client, versionless worker banner", {**client, "remote": no_version_line}, refused),
        ]
        for name, kw, expected in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError) as cm:
                    extract.build_record(self.fixture(d, **kw), self.request_file(d))
                for text in expected:
                    self.assertIn(text, str(cm.exception))

    def worker_capture(self, version_banner):
        """environment.remote of a job whose worker reported `version_banner`."""
        return {"worker_environment": {"simulator": {"version_banner": version_banner}}}

    def test_report_without_any_version_line_is_refused(self):
        no_version_line = {"version_banner": "******\nprobe failed\n"}
        for engine_build in ({"version_banner": None}, no_version_line, None, "ngspice-47"):
            with self.subTest(engine_build=engine_build), tempfile.TemporaryDirectory() as d:
                report = self.fixture(d, remote={"job_id": "a"})
                report["environment"]["engine_build"] = engine_build
                with self.assertRaises(ValueError) as cm:
                    extract.build_record(report, self.request_file(d))
                for text in ("'47'", "no runner banner"):
                    self.assertIn(text, str(cm.exception))

    def test_report_without_engine_version_is_refused(self):
        for version in (None, 47, ""):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as d:
                report = self.fixture(d, worker=self.WORKER_BANNER % "47")
                report["environment"]["engine_version"] = version
                with self.assertRaises(ValueError) as cm:
                    extract.build_record(report, self.request_file(d))
                for text in (self.WORKER_LINE % "47", repr(version)):
                    self.assertIn(text, str(cm.exception))

    def test_main_writes_no_record_from_a_contradicting_report(self):
        cases = [
            ({"banner": "ngspice-42", "version": "47", "remote": {"job_id": "a"}},
             ("ngspice-42", "'47'", "no runner banner")),
            ({"banner": "ngspice-42", "version": "47", "worker": self.FAILED_PROBE},
             ("ngspice-42", "'47'", "no runner banner")),
            ({"version": "wrapper", "worker": self.FAILED_PROBE},
             ("ngspice-47", "'wrapper'", "no runner banner")),
            ({"banner": self.FAILED_PROBE.splitlines()[1], "version": "wrapper"},
             ("no ngspice version line", "'wrapper'", "no runner banner")),
        ]
        for kwargs, expected in cases:
            with self.subTest(report=kwargs), tempfile.TemporaryDirectory() as d:
                report = os.path.join(d, "report.json")
                with open(report, "w") as fh:
                    json.dump(self.fixture(d, **kwargs), fh)
                out = os.path.join(d, "records")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = extract.main(["--report", report, "--request", self.request_file(d), "--out-dir", out])
                self.assertNotEqual(rc, 0)
                self.assertFalse(os.path.exists(out))
                for text in expected:
                    self.assertIn(text, err.getvalue())

    def run_main(self, d, out, job="a", tag=(), **fixture_kwargs):
        report = os.path.join(d, "report.json")
        with open(report, "w") as fh:
            remote = {"job_id": job, "client_klt_version": "0.10.0", "runner_klt_version": "0.10.0"}
            json.dump(self.fixture(d, remote=remote, **fixture_kwargs), fh)
        # sweep_request.json is generated and gitignored, so stub the file hash. header()
        # shells out to `klt` and `git`; stub it too so the stdlib-only CI lane
        # does not require the pinned klt install or a live checkout.
        hdr = {"utc": "20000101T000000Z", "repo_commit": "0" * 12, "klt": "klt-stub"}
        with mock.patch.object(extract.recordkit, "files_sha256", return_value={"x": "0"}), \
                mock.patch.object(extract.recordkit, "header", return_value=("20000101T000000Z", "0" * 12, hdr)):
            return extract.main(["--report", report, "--request", self.request_file(d),
                                 "--out-dir", out, *tag])

    def test_new_hash_writes_full_record_and_no_run_row(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "records")
            self.assertEqual(self.run_main(d, out), 0)
            self.assertEqual([n.endswith(".json") for n in os.listdir(out)], [True])

    def test_equal_hash_appends_one_row_and_no_record(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "records")
            self.assertEqual(self.run_main(d, out), 0)
            (first,) = os.listdir(out)
            full_record = Path(out) / first
            original = full_record.read_bytes()
            self.assertEqual(self.run_main(d, out, banner="ngspice-42", version="48",
                                           worker=self.WORKER_BANNER % "48", job="b", tag=["--tag=-x"]), 0)
            self.assertEqual(sorted(os.listdir(out)), sorted([first, "runs.jsonl"]))
            log = Path(out) / "runs.jsonl"
            first_row = log.read_bytes()
            rows = first_row.splitlines()
            self.assertEqual(len(rows), 1)
            self.assertEqual(json.loads(rows[0]), {
                "record": first,
                "results_sha256": json.loads(original)["results_sha256"],
                "generated_utc": "20000101T000000Z",
                "ngspice": "48",
                "remote": {"job_id": "b", "client_klt_version": "0.10.0", "runner_klt_version": "0.10.0"},
                "environment": {"repo_commit": "0" * 12, "files_sha256": {"x": "0"}},
            })
            self.assertEqual(self.run_main(d, out, job="c"), 0)
            appended = log.read_bytes()
            self.assertTrue(appended.startswith(first_row))
            self.assertEqual(len(appended.splitlines()), 2)
            self.assertEqual(full_record.read_bytes(), original)

    def test_malformed_runs_log_is_a_hard_error(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "records")
            self.run_main(d, out)
            with open(os.path.join(out, "runs.jsonl"), "w") as fh:
                fh.write("{broken\n")
            self.assertEqual(self.run_main(d, out), 1)
            with open(os.path.join(out, "runs.jsonl")) as fh:
                self.assertEqual(fh.read(), "{broken\n")

    @staticmethod
    def request_file(d, body='{"netlist": "buck_avg.spice"}'):
        p = os.path.join(d, "sweep_request.json")
        with open(p, "w") as fh:
            fh.write(body)
        return p


if __name__ == "__main__":
    unittest.main()
