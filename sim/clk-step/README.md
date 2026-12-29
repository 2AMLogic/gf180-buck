# clk-step: clock frequency against step and tolerances, closed loop (issue #410)

Simulated, pre-layout, never measured. Grades **no spec row**: the loop does not regulate yet (#82), so
every number is a diagnostic clock observation.

```
sim/clk-step/run.sh    # one klt sim job per unit on the batch fleet, then collect.py writes the record
```

## What runs

One unit of `sim/steady-state/bench.spice` (typical, 27 C, Vin 5.0 V, 250 mA). `gen_requests.py` copies
that deck and changes only the `.options` line (and include paths); `sim/lib/test_clk_step.py` checks this.

| Setting | Max step | Tolerances (all with `gmin=1e-13`) | 100 us | 600 us |
|---|---|---|---|---|
| `bench` | 2.5 ns | default | yes | yes |
| `ref` | 0.25 ns | `reltol=1e-5` | yes | aborts |
| `step` | 0.1 ns | `reltol=1e-5` | yes | aborts |
| `tol` | 0.25 ns | `reltol=1e-5 vntol=1e-7 chgtol=1e-15` | yes | aborts |
| `mid` | 0.25 ns | `reltol=1e-4` | yes | yes |
| `fine` | 0.1 ns | default (`device-stress` step) | yes | yes |
| `vfine` | 0.05 ns | default | yes | not run |
| `strict` | 0.25 ns | the `sim/osc-freq` set | aborts | not run |

- "aborts": ngspice `Timestep too small` on node `ven#branch`; the record gives the time of each abort.
  `strict` stops at 4.7 us, the other tightened 600 us runs between about 190 and 400 us.
- A 100 us run saves 80 to 100 us, where the power stage is not yet switching, so only the `CLK` net
  (`xtop.clk`, rising through 1.65 V) can be read. A 600 us run saves 580 to 600 us and reads both `CLK`
  and V(sw) (rising through Vin/2, the benches' reading).
- Frequency is the mean rate over the saved window (about 35 cycles). No steady state is claimed.
- The reference is `ref`. It counts as converged if `step` and `tol` each move f by at most 0.2 %.

## Result

| `CLK` frequency | 100 us, no load | 600 us, 250 mA |
|---|---|---|
| `bench` | 1.8553 MHz | 1.8571 MHz |
| `ref` | 1.8104 MHz | did not finish |
| `mid` | 1.8142 MHz | 1.8197 MHz |
| `fine` | 1.8113 MHz | 1.8192 MHz |
| `bench` high by | **2.5 %** (vs `ref`) | **2.1 %** (vs `mid` or `fine`) |

- At 100 us the reference is converged: `step` moves it by -0.01 %, `tol` by -0.03 %.
- No converged 600 us reference exists. The two finished 600 us comparisons, `mid` and `fine`, agree
  within 0.03 % with each other; at 100 us they read 0.2 % and 0.05 % above `ref`.
- `vfine` (default tolerances) is within 0.03 % of `ref` at 100 us.
- **V(sw) at 600 us is not an oscillator reading here.** It gives 1.393 MHz (`bench`), 1.415 MHz
  (`mid`) and 1.415 MHz (`fine`), with periods from about 0.5 to 2.2 us: pulses are skipped by the
  unregulated loop. `bench` is 1.6 % low on this reading, which says nothing about the oscillator bias.
  No converged V(sw) comparison exists.
- The standalone figures in issue #410 and `sim/osc-freq` are a different circuit and are not used as
  closed-loop numbers.

## Records and models

Append-only under `records/`. The batch fleet runs its own gf180mcu revision, not the one `sim/pdk.json`
pins (issue #345); the record carries what each report states.
