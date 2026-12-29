"""Tests for sim/clk-step (issue #410): the generated decks differ from the steady-state bench only in the
.options line and include paths, and the convergence verdict needs every refinement. No simulator needed."""
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CLK = os.path.join(ROOT, "sim", "clk-step")
import importlib.util  # noqa: E402


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(CLK, filename))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# Other benches also have a module called gen_requests: load ours and its collector, then put
# sys.path and sys.modules back so discovery of the other test files is not affected.
_path, _prior = list(sys.path), sys.modules.pop("gen_requests", None)
gen = load("gen_requests", "gen_requests.py")
collect = load("clk_step_collect", "collect.py")
sys.path[:] = _path
del sys.modules["gen_requests"]
if _prior is not None:
    sys.modules["gen_requests"] = _prior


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
