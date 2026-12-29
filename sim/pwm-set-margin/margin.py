"""Edge timing and duty for one constant-VC oscillator/comparator transient."""
import sys
from bisect import bisect_left
from itertools import pairwise
from math import isfinite
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from buckmeas import crossings

SIGNALS = ["v(clk)", "v(xpwm.rst)", "v(xpwm.q)", "v(pwm)", "v(ramp)"]
START_US, STOP_US = 8, 12


def between(events, left, right):
    return [t for t in events if left <= t < right]


def grade(columns, vdd):
    t = columns["time"]
    if not t or any(not isfinite(x) for col in columns.values() for x in col):
        raise ValueError("empty or non-finite waveform")
    if any(b <= a for a, b in pairwise(t)) or t[-1] < STOP_US * 1e-6 - 1e-12:
        raise ValueError("nonmonotonic or truncated time axis")
    level = vdd / 2
    clk, rst, q, pwm, ramp = (columns[name] for name in SIGNALS)
    rises = [r for r in crossings(t, clk, level) if r >= START_US * 1e-6]
    if len(rises) < 5:
        raise ValueError("fewer than three complete clock cycles with a preceding rise")
    falls = crossings(t, clk, level, rising=False)
    releases = crossings(t, rst, level, rising=False)
    assertions = crossings(t, rst, level)
    q_rises = crossings(t, q, level)
    pwm_rises = crossings(t, pwm, level)
    pwm_falls = crossings(t, pwm, level, rising=False)
    high_intervals = list(zip(([t[0]] if pwm[0] >= level else []) + pwm_rises,
                              pwm_falls + ([t[-1]] if pwm[-1] >= level else [])))

    edges = []
    for previous, rise, end in zip(rises, rises[1:], rises[2:]):
        fall, = between(falls, rise, end)
        # Associate transitions with the nearest clock rise. This includes a slightly
        # early release and a late release without borrowing one from the next pulse.
        left, right = (previous + rise) / 2, (rise + end) / 2
        clears = between(releases, left, right)
        qs = between(q_rises, left, right)
        pwms = between(pwm_rises, left, right)
        if len(clears) > 1:
            state = "multiple_releases"
        elif clears:
            if clears[0] >= fall:
                state = "late"
            elif clears[0] >= rise:
                state = "in_pulse"
            elif between(assertions, clears[0], rise):
                state = "reasserted_before_clk"
            else:
                state = "early"
        elif between(assertions, left, right):
            state = "asserted_without_release"
        else:
            # With no transition in this window, its midpoint has the held state.
            state = "held_asserted" if rst[bisect_left(t, rise)] >= level else "held_released"
        high_s = sum(max(0, min(b, end) - max(a, rise)) for a, b in high_intervals)
        edge = {"clk_rise_us": rise * 1e6, "clk_high_ns": (fall - rise) * 1e9, "period_ns": (end - rise) * 1e9,
                "release": state, "release_delay_ns": (clears[0] - rise) * 1e9 if len(clears) == 1 else None,
                "margin_ns": (fall - clears[0]) * 1e9 if len(clears) == 1 else None,
                "q_set": bool(qs), "pwm_set": bool(pwms), "duty": high_s / (end - rise),
                "verdict": "pass" if state in ("early", "in_pulse") and len(qs) == len(pwms) == 1 else "miss"}
        if max(len(clears), len(qs), len(pwms)) > 1:
            edge["transition_counts"] = {"rst_release": len(clears), "q_rise": len(qs), "pwm_rise": len(pwms)}
        edges.append(edge)
    all_set = all(e["q_set"] and e["pwm_set"] for e in edges)
    margins = [e["margin_ns"] for e in edges if e["margin_ns"] is not None]
    return {"edges": edges, "ramp_min_v": min(ramp), "ramp_max_v": max(ramp),
            "all_set": all_set, "min_margin_ns": min(margins, default=None),
            "verdict": "pass" if all(e["verdict"] == "pass" for e in edges) else "miss"}
