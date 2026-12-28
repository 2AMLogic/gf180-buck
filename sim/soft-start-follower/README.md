# soft-start-follower: the `soft_start` follower at the 1.50 V reference

Block-level characterization for decision record 0008 section 7.2 (issue #362). Simulated,
pre-layout, never measured. It grades no spec row: R4 and R15 still need the integrated bench.

The 1.50 V common mode leaves 170 mV above the error amplifier's 1.20 V input floor at the low
corner *if* the `soft_start` follower's error and drift stay inside a 100 mV allowance. That
allowance was an assumption. This bench simulates the follower across the reference and PVT grid.

## Bench

`bench.spice` is the transistor-level `soft_start` (`design/netlists/soft_start.spice`, unchanged)
standalone. The stimulus is the one of `design/smoke/soft_start.spice`: `IBIAS` 10 uA, the reference
as an ideal step at t = 0, EN at 1 us (0 to the control rail, 10 ns edges; the smoke's fixed 3.3 V
high is the rail at the nominal corner).

**Load.** With `RREF1` / `RREF2` gone the follower drives the amplifier's non-inverting input
directly: a MOS gate, so 2 pF and no DC current, the approximation `design/smoke/vref_div.spice`
already documents. The grid runs that load. The control adds the existing divider (1 Meg per leg)
to reproduce the divider-loaded smoke endpoint.

**Requests** (`gen_requests.py`, deterministic):

| Request | Units | Axes |
|---|---|---|
| `request_grid.json` | 135 | 5 process x control supply {2.97, 3.30, 3.63 V} x {-40, 27, 125} C x reference {1.47, 1.50, 1.53} V, direct drive |
| `request_control.json` | 2 | typical, 3.30 V, 27 C, reference 1.20 V, each smoke load (none; the 1 Meg / 1 Meg divider) |

Run: `sim/soft-start-follower/run.sh` (regenerates the requests, submits both to the batch fleet,
grades the reports). Never run the grid as a local ngspice loop.

## Run length, step, settling

- `.tran 100n 1m`: 1 ms at the smoke's 100 ns max step, default ngspice tolerances. No waveform is
  saved; every number is a `.meas`.
- The settled value is `v(vref_ss)` at 990 us. It counts as settled only when the output is flat --
  peak to peak over 890..990 us, and its move from 690 us to 990 us, both at most 1 mV -- **and** it
  ended within half of the reference (an output that never ramped is flat too). An unsettled unit
  carries no error and enters no margin.
- The signed error is the settled output less the reference. At `Vout` it is multiplied by 1.2
  (1 + `Rtop`/`Rbot` of the proposed 0.2 ratio) and stated as a percentage of 1.80 V.

## What ran (record `records/20261221T210839Z-bf9ff887085f.json`)

Two batch-fleet jobs (`klt-sim-e6c831f07c8e`, `klt-sim-1d2c794614f6`; the 135-unit grid ran in
18 s on one `c7i.4xlarge`, longest unit 0.47 s), runner klt 0.10.0, ngspice-47. 135 of 135 grid
units and 2 of 2 control units reported; the corner matrix is complete for both requests.

**Models are not the pin.** The fleet image runs open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(`sm141064.ngspice` sha256 `f6f4a96e...`), where `sim/pdk.json` pins `c6d73a35f524070e85faff4a6a9eef49553ebc2b`
(`6edba54d...`). The record states both. The pin cannot be met on the batch fleet today (issue
#345); the control below is the check that the difference did not move this block.

### Control at 1.20 V: the published endpoints are reproduced

| Load | This bench, `v(vref_ss)` at 690 us | Published (`design/smoke/records`) | Difference |
|---|---|---|---|
| none (2 pF) | 1.19804 V | 1.19804 V (`soft_start` smoke) | 0.00000 V |
| divider, 1 Meg per leg | 1.18277 V, midpoint 0.591385 V (ratio 0.5000) | 1.18277 V, 0.591385 V (`vref_div` smoke) | 0.00000 V |

Both match to all six printed digits on ngspice-47 and the `f6eeac7` models; the published numbers
came from ngspice-42 and the pinned `c6d73a3` models.

### Grid: settled error at 1.47, 1.50 and 1.53 V

Every unit settled: the largest tail excursion, 690-to-990 us drift and overshoot all read 0 at the
10 uV print resolution. Signed error, output less reference:

| Reference | Error, min .. nominal .. max (mV) | At `Vout` (x 1.2), % of 1.80 V | Most negative corner | Least negative corner |
|---|---|---|---|---|
| 1.47 V | -4.21 .. -3.03 .. -2.21 | -0.281 .. -0.147 | ff, 2.97 V, 125 C | ss, 3.63 V, -40 C |
| **1.50 V** | **-4.33 .. -3.14 .. -2.32** | -0.289 .. **-0.209** .. -0.155 | ff, 2.97 V, 125 C | ss, 3.63 V, -40 C |
| 1.53 V | -4.46 .. -3.26 .. -2.43 | -0.297 .. -0.162 | ff, 2.97 V, 125 C | ss, 3.63 V, -40 C |

"Nominal" is typical, 3.30 V, 27 C. The same two corners bound all three reference values.

At 1.50 V, one axis at a time from the nominal point:

| Axis | Error (mV) |
|---|---|
| Process, 3.30 V, 27 C | ff -3.61, fs -3.56, typical -3.14, sf -2.75, ss -2.69 |
| Temperature, typical, 3.30 V | -40 C -2.78, 27 C -3.14, 125 C -3.74 |
| Control supply, typical, 27 C | 2.97 V -3.19, 3.30 V -3.14, 3.63 V -3.11 |

### Output envelope and the two margins of decision record 0008 section 3

| Quantity | Assumed in record 0008 | Simulated here | Corner |
|---|---|---|---|
| Lowest settled output | 1.370 V (node at -2 % reference less the allowance) | **1.46579 V** | ff, 2.97 V, 125 C, 1.47 V |
| Highest settled output | 1.630 V (node at +2 % reference plus the allowance) | **1.52757 V** | ss, 3.63 V, -40 C, 1.53 V |
| Margin to the 1.20 V floor | +0.170 V | **+0.2658 V** | |
| Margin to `Vout`,min 1.728 V | +0.098 V | **+0.2004 V** | |

**No corner exhausts the 100 mV allowance.** The largest error over the grid is 4.46 mV, 4.5 % of
it. Both margins are larger than the record assumed; the node-high side gains the most, because the
output there is 102 mV below the assumed 1.630 V.

### What this says for R4

- The follower's term of R4 at the 1.50 V reference is **-0.209 % of `Vout` at the nominal corner,
  -0.289 % to -0.155 % over process, supply and temperature**. Record 0008 section 4 carried
  "1.13 % of `Vref`, 20 mV at `Vout`" for this line. That figure is the divider-loaded endpoint: with
  `RREF1` / `RREF2` the same block sits 17.23 mV low at 1.20 V (reproduced above), without them
  1.96 mV. The divider goes away in the proposed design, so the 17 mV does not apply to it.
- At the nominal corner, the follower error as a percentage of the applied reference is
  -0.206 % at 1.47 V, -0.209 % at 1.50 V and -0.213 % at 1.53 V.
  Record 0008 section 4 notes that retargeting can trim the systematic part of this ratio error.
  At 1.50 V, the PVT spread around the nominal error is -1.19 mV to +0.82 mV.
- Nothing here relaxes R4. The reference line (record 0008 section 7.1) and the amplifier's own
  offset are not measured by this bench.

## Not shown

- The integrated start-up and the full-converter R4 / R15 grades: that needs the re-pinned
  amplifier and a start-up record from Vin = 0 (record 0008 section 8).
- The source of the 1.50 V reference (section 7.1); this bench drives an ideal source.
- The real amplifier input: 2 pF and no DC current is an approximation. A real gate adds voltage
  dependent capacitance and leakage; the divider control shows a 0.59 uA DC load moves the output
  by 15 mV, so the approximation matters if the input is not a pure gate.
- Mismatch Monte Carlo: the grid is skew only (ff, ss, fs, sf bundles), not a statistical run (#26).
- The pinned models (`c6d73a3`): see above.

## Item 9 inventory

The bench files and `sim/lib/test_soft_start_follower.py` are listed in
[`manifests/item9-inventory.json`](../../manifests/item9-inventory.json). The evidence is
[`manifests/item9-attestation.json`](../../manifests/item9-attestation.json), from a local cold
start on the pinned PDK. The cold start runs the unit test but not this characterization grid,
and it does not change the model revision recorded above.
