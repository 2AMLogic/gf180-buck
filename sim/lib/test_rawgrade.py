"""Unit tests for rawgrade on synthetic ngspice ASCII rawfiles with known answers.

Run: python3 -m unittest discover sim/lib
"""
import gc
import math
import os
import sys
import tempfile
import unittest
from itertools import cycle
from types import FrameType
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buckmeas as bm  # noqa: E402
import rawgrade as rg  # noqa: E402

F = 1.9e6  # deliberately not the 2 MHz buckmeas default: the clock must come from V(sw)
T = 1.0 / F
VIN, ILOAD, VO = 5.0, 0.25, 1.8
DUTY = 0.36
I_SRC = 0.1  # A drawn from the board-side source -> Pin = 0.5 W -> eta = 0.9
NAMES = ["time", "i(lind)", "v(out)", "v(sw_d)", "v(vsrc)", "i(vsrc)"]


def ringing_square(n_cycles, vin=VIN):
    """Samples of a switch node that rings after every rising edge: it falls from
    the rail to 1.6 V (above vin/4, so the guard is not re-armed) and climbs back
    over vin/2 before it drops to 0.2 V. The k-th real edge is t[5k] -> t[5k+1]."""
    t, v = [0.0], [0.2]
    for k in range(n_cycles):
        t += [k * T + 0.3 * T, k * T + 0.4 * T, k * T + 0.5 * T, k * T + 0.6 * T, (k + 1) * T]
        v += [vin, 1.6, vin, 0.2, 0.2]
    return t, v


def write_raw(path, n_cycles, vout_fn=None, per_cycle=100, t0=0.0, names=None, skip_cycle=None):
    names = names or NAMES
    dt = T / per_cycle
    rows = []
    for k in range(int(n_cycles * per_cycle) + 1):
        t = t0 + k * dt
        ph = (t * F) % 1.0
        vsw = VIN if ph < DUTY else 0.0
        if skip_cycle is not None and int((t - t0) * F + 1e-9) == skip_cycle:
            vsw = 0.0
        il = ILOAD + 0.1 * (2 * ph if ph < 0.5 else 2 * (1 - ph)) - 0.05
        vo = vout_fn(t) if vout_fn else VO + 0.005 * math.sin(2 * math.pi * F * t)
        vals = {"time": t, "i(lind)": il, "v(out)": vo, "v(sw_d)": vsw, "v(vsrc)": VIN, "i(vsrc)": -I_SRC}
        rows.append([vals.get(n, 0.0) for n in names])
    with open(path, "w") as fh:
        fh.write("Title: synthetic\nPlotname: Transient Analysis\nFlags: real\n")
        fh.write("No. Variables: %d\nNo. Points: %d\nVariables:\n" % (len(names), len(rows)))
        for i, n in enumerate(names):
            fh.write("\t%d\t%s\t%s\n" % (i, n, "time" if n == "time" else "voltage"))
        fh.write("Values:\n")
        for k, row in enumerate(rows):
            fh.write(" %d\t%.15e\n" % (k, row[0]))
            for x in row[1:]:
                fh.write("\t%.15e\n" % x)


class RawGradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "waveform.raw")

    def tearDown(self):
        self.tmp.cleanup()

    def test_settled_run_known_values(self):
        write_raw(self.path, 130)
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertTrue(r["graded"])
        self.assertAlmostEqual(r["clock"]["f_hz"] / F, 1.0, delta=2e-3)
        self.assertTrue(r["settle"]["settled"])
        self.assertAlmostEqual(r["R4_vout_mean"]["mean_v"], VO, delta=2e-3)
        self.assertAlmostEqual(r["R9_R10_efficiency"]["eta"], VO * ILOAD / (VIN * I_SRC), delta=5e-3)
        self.assertTrue(r["R7_f_sw"]["available"])
        self.assertAlmostEqual(r["R7_f_sw"]["hz"] / F, 1.0, delta=2e-3)
        self.assertAlmostEqual(r["R8_il_pp"]["pp_a"], 0.1, delta=5e-3)

    def test_pwm_regularity_flags_a_skipped_pulse(self):
        write_raw(self.path, 60)
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        reg = r["pwm_regularity"]
        self.assertAlmostEqual(reg["max_over_median"], 1.0, delta=0.02)
        self.assertAlmostEqual(reg["il_min_a"], ILOAD - 0.05, delta=2e-3)
        write_raw(self.path, 60, skip_cycle=30)  # one pulse missing: the longest gap is ~2 periods
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertGreater(r["pwm_regularity"]["max_over_median"], 1.8)

    def test_drifting_run_reports_no_value(self):
        # Vout ramps 1.0 -> 2.0 V over the run: consecutive windows differ by far more than 0.1 %
        t_end = 130 * T
        write_raw(self.path, 130, vout_fn=lambda t: 1.0 + t / t_end)
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertTrue(r["graded"])
        self.assertFalse(r["settle"]["settled"])
        self.assertFalse(r["R4_vout_mean"]["available"])
        self.assertFalse(r["R7_f_sw"]["available"])
        self.assertFalse(r["R9_R10_efficiency"]["available"])

    def test_clock_phase_offset_does_not_matter(self):
        write_raw(self.path, 130, t0=0.37 * T)
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertTrue(r["settle"]["settled"])
        self.assertAlmostEqual(r["R9_R10_efficiency"]["eta"], 0.9, delta=5e-3)

    def test_too_few_cycles_is_not_graded(self):
        write_raw(self.path, 30)
        r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertFalse(r["graded"])

    def test_missing_vector_raises(self):
        write_raw(self.path, 5, names=["time", "i(lind)", "v(out)"])
        with self.assertRaises(ValueError):
            rg.read_ascii_raw(self.path)

    def test_grade_reads_the_path_once_and_grades_those_columns(self):
        """`grade(raw_path)` is the wrapper the path-based callers keep: one parse of the file,
        then the column grader a caller that already parsed it calls directly."""
        write_raw(self.path, 130)
        cols = rg.read_ascii_raw(self.path)
        with mock.patch.object(rg, "read_ascii_raw", wraps=rg.read_ascii_raw) as parse:
            r = rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertEqual(parse.call_count, 1)
        self.assertEqual(r, rg.grade_columns(cols, VIN, ILOAD, step_max=T / 100 * 1.001))

    def test_grade_columns_matches_grade_without_a_clock(self):
        """The no-clock return is the column grader's too, so both entry points agree on a run
        that carries no value."""
        write_raw(self.path, 30)
        cols = rg.read_ascii_raw(self.path)
        r = rg.grade_columns(cols, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertFalse(r["graded"])
        self.assertEqual(r, rg.grade(self.path, VIN, ILOAD, step_max=T / 100 * 1.001))


class ReadAsciiRawTest(unittest.TestCase):
    """The one ASCII reader behind the path-based grader and the collectors: the columns it
    returns and the reasons it refuses a rawfile with."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "waveform.raw")

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, text, needed=rg.NEEDED):
        """Lay `text` down byte for byte (a CRLF stays one) and read it back as a rawfile."""
        with open(self.path, "w", newline="") as fh:
            fh.write(text)
        return rg.read_ascii_raw(self.path, needed)

    def parts(self, n_cycles=5, names=None):
        """A fixture as the reader cuts it: the header through its `Values:` line, and the body tokens."""
        write_raw(self.path, n_cycles, names=names)
        with open(self.path) as fh:
            head, _, body = fh.read().partition("\nValues:\n")
        return head + "\nValues:\n", body.split()

    def test_every_vector_is_returned_in_file_order(self):
        """Vectors beyond NEEDED are columns too, in the order the header lists them."""
        names = ["time", "v(xtop.gh)", "i(lind)", "v(out)", "v(sw_d)", "v(vsrc)", "i(vsrc)", "v(gnd_d)"]
        write_raw(self.path, 5, names=names)
        c = rg.read_ascii_raw(self.path)
        self.assertEqual(list(c), names)
        for n in names:
            self.assertEqual(len(c[n]), 501)
        self.assertEqual(c["v(vsrc)"], [VIN] * 501)
        self.assertEqual(c["v(xtop.gh)"], [0.0] * 501)  # a vector the fixture does not model
        self.assertAlmostEqual(c["time"][-1], 5 * T)

    def test_the_whitespace_between_tokens_does_not_matter(self):
        """One value per line as ngspice writes it, or the same tokens run together with spaces,
        tabs, blank lines, CRLF line endings and no final newline: one parse."""
        head, toks = self.parts()
        want = self.read(head + "\n".join(toks) + "\n")
        per_point = "\n".join(" ".join(toks[k:k + 7]) for k in range(0, len(toks), 7))
        mixed = "".join(t + s for t, s in zip(toks, cycle([" ", "\t", "   ", "\n", "\n\n\t"])))
        layouts = {"one token per line": "\n".join(toks), "one point per line": per_point,
                   "tabs, spaces and blank lines": mixed, "CRLF": "\r\n".join(toks)}
        for label, body in layouts.items():
            with self.subTest(layout=label):
                self.assertEqual(self.read(head + body), want)
        self.assertEqual(self.read(head.replace("\n", "\r\n") + "\r\n".join(toks) + "\r\n"), want)

    def test_header_names_are_lowercased(self):
        head, toks = self.parts(names=["Time", "I(LIND)", "v(out)", "V(SW_D)", "v(vsrc)", "i(vsrc)"])
        c = self.read(head + "\n".join(toks))
        self.assertEqual(list(c), NAMES)  # and NEEDED, all lower case, is satisfied

    def test_point_indexes_are_skipped_not_read(self):
        """Token 0 of each point is its index: dropped, never converted, so indexes that are not
        the point's number, or not numbers at all, parse to the same columns."""
        head, toks = self.parts()
        want = self.read(head + "\n".join(toks))
        for label, index in (("a word", "idx"), ("a dash", "-")):
            reindexed = list(toks)
            for k in range(0, len(reindexed), 7):
                reindexed[k] = index
            with self.subTest(indexes=label):
                self.assertEqual(self.read(head + "\n".join(reindexed)), want)

    def test_a_truncated_point_is_refused_with_its_token_count(self):
        """A body that stops inside a point is malformed, and the reason counts every token read:
        inside the first point, inside a later one, and with only the last token missing."""
        head, toks = self.parts()
        for cut in (3, 7 * 12 + 1, len(toks) - 1):
            with self.subTest(tokens=cut):
                with self.assertRaises(ValueError) as cm:
                    self.read(head + " ".join(toks[:cut]))
                self.assertEqual(str(cm.exception), "malformed rawfile: %d tokens for 6 variables" % cut)

    def test_a_value_that_is_not_a_number_is_the_float_error(self):
        head, toks = self.parts(1)
        toks[9] = "x"
        with self.assertRaisesRegex(ValueError, "could not convert string to float: 'x'"):
            self.read(head + "\n".join(toks))

    def test_handled_conversion_error_releases_reader_frame(self):
        head, toks = self.parts(1)
        toks[-1] = "bad"

        def reader_frame_count():
            return sum(isinstance(obj, FrameType) and obj.f_code is rg.read_ascii_raw.__code__
                       for obj in gc.get_objects())

        if gc.isenabled():
            gc.disable()
            self.addCleanup(gc.enable)
        before = reader_frame_count()
        # Handle the exception like the collector. assertRaises clears traceback frames.
        try:
            self.read(head + " ".join(toks))
        except ValueError as exc:
            self.assertEqual(str(exc), "could not convert string to float: 'bad'")
        else:
            self.fail("reader accepted a bad final value")
        self.assertEqual(reader_frame_count(), before)

    def test_the_token_count_is_checked_before_any_value(self):
        """A body that is both truncated and carries a value that is not a number is refused as
        the truncated one: the count comes first, as it did when the whole body was tokenized
        before the first value was converted."""
        head, toks = self.parts(1)
        toks[9] = "x"
        with self.assertRaises(ValueError) as cm:
            self.read(head + " ".join(toks[:-1]))
        self.assertEqual(str(cm.exception), "malformed rawfile: %d tokens for 6 variables" % (len(toks) - 1))

    def test_a_rawfile_without_variables_is_malformed(self):
        """No `Variables:` header names a column, so nothing is a point, whatever follows."""
        for label, text in (("empty", ""), ("header only", "Title: synthetic\nFlags: real\n"),
                            ("unnamed values", "Title: synthetic\nValues:\n0\t1.0\n1\t2.0\n")):
            with self.subTest(rawfile=label):
                with self.assertRaises(ValueError) as cm:
                    self.read(text)
                body = text.partition("\nValues:\n")[2]
                count = len(body.split())
                self.assertEqual(str(cm.exception), "malformed rawfile: %d tokens for 0 variables" % count)

    def test_a_rawfile_with_no_points_holds_empty_columns(self):
        """Every vector is named and `Values:` is followed by nothing: no point and no refusal."""
        head, _ = self.parts()
        self.assertEqual(self.read(head), {n: [] for n in NAMES})


class ClockFromCrossingsTest(unittest.TestCase):
    """The one crossings-to-clock step, shared by rawgrade.grade and the collectors."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path_for_grade = os.path.join(self.tmp.name, "waveform.raw")

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def xs(n, period=T, t0=0.0):
        return [t0 + k * period for k in range(n)]

    def test_known_clock(self):
        clk = rg.clock_from_crossings(self.xs(101, t0=3e-6))
        self.assertAlmostEqual(clk["f_hz"], F, delta=1.0)
        self.assertAlmostEqual(clk["t_clk0_s"], 3e-6)
        self.assertEqual(clk["crossings"], 101)
        self.assertIsNone(clk["reason"])

    def test_41_crossings_is_the_boundary(self):
        # exactly the minimum grades ...
        clk = rg.clock_from_crossings(self.xs(41))
        self.assertIsNotNone(clk["f_hz"])
        self.assertAlmostEqual(clk["f_hz"], F, delta=1.0)
        # ... one fewer carries no value, and says why
        clk = rg.clock_from_crossings(self.xs(40))
        self.assertIsNone(clk["f_hz"])
        self.assertIsNone(clk["t_clk0_s"])
        self.assertEqual(clk["crossings"], 40)
        self.assertEqual(clk["reason"], "fewer than 41 switching cycles in the saved tail (40)")

    def test_default_minimum_is_the_module_constant(self):
        self.assertEqual(rg.MIN_CLOCK_CROSSINGS, 41)

    def test_current_limit_minimum_of_3(self):
        # the current-limit bench reads f_sw on a short hold, so it passes its own minimum
        self.assertIsNone(rg.clock_from_crossings(self.xs(2), min_crossings=3)["f_hz"])
        clk = rg.clock_from_crossings(self.xs(3), min_crossings=3)
        self.assertAlmostEqual(clk["f_hz"], F, delta=1.0)
        self.assertEqual(clk["reason"], None)
        self.assertEqual(rg.clock_from_crossings([], min_crossings=3)["crossings"], 0)

    def test_reason_names_the_minimum_it_used(self):
        self.assertEqual(rg.clock_from_crossings([1.0], min_crossings=3)["reason"],
                         "fewer than 3 switching cycles in the saved tail (1)")

    def test_grade_reports_the_shared_reason(self):
        write_raw(self.path_for_grade, 30)
        r = rg.grade(self.path_for_grade, VIN, ILOAD, step_max=T / 100 * 1.001)
        self.assertFalse(r["graded"])
        self.assertTrue(r["reason"].startswith("fewer than 41 switching cycles in the saved tail"))


class SwRisingCrossingsTest(unittest.TestCase):
    """The guarded switch-node detector behind every bench clock is the one the
    R7 grade reads, so ringing and window end points agree between the two."""

    def test_ringing_re_crossings_are_not_edges(self):
        t, v = ringing_square(50)
        xs = rg.sw_rising_crossings(t, v, VIN)
        # exact: the inline interpolation the clock was read with before the detector was shared
        self.assertEqual(xs, [t[5 * k] + (2.5 - 0.2) / (5.0 - 0.2) * (t[5 * k + 1] - t[5 * k]) for k in range(50)])
        self.assertEqual(len(bm.crossings(t, v, VIN / 2)), 100)  # unguarded, the ring doubles the count
        clk = rg.clock_from_crossings(xs)
        self.assertEqual(clk["crossings"], 50)
        self.assertAlmostEqual(clk["f_hz"], F, delta=1.0)

    def test_r7_agrees_on_the_same_window(self):
        t, v = ringing_square(60)
        xs = rg.sw_rising_crossings(t, v, VIN)
        windows = [(xs[3], xs[17]),  # bounded by exact crossings: both end points count
                   (xs[0], xs[59]),  # the whole trace
                   (11 * T + 0.1 * T, 13 * T + 0.2 * T),  # first edge armed by a sample before t0
                   (xs[20], xs[20])]  # a single crossing: no cycle, no value
        for t0, t1 in windows:
            in_win = [x for x in xs if t0 <= x <= t1]
            r = bm.switching_frequency(t, v, VIN, t0, t1, min_cycles=1)
            self.assertEqual(r["cycles"], max(len(in_win) - 1, 0), (t0, t1))
            self.assertEqual(r["available"], len(in_win) >= 2, (t0, t1))
            if r["available"]:
                self.assertEqual(r["hz"], (len(in_win) - 1) / (in_win[-1] - in_win[0]))

    def test_collectors_minimum_is_unchanged(self):
        # soft-start, load-step and current-limit call this entry point with three arguments
        t, v = ringing_square(5)
        self.assertEqual(len(rg.sw_rising_crossings(t, v, VIN)), 5)

if __name__ == "__main__":
    unittest.main()
