# PWM latch set margin

This open-loop bench simulates the clock window available to set the PWM latch
in [decision record 0006](../../spec/decision-records/0006-pwm-set-pulse-vs-comparator-delay.md).
It connects the design's oscillator directly to the comparator's RAMP and CLK
inputs. The trim is `100b`, oscillator and comparator bias currents are ideal
12 µA and 10 µA sources, OCP_TRIP is grounded and PWM drives 20 fF. There is no
power stage or feedback loop.

Run from the checkout on a batch-enabled worker with the inventory's released
`klt` client on PATH.

```sh
python3 -I sim/pwm-set-margin/run.py
```

The 45-corner run uses `klt sim --batch-set` for every stage. It prints the run directory
under `sim/build/pwm-set-margin/`, where it keeps requests, coverage matrices,
reports and waveforms. On success it appends a JSON record under `records/`.
The batch set requests capacity retries, but shards klt reports as never launched may
still stop the run. Continue it with
`--resume sim/build/pwm-set-margin/<run directory>`, which skips requests whose reports
already pass verification and submits the rest.

The single-corner smoke command is `python3 -I sim/pwm-set-margin/run.py --typical-smoke`.
It exercises the same calibration, VC sweep, refinement and shortened pulse using local
`klt sim` at typical / 3.30 V / 27 °C. It checks the local PDK with `sim/env.sh`
and writes a record with scope `typical-smoke`. The batch record has scope `grid`.

## VC and corner selection

1. At each of five process bundles × three temperatures (−40, 27, 125 °C) ×
   three VDD33 rails (2.97, 3.30, 3.63 V), simulate the connected blocks at
   ideal VC = 1.500 V. Read the loaded ramp's minimum and maximum from 8–12 µs.
   The MIM and resistor sections follow spec §0.1.
2. Call those extrema L and H. Run independent transients with a constant ideal
   VC at L + i × (H − L)/8 for i = −1 through 9, rounded to the nearest mV.
   Nine levels span the calibrated ramp, including its two ends. The outer
   levels probe saturation. Each sweep also records the ramp actually reached
   at each VC and checks that the guard levels bracket it.
3. Across all 495 corner/VC combinations, find the smallest **finite** set
   margin. Repeat all 11 VCs at that corner at a 0.10 ns maximum step. Record
   fine minus coarse minimum margin both at the original binding VC and over
   the sweep. If the release disappears at the finer step, its delta is null.
4. At the typical point, take the lowest sampled VC whose reference pulses
   all pass. Run a test copy in which the oscillator still drives RAMP, but a
   delayed CLK replica terminates the comparator's clock pulse after 2 ns.
   The longest control pulse must be shorter than the shortest reference pulse
   and at least one observed Q set must disappear.

## Reading an edge

All simulations run for 12 µs with a 0.25 ns maximum step except the refinement.
The oscillator reset needs tight tolerances (`reltol=1e-5 vntol=1e-8
abstol=1e-14 chgtol=1e-16`). Discard the first 8 µs for startup. Within the
saved tail, grade every CLK rise with both a preceding and a following rise.
Each record gives the cycle periods so the reader can check period variation.
At least three complete cycles are required. These are pre-layout simulations
with ideal bias and supply.

Use linearly interpolated half-VDD33 crossings. Associate each RST release and
each rising Q or PWM transition with the nearest CLK rise, between the midpoints
to the preceding and following rises. `clk_high_ns` runs from rise to fall.
`release_delay_ns` is RST fall minus CLK rise, and `margin_ns` is CLK fall
minus RST fall. An early release has negative delay. A release after the pulse
has negative margin. A pulse with no release has null delay and margin and an
explicit reset state. Multiple candidate transitions are counted and mark the
edge as a miss. A signed margin requires a unique reset release.

`q_set` and `pwm_set` report fresh transitions independently. A high level
carried over from another edge gives no new set. Duty is the fraction of the
full rise-to-rise period for which PWM is above half-rail, including periods
with zero or full duty. A level passes when every edge sets both signals and
its reset has cleared before CLK falls. A skipped set or absent release
contributes a miss. This rule also covers the below-valley and above-peak
guard levels.

Each corner reports its lowest **sampled** VC with all sets (null if none),
maximum VC spacing in volts, and the number of missed levels. The per-corner
verdict includes the guard levels. Use the per-level results to distinguish
saturation from a missed opportunity inside the ramp. A physical miss is a
simulation result. Missing coverage, a bad waveform or an ineffective control
makes the runner exit with an error. The record includes runner model provenance
beside the repository PDK pin.
