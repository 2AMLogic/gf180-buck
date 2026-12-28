# Standalone oscillator frequency after single-point trim (R7)

This pre-layout simulation drives `osc_ramp` with an ideal 12 µA bias and checks the
free-running `CLK` frequency against the R7 band of 1.7 to 2.3 MHz. Each process corner
stands in for an individual part trimmed at test. Bias-generator spread, mismatch, Monte Carlo
variation, switching noise and extracted parasitics are outside this bench. The closed-loop R7
grade uses the fundamental of V(sw) in the switched converter (#25).

Run on a host with batch-fleet access:

```sh
sim/osc-freq/run.sh
```

| Batch request | Units | Conditions |
|---|---:|---|
| `request_sweep.json` | 40 | All eight trim codes at 27 °C and 3.30 V for each of `typical`, `ff`, `ss`, `fs`, `sf` |
| `build/request_grid.json` | 45 | Each process at its selected code across −40, 27, 125 °C and 2.97, 3.30, 3.63 V |
| `build/request_step.json` | 1 | Typical process at its selected code, 27 °C, 3.30 V, 0.1 ns max step |
| `build/request_neg.json` | 1 | Same typical point, 0.25 ns max step, ramp capacitor enlarged from 45 to 65 µm square in a test copy |

For each process, `collect.py --prepare` selects the code closest to 2.0 MHz at the
calibration point, choosing the lower code on a tie. It checks sweep coverage and requires
a settled frequency for all eight codes before generating the grid and the controls.
The final collector repeats the selection from the sweep and compares it with the bits in
each grid result. Each of the four reports is checked against its corner matrix.

The supply axis is the 3.3 V control rail (decision record 0003). MIM and resistor
sections follow spec §0.1 (skewed for `ff` / `ss`, typical for `fs` / `sf`). The
record also carries ramp high and low levels and `CLK` pulse width for each graded unit.

## Run length, step, steady state

- `.tran` 130 us, max step 0.25 ns (under §0.4's T/200).
- Frequency over 100 cycles, `CLK` rise 30 to rise 130; the first 29 rises are startup.
- Steady: the two consecutive 50-cycle windows agree within 0.1 %. A unit that does not is ungraded.
- `.options reltol=1e-5 vntol=1e-8 abstol=1e-14 chgtol=1e-16`. These are needed: the reset edge sets the
  period, and local single-unit probes at the typical point, code `101b`, read 1.89 MHz at 1 ns, 1.83 MHz
  at 0.25 ns and 1.817 MHz at 0.05 ns with `reltol=1e-3`, against 1.8165 MHz at 0.25 and 0.1 ns with the
  tight set. The 1.93 MHz in `design/README.md`'s smoke table (1 ns, default tolerances) is high for this
  reason.
- `CLK` threshold: 0.5 x `VDD33`, for the frequency and the pulse width.

## Models

The fleet revision used for the baseline was `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`.
The simulation pin in `sim/pdk.json` is `c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
Each record carries both revisions and model-file hashes. Decision record 0012 §3.1 compares
their parameters. At the typical calibration point, code `101b` gave 1.81652 MHz with
both sets of models.

## Records

The [single-code baseline](records/20261228T205906Z-642f9944d5c1.json) used `100b` across
the grid. It recorded 32 passes, 13 misses and zero ungraded units. Six misses were at
`ff` and seven were at `ss`.

A calibrated record under `records/` contains the eight frequencies and selected code
for each process, the 45 grid observations, missing IDs in `environment.corner_matrix`,
ungraded units, extrema and the standalone verdict. An in-band verdict requires 45 settled
frequencies and valid evidence. A frequency miss on a valid grid is a result and the run
exits 0. An incomplete matrix, a wrong code, disagreement on the step check, or a negative
control that fails to produce a miss makes the collector exit 1.
