"""Synthetic threshold crossings exercise the cases a typical passing pulse cannot."""
import importlib.util
import unittest
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "pwm-set-margin"
spec = importlib.util.spec_from_file_location("pwm_margin_runner", BENCH / "run.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
margin = runner.margin


def trace(release, q_high, pwm_high):
    # 500 ns period, 10 ns clock, sampled each ns. All threshold crossings
    # use the same interpolation, including the negative and zero margins.
    ticks = range(4001)
    t = [(8000 + n) * 1e-9 for n in ticks]
    phase = [(n - 50) % 500 for n in ticks]

    def signal(f):
        return [3.3 if f(p) else 0.0 for p in phase]

    return dict(zip(["time", *margin.SIGNALS], [t, signal(lambda p: p < 10),
                    signal(release), signal(q_high), signal(pwm_high), [1.5] * len(t)]))


def low(_):
    return False


def high(_):
    return True


class Margin(unittest.TestCase):
    def test_width_delay_and_duty_come_from_interpolated_crossings(self):
        def pulse(p):
            return 8 <= p < 208
        u = margin.grade(trace(lambda p: p < 7 or p >= 205, pulse, pulse), 3.3)
        self.assertEqual("pass", u["verdict"])
        for edge in u["edges"]:
            self.assertAlmostEqual(edge["clk_high_ns"], 10)
            self.assertAlmostEqual(edge["release_delay_ns"], 7)
            self.assertAlmostEqual(edge["margin_ns"], 3)
            self.assertAlmostEqual(edge["duty"], 0.4)
            self.assertTrue(edge["q_set"] and edge["pwm_set"])

    def test_late_release_is_signed_and_positive_margin_does_not_prove_set(self):
        for delay, expected in [(13, "late"), (7, "in_pulse")]:
            u = margin.grade(trace(lambda p, delay=delay: p < delay or p >= 205, low, low), 3.3)
            self.assertAlmostEqual(u["min_margin_ns"], 10 - delay)
            self.assertEqual(u["edges"][0]["release"], expected)
            self.assertFalse(u["all_set"])
            self.assertEqual(u["verdict"], "miss")

    def test_held_reset_and_held_high_pwm_are_not_new_latch_sets(self):
        for reset, output, duty, state in [(high, low, 0, "held_asserted"), (low, high, 1, "held_released")]:
            u = margin.grade(trace(reset, output, output), 3.3)
            self.assertEqual(u["verdict"], "miss")
            self.assertFalse(u["all_set"])
            for e in u["edges"]:
                self.assertEqual(e["release"], state)
                self.assertIsNone(e["release_delay_ns"])
                self.assertIsNone(e["margin_ns"])
                self.assertAlmostEqual(e["duty"], duty)

    def test_early_release_and_q_without_pwm(self):
        u = margin.grade(trace(lambda p: 250 <= p < 496, lambda p: 3 <= p < 249, low), 3.3)
        for e in u["edges"]:
            self.assertEqual(e["release"], "early")
            self.assertAlmostEqual(e["release_delay_ns"], -4)
            self.assertTrue(e["q_set"])
            self.assertFalse(e["pwm_set"])
        self.assertEqual(u["verdict"], "miss")

    def test_one_skipped_pulse_is_kept_in_a_sweep_of_good_edges(self):
        def pulse(p):
            return 8 <= p < 208

        columns = trace(lambda p: p < 7 or p >= 205, pulse, pulse)
        for key in ("v(xpwm.q)", "v(pwm)"):
            columns[key][1550:2050] = [0.0] * 500
        unit = margin.grade(columns, 3.3)
        missed = [e for e in unit["edges"] if e["verdict"] == "miss"]
        self.assertEqual(len(missed), 1)
        self.assertEqual(missed[0]["duty"], 0)
        self.assertFalse(unit["all_set"])
        self.assertEqual(unit["verdict"], "miss")

    def test_coverage_requires_each_corner_relative_vc_including_guards(self):
        p = ("ss", 2.97, 125)
        levels = runner.vc_levels(1.1, 1.9)
        self.assertEqual(levels, [1, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2])
        units = [{"vc_v": v, "all_set": v == 1.5, "verdict": "pass" if v == 1.5 else "miss",
                  "ramp_min_v": 1.1, "ramp_max_v": 1.9} for v in reversed(levels)]
        result = runner.summarize(p, (1.1, 1.9), units)
        self.assertEqual(result["lowest_sampled_vc_all_set_v"], 1.5)
        self.assertAlmostEqual(result["max_vc_spacing_v"], 0.1)
        self.assertEqual(result["verdict"], "miss")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            runner.summarize(p, (1.1, 1.9), units[1:])


if __name__ == "__main__":
    unittest.main()
