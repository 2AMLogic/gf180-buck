# osc-freq: the oscillator alone, frequency and trim range (row R7)

Simulated, pre-layout, never measured (issue #405). `bench.spice` drives `osc_ramp` from
`design/netlists/osc_ramp.spice`, unmodified, with no power stage and no loop.

**Grades:** the free-running `CLK` frequency against R7's 1.7 to 2.3 MHz over C-full, at one trim code;
the eight-code trim range at the typical point. Reports ramp high / low levels and `CLK` pulse width.

**Does not grade:** the closed-loop R7 row (spec: the fundamental of V(sw); issue #25). It includes no
bias generator (`IBIAS` is an ideal 12 uA source, so bias spread is absent), no switching noise on the
rail, no mismatch or Monte Carlo, no extracted parasitics, and **no per-part trim**: one code is used at
every corner, while R7's ±15 % assumes a single-point trim at test.

```
sim/osc-freq/run.sh    # four klt sim requests on the batch fleet, then collect.py writes the record
```

| Request | Units | What |
|---|---|---|
| `request_sweep.json` | 8 | typical, 27 C, 3.30 V, every `TRIM` code |
| `request_step.json` | 1 | the chosen code at the typical point, max step 0.1 ns |
| `request_neg.json` | 1 | negative control: ramp capacitor 45 -> 65 um square in a generated test copy; must report a miss |
| `request_grid.json` | 45 | `typical, ff, ss, fs, sf` x -40, 27, 125 C x `VDD33` 2.97, 3.30, 3.63 V, chosen code |

The supply axis is the 3.3 V control rail (decision record 0003): `osc_ramp` has no `VIN` port. MIM and
resistor sections follow spec §0.1 (skewed for `ff` / `ss`, typical for `fs` / `sf`).

**Trim-code rule:** the code whose typical-point frequency is closest to 2.0 MHz (lower code on a tie).
The sweep selects `100b`. `collect.py` re-applies the rule and fails if the grid ran another code; if it
does, change `TRIM_CODE` in `gen_requests.py` and re-run.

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

The batch fleet runs its own gf180mcu revision, not the one `sim/pdk.json` pins (issue #345); each record
states both. The two revisions' model files carry the same parameter values (decision record 0012 §3.1),
and the typical-point code `101b` unit read 1.81652 MHz on both (pinned models locally, fleet models in
the sweep).

## Records

Append-only under `records/`. A miss is a result: the run exits 0 and the record says `miss`. It exits 1
when the evidence is bad (coverage, negative control, step check, or grid code).
