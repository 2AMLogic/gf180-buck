"""Tests for sim/clk-step (issue #410): the generated decks differ from the steady-state bench only in the
.options line and include paths, and the convergence verdict needs every refinement. No simulator needed."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CLK = os.path.join(ROOT, "sim", "clk-step")
sys.path.insert(0, HERE)
from test_recordkit import load_collector  # noqa: E402

collect = load_collector("clk-step")
gen = collect.gen


def circuit(path):
    """Deck lines that are not comments, .options or .include."""
    with open(path) as fh:
        return [ln for ln in fh.read().splitlines() if not ln.startswith(("*", ".options", ".include"))]


class Decks(unittest.TestCase):
    def test_circuit_and_stimulus_are_the_steady_state_bench(self):
        bench = circuit(os.path.join(ROOT, "sim", "steady-state", "bench.spice"))
        for name in gen.OPTIONS:
            self.assertEqual(circuit(os.path.join(CLK, "deck_%s.spice" % name)), bench, name)

    def test_bench_setting_is_the_steady_state_request(self):
        with open(os.path.join(ROOT, "sim", "steady-state", "gen_requests.py")) as fh:
            self.assertIn('TRAN = "2.5n 600u 480u 2.5n"', fh.read())
        self.assertEqual(gen.SETTINGS["bench"], ("bench", "2.5n"))


def units(**f):
    return {"%s_short" % s: {k: {"f_hz": v} for k in ("sw", "clk")} for s, v in f.items()}


class Compare(unittest.TestCase):
    def test_converged_reference_gives_the_bench_error(self):
        c = collect.compare(units(bench=1.91e6, ref=1.80e6, step=1.8001e6, tol=1.8002e6, fine=1.85e6), "short")["sw"]
        self.assertTrue(c["reference_converged"])
        self.assertAlmostEqual(c["bench_error_rel"], 1.91 / 1.80 - 1)

    def test_a_moving_or_missing_refinement_is_not_converged(self):
        for f in (dict(bench=1.9e6, ref=1.8e6, step=1.82e6, tol=1.8e6), dict(bench=1.9e6, ref=1.8e6, step=1.8e6)):
            self.assertFalse(collect.compare(units(**f), "short")["clk"]["reference_converged"])

    def test_no_reference_gives_no_error_figure(self):
        self.assertIsNone(collect.compare(units(bench=1.9e6), "short")["sw"]["bench_error_rel"])


if __name__ == "__main__":
    unittest.main()
