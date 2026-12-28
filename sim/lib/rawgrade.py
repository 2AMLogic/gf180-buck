"""rawgrade: grade one klt-sim switching-converter corner with sim/lib/buckmeas.py.

Input: the corner's ngspice ASCII `waveform.raw` (vectors v(out) i(lind) v(sw_d)
v(vsrc) i(vsrc), saved only from the request's .tran tstart on). The bench's
oscillator free-runs, so the cycle boundaries buckmeas needs are taken from the
run itself: rising crossings of Vin/2 on V(sw) (the R7 definition) give the
period and the clock phase over the whole saved tail; buckmeas then grades whole
cycles of that period. Pin is taken at the board-side source: -v(vsrc)*i(vsrc).
Two entry points, one grader: `grade_columns` takes the columns `read_ascii_raw`
already returned, for a collector that parsed the file for its own vectors;
`grade(raw_path, ...)` reads the file and hands the columns to it.
Stdlib only.
"""
import os
import sys
from itertools import islice

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buckmeas  # noqa: E402

NEEDED = ("time", "i(lind)", "v(out)", "v(sw_d)", "v(vsrc)", "i(vsrc)")
MIN_CLOCK_CROSSINGS = 41  # a graded tail carries at least 40 whole switching cycles
# Issue #410: written into every new record that reports a frequency at the closed-loop bench settings
CLOCK_BIAS_NOTE = ("frequency bias (issue #410, sim/clk-step; one unit: typical, 27 C, 5 V): at the bench settings (2.5 ns max "
                   "step, default tolerances, gmin=1e-13) the oscillator CLK inside the closed-loop circuit reads HIGH, by 2.5 % "
                   "against a converged reference (100 us, before the power stage switches) and by 2.1 % against the two finer "
                   "600 us runs that finished (not converged references). No converged V(sw) comparison exists and no other "
                   "corner was run, so no correction is applied and no error bound is claimed")


def _header_names(fh):
    """Variable names (lower case, file order) from the open rawfile's header, leaving `fh` at the
    first line after `Values:`. That line ends the header unless it is the file's first line."""
    names = []
    in_vars = False
    first = True
    for line in fh:
        if line == "Values:\n" and not first:
            return names
        first = False
        for piece in line.splitlines():
            if piece.startswith("Variables:"):
                in_vars = True
                continue
            if in_vars and piece.strip():
                names.append(piece.split()[1].lower())
    return names


def _tokens(fh, lines=1024):
    """Whitespace tokens of the rest of `fh`, in order: `lines` lines are split at a time, so the
    tokens of a bounded stretch of the body are alive at once, never the whole body."""
    for chunk in iter(lambda: "".join(islice(fh, lines)), ""):
        yield from chunk.split()


def read_ascii_raw(path, needed=NEEDED):
    """ngspice ASCII rawfile (real, one plot) -> {name: [floats]}. `needed` lists the vectors that must be present.

    Streamed: the header is read line by line and each point's tokens are taken from the body's
    token stream and released as the point is converted, so only the columns are held, never the
    file's text or all of its tokens."""
    with open(path) as fh:
        names = _header_names(fh)
        if not names:  # no column is named, so no token can be a value: count the body and refuse it
            raise ValueError("malformed rawfile: %d tokens for 0 variables" % sum(len(line.split()) for line in fh))
        cols = {name: [] for name in names}
        n = len(names) + 1  # tokens per point: its index, then one value per variable
        count = 0  # body tokens read
        conversion_error = None
        toks = _tokens(fh)
        for point in iter(lambda: list(islice(toks, n)), []):
            count += len(point)
            if len(point) < n:
                break
            if conversion_error is None:
                try:
                    for name, tok in zip(names, point[1:]):
                        cols[name].append(float(tok))
                except ValueError as exc:
                    # Keep the diagnostic without retaining this frame via the traceback.
                    conversion_error = str(exc)
    if count % n:
        raise ValueError("malformed rawfile: %d tokens for %d variables" % (count, len(names)))
    if conversion_error is not None:
        raise ValueError(conversion_error)
    missing = [v for v in needed if v not in cols]
    if missing:
        raise ValueError("rawfile lacks vectors %s" % missing)
    return cols


def sw_rising_crossings(t, vsw, vin):
    """Rising crossings of vin/2 on V(sw), Schmitt-guarded: buckmeas's one
    switch-node detector, kept here as the entry point every collector calls."""
    return buckmeas.sw_rising_crossings(t, vsw, vin)


def clock_from_crossings(xs, min_crossings=MIN_CLOCK_CROSSINGS):
    """Rising V(sw) crossings -> the free-running clock of the saved tail.

    The bench oscillator free-runs, so period and phase are taken from the run itself:
    `f_hz` is the mean rate over the whole span and `t_clk0_s` is the first crossing.
    Fewer than `min_crossings` crossings is not a clock: `f_hz` and `t_clk0_s` come back
    None with `reason` saying so, and the caller gives the unit no value. One
    implementation for every bench that reads a clock off V(sw).
    """
    n = len(xs)
    if n < min_crossings:
        return {"crossings": n, "f_hz": None, "t_clk0_s": None,
                "reason": "fewer than %d switching cycles in the saved tail (%d)" % (min_crossings, n)}
    return {"crossings": n, "f_hz": (n - 1) / (xs[-1] - xs[0]), "t_clk0_s": xs[0], "reason": None}


def grade_columns(c, vin, iload, step_max):
    """Grade the columns of one corner: `c` is what `read_ascii_raw` returned for its rawfile
    (every NEEDED vector present), so a caller that already parsed the file for its own vectors
    hands the columns on instead of paying a second parse."""
    t = c["time"]
    xs = sw_rising_crossings(t, c["v(sw_d)"], vin)
    clk = clock_from_crossings(xs)
    if clk["f_hz"] is None:
        return {"graded": False, "reason": clk["reason"]}
    f_sw = clk["f_hz"]
    pin = [-v * i for v, i in zip(c["v(vsrc)"], c["i(vsrc)"])]
    res = buckmeas.analyze_columns(t, c["v(out)"], c["i(lind)"], c["v(sw_d)"], pin, f_sw=f_sw,
                                   vin=vin, tier_params={"i_load": iload}, step_max=step_max,
                                   t_clk0=xs[0])
    res["clock"] = {"source": "rising crossings of Vin/2 on V(sw) over the whole saved tail",
                    "f_hz": f_sw, "t_clk0_s": xs[0], "crossings": len(xs)}
    # R6 evidence: forced PWM means a rising SW edge every period (no skipped pulse, no burst
    # gap) and, at light load, inductor current that goes negative. Over the whole saved tail.
    gaps = sorted(b - a for a, b in zip(xs, xs[1:]))
    median = gaps[len(gaps) // 2]
    res["pwm_regularity"] = {
        "crossings": len(xs), "median_period_s": median, "max_period_s": gaps[-1],
        "min_period_s": gaps[0], "max_over_median": gaps[-1] / median,
        "il_min_a": min(c["i(lind)"]), "il_max_a": max(c["i(lind)"]),
        "window_s": [t[0], t[-1]]}
    res["graded"] = True
    return res


def grade(raw_path, vin, iload, step_max):
    """Path-based entry point: read the rawfile once, then grade its columns."""
    return grade_columns(read_ascii_raw(raw_path), vin, iload, step_max)
