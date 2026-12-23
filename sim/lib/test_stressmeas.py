"""Unit tests for stressmeas on synthetic waveforms with known answers.

Run: python3 -m unittest discover sim/lib
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stressmeas as sm  # noqa: E402

VIN = 5.0
PER = 500e-9
DT = 50e-12   # 50 ps synthetic step: inside the 100 ps edge window rule


def ramp(t, t0, dur, a, b):
    if t <= t0:
        return a
    if t >= t0 + dur:
        return b
    return a + (b - a) * (t - t0) / dur


def wave(td_ls_hs=3e-9, td_hs_ls=3e-9, n=4, dt=DT, edge=1e-9, sw_peak=None, sw_trough=None):
    """HS on for 180 ns of each 500 ns period. gh is the PMOS gate (low = on), gl the NMOS gate (high = on).
    Dead times are set at the 0.5*level thresholds' crossings by construction of the ramps."""
    t = [k * dt for k in range(int(n * PER / dt) + 1)]
    gh, gl, sw = [], [], []
    for x in t:
        p = x % PER
        base = x - p
        # HS: gate falls VIN -> 0 (turns on) at t_hs_on, rises at t_hs_off; LS gate high otherwise.
        t_ls_off = base + 20e-9
        t_hs_on = t_ls_off + td_ls_hs
        t_hs_off = base + 200e-9
        t_ls_on = t_hs_off + td_hs_ls
        ghv = ramp(x, t_hs_on, edge, VIN, 0.0) if x < t_hs_off else ramp(x, t_hs_off, edge, 0.0, VIN)
        glv = (ramp(x, t_ls_off, edge, 3.3, 0.0) if x < t_ls_on - 1e-12 and x >= t_ls_off else
               (ramp(x, t_ls_on, edge, 0.0, 3.3) if x >= t_ls_on else 3.3))
        if x >= base + 200e-9 + td_hs_ls + edge or x < t_ls_off:
            glv = 3.3
        gh.append(ghv)
        gl.append(glv)
        sw.append(VIN if ghv < 2.5 else 0.0)
    if sw_peak is not None:
        sw[len(sw) // 2] = sw_peak
    if sw_trough is not None:
        sw[len(sw) // 3] = sw_trough
    return t, sw, gh, gl


class StressTest(unittest.TestCase):
    def test_peaks_and_limits(self):
        t, sw, gh, gl = wave(sw_peak=6.3, sw_trough=-0.9)
        vin, gnd = [VIN] * len(t), [0.0] * len(t)
        p = sm.stress_peaks(t, vin, sw, gnd, gh, gl)
        self.assertAlmostEqual(p["sw_min_v"], -0.9)
        self.assertAlmostEqual(p["sw_max_v"], 6.3)
        sw_ok, term_ok = sm.r2_verdict(p)
        self.assertFalse(sw_ok)
        self.assertFalse(term_ok)       # SW at 6.3 V is 6.3 V across the LS drain-source

    def test_inside_limits(self):
        t, sw, gh, gl = wave()
        p = sm.stress_peaks(t, [VIN] * len(t), sw, [0.0] * len(t), gh, gl)
        self.assertEqual(sm.r2_verdict(p), (True, True))
        self.assertLessEqual(p["terminal_max"]["abs_v"], 6.0)

    def test_ground_bounce_counts_against_the_die_ground(self):
        t, sw, gh, gl = wave()
        gnd = [0.3] * len(t)             # die ground 0.3 V above the pin; SW sits at 0 V on the pin
        p = sm.stress_peaks(t, [VIN] * len(t), sw, gnd, gh, gl)
        self.assertAlmostEqual(p["sw_min_vs_gnd_v"], -0.3)
        self.assertAlmostEqual(p["sw_min_v"], -0.3)

    def test_boundary_is_not_relaxed(self):
        self.assertEqual(sm.r2_verdict({"sw_min_v": -0.7, "sw_max_v": 6.0, "terminal_max": {"abs_v": 6.0}}), (True, True))
        self.assertEqual(sm.r2_verdict({"sw_min_v": -0.7001, "sw_max_v": 6.0001, "terminal_max": {"abs_v": 6.0}}), (False, False))

    def test_sw_min_takes_the_earliest_of_tied_samples(self):
        t = [1e-9, 2e-9, 3e-9, 4e-9]
        vin, gh, gl = [5.0] * 4, [5.0] * 4, [0.0] * 4
        p = sm.stress_peaks(t, vin, [0.0, 1.0, -0.5, 1.0], [0.5, 0.0, 0.0, 0.0], gh, gl)
        self.assertEqual((p["sw_min_die_abs_v"], p["sw_min_vs_gnd_v"], p["sw_min_v"]), (-0.5, -0.5, -0.5))
        self.assertEqual(p["sw_min_t_s"], 1e-9)
        p = sm.stress_peaks(t, vin, [0.0, -0.5, 0.0, 1.0], [0.0, -0.25, 0.5, 0.0], gh, gl)
        self.assertEqual((p["sw_min_die_abs_v"], p["sw_min_vs_gnd_v"], p["sw_min_v"]), (-0.5, -0.5, -0.5))
        self.assertEqual(p["sw_min_t_s"], 2e-9)
        p = sm.stress_peaks(t, vin, [0.0, -0.5, -0.5, 0.0], [0.0] * 4, gh, gl)
        self.assertEqual(p["sw_min_t_s"], 2e-9)
        p = sm.stress_peaks(t, vin, [0.0, 0.25, 0.0, 0.25], [0.0, 0.75, 0.0, 0.75], gh, gl)
        self.assertEqual((p["sw_min_die_abs_v"], p["sw_min_vs_gnd_v"], p["sw_min_v"]), (0.0, -0.5, -0.5))
        self.assertEqual(p["sw_min_t_s"], 2e-9)

    def test_nan_ground_sample_keeps_the_per_sample_trough_time(self):
        t = [0.0, 100e-12, 200e-12]
        vin, gh, gl = [5.0] * 3, [5.0] * 3, [0.0] * 3
        p = sm.stress_peaks(t, vin, [1.0, -0.8, 2.0], [float("nan"), 0.0, 0.0], gh, gl)
        self.assertEqual(p["sw_min_v"], -0.8)
        self.assertEqual(p["sw_min_t_s"], 100e-12)    # not sample 0, where SW is +1.0 V

    def test_terminal_max_takes_the_earliest_of_equal_magnitudes(self):
        t, zero = [1e-9, 2e-9, 3e-9, 4e-9], [0.0] * 4
        p = sm.stress_peaks(t, zero, [0.0, 6.0, 0.0, -6.0], zero, zero, zero)
        self.assertEqual(p["terminal_max"], {"terminal": "hs_vds", "abs_v": 6.0, "signed_v": 6.0, "t_s": 2e-9})
        self.assertEqual(p["per_terminal_max_abs_v"], {"hs_vgs": 0.0, "hs_vds": 6.0, "hs_vgd": 6.0,
                                                       "ls_vgs": 0.0, "ls_vds": 6.0, "ls_vgd": 6.0})
        p = sm.stress_peaks(t, zero, [0.0, -6.0, 0.0, 6.0], zero, zero, zero)
        self.assertEqual(p["terminal_max"], {"terminal": "hs_vds", "abs_v": 6.0, "signed_v": -6.0, "t_s": 2e-9})
        self.assertEqual((p["sw_min_v"], p["sw_max_v"]), (-6.0, 6.0))


class DeadTimeTest(unittest.TestCase):
    def run_dt(self, ls_hs, hs_ls, vthn=0.686, vthp=0.889):
        t, _, gh, gl = wave(ls_hs, hs_ls)
        return sm.dead_time(t, [VIN] * len(t), [0.0] * len(t), gh, gl, vthn, vthp, PER, 4 * PER)

    def test_known_dead_times(self):
        r = self.run_dt(3e-9, 4e-9)
        self.assertEqual(r["overlap_s"], 0.0)
        self.assertGreaterEqual(min(r["n_pairs"]), 2)
        # the thresholds are crossed part-way up the 1 ns edges, so the measured value is the commanded
        # delay plus the difference of the two threshold-crossing offsets (within one edge)
        self.assertAlmostEqual(r["min_s"], 3e-9, delta=1e-9)
        self.assertAlmostEqual(r["max_s"], 4e-9, delta=1e-9)

    def test_overlap_is_reported(self):
        r = self.run_dt(-3e-9, 3e-9)     # HS turns on 3 ns before LS has turned off
        self.assertGreater(r["overlap_s"], 1e-9)

    def test_overlap_interval_boundaries(self):
        dt = 100e-12
        for name, vgs, vsg, expected in (
            ("coincident crossings", [2, 0], [0, 2], 0.0),
            ("positive gap", [1.5, 0], [0, 1.5], 0.0),
            ("at threshold throughout", [1, 1], [2, 2], 0.0),
            ("handoff starts and ends at threshold", [2, 1], [1, 2], dt),
            ("overlap at start", [2, 0], [2, 2], dt),
            ("overlap at end", [0, 2], [2, 2], dt),
            ("overlap at both ends", [2, 2], [2, 2], dt),
        ):
            with self.subTest(name=name):
                r = sm.dead_time([0, dt], [VIN, VIN], [0, 0], [VIN - v for v in vsg], vgs,
                                 1.0, 1.0, 0, dt)
                self.assertEqual(r["overlap_s"], expected)

    def test_threshold_moves_the_answer(self):
        lo = self.run_dt(3e-9, 3e-9, vthn=0.3, vthp=0.3)
        hi = self.run_dt(3e-9, 3e-9, vthn=2.0, vthp=2.0)
        self.assertNotEqual(round(lo["min_s"], 12), round(hi["min_s"], 12))

    def run_window(self, t, vn, vp, t0, t1):
        vth = 1.65
        return sm.dead_time(t, list(vp), [0.0] * len(t), [0.0] * len(t), list(vn), vth, vth, t0, t1)

    def test_window_edges_land_on_samples(self):
        t = [k * 1e-9 for k in range(9)]
        vn = [3.3, 3.3] + [0.0] * 7
        vp = [0.0, 0.0, 0.0, 0.0, 3.3, 3.3, 3.3, 3.3, 3.3]
        full = self.run_window(t, vn, vp, t[0], t[-1])
        self.assertEqual(len(full["td_ls_off_to_hs_on_s"]), 1)
        self.assertAlmostEqual(full["td_ls_off_to_hs_on_s"][0], 2e-9, delta=1e-18)
        self.assertEqual(full["n_pairs"], [1, 0])
        self.assertEqual((full["min_s"], full["max_s"]), (full["td_ls_off_to_hs_on_s"][0],) * 2)
        self.assertEqual(full["overlap_s"], 0.0)
        for t0, t1 in ((t[1], t[-1]), (t[0], t[4]), (t[1], t[4])):
            self.assertEqual(self.run_window(t, vn, vp, t0, t1), full)
        self.assertEqual(self.run_window(t, vn, vp, t[2], t[-1])["n_pairs"], [0, 0])
        self.assertEqual(self.run_window(t, vn, vp, t[0], t[3])["n_pairs"], [0, 0])

    def test_window_edges_land_on_duplicate_timestamps(self):
        t = [0.0, 1e-9, 1e-9, 2e-9, 3e-9, 4e-9, 4e-9, 5e-9]
        vn = [3.3, 3.3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        vp = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 3.3, 3.3]
        r = self.run_window(t, vn, vp, 1e-9, 4e-9)
        self.assertEqual(r["n_pairs"], [1, 0])
        self.assertAlmostEqual(r["td_ls_off_to_hs_on_s"][0], 3e-9, delta=1e-18)
        self.assertEqual(r["overlap_s"], 0.0)

    def test_empty_inverted_and_single_point_windows(self):
        t = [0.0, 1e-9, 1e-9, 2e-9, 3e-9, 4e-9, 4e-9, 5e-9]
        vn = [3.3, 3.3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        vp = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 3.3, 3.3]
        empty = {"td_ls_off_to_hs_on_s": [], "td_hs_off_to_ls_on_s": [], "n_pairs": [0, 0],
                 "min_s": None, "max_s": None, "overlap_s": 0.0}
        for t0, t1 in ((4e-9, 1e-9), (2.5e-9, 2.7e-9), (2e-9, 2e-9), (1e-9, 1e-9), (6e-9, 9e-9)):
            self.assertEqual(self.run_window(t, vn, vp, t0, t1), empty)

    def test_nan_bounds_give_an_empty_window(self):
        t = [0.0, 100e-12, 200e-12]
        hi = [3.3] * 3                     # both devices above threshold throughout
        empty = {"td_ls_off_to_hs_on_s": [], "td_hs_off_to_ls_on_s": [], "n_pairs": [0, 0],
                 "min_s": None, "max_s": None, "overlap_s": 0.0}
        nan = float("nan")
        for t0, t1 in ((nan, 200e-12), (0.0, nan), (nan, nan)):
            self.assertEqual(self.run_window(t, hi, hi, t0, t1), empty)
        self.assertAlmostEqual(self.run_window(t, hi, hi, 0.0, 200e-12)["overlap_s"], 2e-10, delta=1e-21)

    def test_overlap_counts_each_interval_with_an_overlapped_end(self):
        t = [0.0, 1e-9, 2e-9, 3e-9, 4e-9]
        vn = [0.0, 3.3, 3.3, 0.0, 0.0]
        vp = [3.3, 3.3, 0.0, 0.0, 0.0]
        r = self.run_window(t, vn, vp, t[0], t[-1])
        self.assertAlmostEqual(r["overlap_s"], 2e-9, delta=1e-18)
        r = self.run_window(t, vn, vp, t[3], t[-1])
        self.assertEqual(r["overlap_s"], 0.0)


class EdgeResolutionTest(unittest.TestCase):
    def test_fine_step_passes_and_coarse_fails(self):
        t, sw, gh, gl = wave(dt=50e-12)
        ok = sm.edge_resolution(t, sw, VIN, gh, gl)
        self.assertTrue(ok["ok"])
        self.assertLessEqual(ok["max_step_s"], 100e-12 + 1e-15)
        t2, sw2, gh2, gl2 = wave(dt=250e-12)
        bad = sm.edge_resolution(t2, sw2, VIN, gh2, gl2)
        self.assertFalse(bad["ok"])
        self.assertGreater(bad["max_step_s"], 100e-12)

    def test_no_edge_is_not_resolved(self):
        t = [k * 50e-12 for k in range(1000)]
        flat = [0.0] * len(t)
        r = sm.edge_resolution(t, flat, VIN, [VIN] * len(t), flat)
        self.assertFalse(r["ok"])
        self.assertIsNone(r["max_step_s"])


if __name__ == "__main__":
    unittest.main()
