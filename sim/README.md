# sim

Simulation environment and benches. Results are **simulated**, never measured.

## Prerequisites

- `ngspice` on `PATH` (the dispatch hosts currently provide ngspice-47, the
  version `manifests/item9-inventory.json` pins; records exist from several
  ngspice versions and each names the one that produced its own numbers),
  `jq`, `sha256sum`, `git`, `python3` (stdlib only).
- The gf180mcu PDK, variant `gf180mcuD`, at the revision pinned in
  [`pdk.json`](pdk.json), installed with volare in your home directory
  (nothing host-wide):
  `pip install volare` (in a venv) then
  `volare enable --pdk gf180mcu c6d73a35f524070e85faff4a6a9eef49553ebc2b`.
  Why this is `gf180mcuD` while the spec's metal/EM/DRC facts are `gf180mcuA`:
  [decision record 0002](../spec/decision-records/0002-pdk-variant-pins.md).
  `env.sh` finds it via `GF180_PDK_PATH`, `PDK_ROOT`+`PDK`, or `~/.volare` / `~/.ciel`.
  On a machine whose gf180mcu install is another revision (a dispatch worker),
  [`setup-pdk.sh`](setup-pdk.sh) installs the pinned one into a directory of yours:
  see "Pinned PDK on a worker that ships another revision" below.

## Pinned PDK on a worker that ships another revision

A stock dispatch worker carries gf180mcu at `f6eeac7d…` under `~/.ciel` and nothing
at the simulation pin (#345, 2026-12-18), and the two revisions are not
interchangeable: both model files differ, so `env.sh` refuses the worker's install
(`PDK_MISMATCH`) and every command below that sources it stops there. [Decision
record 0012](../spec/decision-records/0012-dispatch-simulation-pdk.md) keeps the pin
and has the pinned revision provisioned next to the worker's own. A job on such a
worker runs this one line, from the repository root, before anything that sources
`env.sh`:

```
GF180_PDK_PATH="$(sim/setup-pdk.sh)" && export GF180_PDK_PATH
```

[`setup-pdk.sh`](setup-pdk.sh) reads the revision and variant from `pdk.json`,
downloads the official release (`efabless/volare`, tag `gf180mcu-<revision>`: eight
`.tar.zst` assets, 770 MB, about 10 s on the worker it was verified on), extracts
`gf180mcuD` into a staging directory under its destination, verifies it there through
`env.sh` (pinned revision, both model-file sha256 values), checks the required PDK
xschem symbol files, and publishes it with one rename after verification. Besides
the tools above it needs `realpath`, `gh`, `tar`, `zstd` and `python3`, and it writes
only under its destination. The invocation returns a nonzero status if setup fails.

- **Location**: `<dest>/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD`.
  `<dest>` is `--dest DIR`, else `$GF180_PDK_DEST`, else
  `${XDG_CACHE_HOME:-$HOME/.cache}/gf180-buck/pdk`: a user-writable cache path.
  Choose a destination whose resolved path contains no colon, whitespace, single
  or double quote, semicolon, ampersand, vertical bar or backslash. xschem splits
  its symbol search path on colons. The simulation decks use `sed` to insert
  model paths into unquoted ngspice `.include` and `.lib` directives.
  Setup reports `BAD_DEST` for these characters before downloading or writing,
  including when checking an existing install.
  `~/.ciel`, `~/.volare` and `~/.local`, including their resolved locations, are
  refused before creating directories. The `versions/<revision>/gf180mcuD`
  hierarchy must be physically under the destination. Inside a dispatched job
  `XDG_CACHE_HOME` is set by the runtime to its own cache directory (on the worker
  used to verify the script, 2026-12-18:
  `/home/ubuntu/.loom/opt/opencode-1.19.6/xdg/cache`), so the default there is per
  runtime version; a job that wants a worker-stable install sets `GF180_PDK_DEST`
  once in the worker environment.
- **Value to export**:
  `GF180_PDK_PATH=<dest>/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b/gf180mcuD`,
  variant `gf180mcuD`. That path is the script's only stdout line, so the one-liner
  above captures it; everything else the script has to say is on stderr. Leave `PDK`
  unset, or `gf180mcuD`: `env.sh` refuses another variant.
- **Reruns**: on a verified install the script downloads nothing and prints the path
  again. `sim/setup-pdk.sh --check` verifies and never downloads. An install at the
  destination that fails verification is reported (`PDK_MISMATCH`) and left as it is;
  remove it to install again. Other revisions under `<dest>/versions/` and other
  variants under `<dest>/versions/<revision>/` can coexist with the simulation
  install. Publication renames only the verified variant directory.
- **Simulation and netlisting only**: `lib/pdk_env.sh` reads `GF180_PDK_PATH`, so it
  selects the PDK for every bench here and for `design/netlist.sh`. The layout
  environment keeps its own pin, `gf180mcuA` at `f6eeac7d…` (decision record 0002
  §2); DRC, LVS, extraction and the EM budget do not read the variable.

For a throwaway install, name a directory and delete it afterwards:
`GF180_PDK_PATH="$(sim/setup-pdk.sh --dest /tmp/gf180-pdk)" && export GF180_PDK_PATH`.

[`lib/test_setup_pdk.py`](lib/test_setup_pdk.py) covers the script with no network
and no real PDK: a fixture pin, fixture release assets and a stand-in `gh`. It
asserts that `env.sh` and the script each refuse a wrong revision path and tampered
model bytes, that the script refuses missing required PDK symbols, that a rerun
on a verified install and `--check` never call `gh`, that nothing is published
when the download or verification fails, and that managed destinations are refused
even through symlinks. It also checks that existing sibling variants are preserved
and that paths unsuitable for xschem or the simulation decks are rejected before setup writes.

## Cold start

The one cold-start command (T1 item 9) runs two of the benches the attestation
covers (the smoke and ideal-buck benches) and their unit tests, and exits 0 only
if all of those pass. It is not a pass of every attested bench: the rest are
hashed in `manifests/item9-inventory.json` but not run by the cold start (see
below).

```
source sim/env.sh && sim/cold-start.sh
```

In order: the smoke bench, the ideal-buck bench, `python3 -m unittest discover sim/lib`,
then the `design/averaged` unit tests. It needs the pinned PDK, ngspice, `jq` and
`python3`; no `klt` and no batch-fleet credential. The 162-point averaged-model
grid is not part of it (issue #328): the inventory hashes it and
`design/averaged/run.sh` runs it on its own, through `klt sim` on the Spot batch
fleet, so that command needs `klt` on `PATH` at the version pinned in
`.github/workflows/signoff.yml` and `manifests/item9-inventory.json`
(currently 0.10.0: the fleet runner refuses a client whose version differs
from its own, `batch_runner_version_mismatch`), in a
throwaway environment, not a host install (see `design/README.md`, "Run it").
When the fleet runner moves to a newer klt, the pin has to follow to that
released client version and the same evidence checks re-run
(`manifests/README.md`, "CI").
Each bench records its evidence append-only under its `records/`; never edit
or delete a record. The smoke bench writes a record only when its evidence is
new (issue #180: identical simulator, PDK, model file sha256s, deck sha256 and printed
numbers as the newest record skip the write, failing open), and so does the
ideal-buck bench (issue #257: identical simulator, deck and params sha256,
settled flag, stop time and every result number as the newest record -- all
but the repo commit and the UTC stamp -- skip the write, failing open); the
other benches append one record per run. Commit only the records a PR intends.

Attest it (needs the PDK and ngspice, so this is local-only):

```
klt signoff --attest 9 --inventory manifests/item9-inventory.json \
    -o manifests/item9-attestation.json
```

CI cannot run the cold start (no PDK, no ngspice). `manifests/item9-inventory.json`
marks it `local_only`, so CI's `klt signoff --attest 9 --inventory
manifests/item9-inventory.json --check manifests/item9-attestation.json` skips
it, lists it under `skipped_checks`, and still re-hashes every inventoried file.
That skip is not a pass of the cold start. A bench added without being listed in
the inventory is not caught: the PR adding it must edit
`manifests/item9-inventory.json` and re-attest. The inventory hashes every bench
file under `sim/`, `design/averaged/` and `design/smoke/`; the cold start itself
runs only the smoke and ideal-buck benches, and the other benches' evidence (the
averaged grid's included) is their own append-only `records/`. The envelope
carries the pins from the inventory.

Use the exact released client pin to produce the envelope. Since klt 0.10.0,
`--attest 9` and `--check` compare `pins.tools.klt` with the full running
client version. A known mismatch fails the `tool_version` check (exit 3). A
build whose version contains `+unknown` passes that check with
`unverifiable: true`, which leaves the version match unconfirmed. The grid run
(`design/averaged/run.sh`) verifies fleet runner compatibility.

Item 9 also validates the shape of the tool and PDK pins. For this inventory,
the tool names and values and the PDK name and revision must be non-empty
strings. An empty `pins.tools.python3`, for example, fails the tools check.
The `ngspice`, `python3` and `jq` versions and the PDK name and revision are
recorded as declared, without comparison to the host by those pin checks.
The cold start checks the installed PDK through `sim/env.sh`. For an individual
result, use the `simulator` / `ngspice` field in its own record.

The smoke bench alone:

```
sim/smoke/run.sh
```

This sources `sim/env.sh` (resolves the PDK, refuses with `PDK_MISMATCH` /
`PDK_NOT_FOUND` / `MISSING_TOOL` if the install is not the pinned one, prints
the resolved paths), runs `sim/smoke/inverter.spice` (one `.op` + a 60 ns
`.tran`, typical corner, 5 V) in a single local ngspice process, and appends a
`sim/smoke/records/<UTC-timestamp>-<sha>.md` only when the newest record does
not already carry this run's evidence (simulator, PDK, model file sha256s, deck
sha256 and the five printed numbers; not the model file's path; anything unparseable writes, issue #180) — a
re-run with unchanged evidence prints
`run.sh: OK, unchanged since <record>; no new record`.

`env.sh` checks the install's revision (taken from the resolved
`.../versions/<hash>/` path) and the sha256 of `sm141064.ngspice` and
`design.ngspice`. Two installs with the same layout but different hashes exist
in practice; only the pinned one passes.

## Switching-converter bench and measurement module

```
python3 -m unittest discover sim/lib     # unit tests on synthetic waveforms
sim/buck-ideal/run.sh                    # one local ngspice run + module + JSON record
```

`npm run test` (equivalently `pnpm -s test`) from the repository root runs these
unit tests together with the `design` netlist geometry check, the
`design/averaged` extraction tests and the README structure check. It needs only
`python3` — no PDK, no ngspice, no `klt` — and is the same entry point CI runs on
every pull request, so it is the quickest way to tell whether a change broke a
grader.

`sim/lib/buckmeas.py` (PDK-free, stdlib only) grades a switching-converter
`.tran` the way spec §0.4 says: the settled-window test (two consecutive
20-cycle windows, < 0.1 % in mean Vout and < 1 % in peak I(L)), then on the
last 20 settled cycles mean Vout (R4), I(L) p-p (R8), ripple after a 20 MHz
first-order low-pass (R11), efficiency over whole cycles ending on a cycle
boundary (R9/R10), switching frequency from V(sw) crossings over >= 100 cycles
(R7), and load-step deviation and recovery (R12). A run that is not settled
reports no values; R7 reports unavailable below 100 cycles. Each result
restates the run length, step and window.

`sim/buck-ideal/` is the module's end-to-end bench: ideal switches (no PDK
devices), external parts P-T and the §0.3 typical package at 2 wires per net,
Vin 5 V, D = 0.36, 2 MHz, 250 mA, then a 250 -> 450 mA step. It is open loop
and is **not** a claim against any spec row. `params.json` is the single
source for the deck and the module; `run.sh` appends
`records/<UTC>-<sha>.json` naming the ngspice version, the deck and params
sha256, the stop time and the step, only when the newest record does not
already carry this run's evidence (everything but the repo commit and the UTC
stamp; anything unparseable or incomplete on either side writes, issue #257)
— a re-run with unchanged evidence prints
`run.sh: unchanged since <record>; no new record`. A run that did not settle
is recorded when its evidence is new and fails the run either way. Bench
assumptions the spec does not name
(die-side decoupling, a damping resistor in series with the winding
capacitance, omitted pad capacitance, 3 ns dead time with body diodes) are
commented in `buck.spice`.

## Rules

- `sim/smoke/records/`, `sim/buck-ideal/records/`, `sim/steady-state/records/` and `sim/load-step/records/` are append-only evidence: add files, never edit them.
  A record carries the commit the run started from; the run may be from an
  uncommitted tree if the record's deck sha256 does not match the committed deck.
- The smoke bench is a toolchain check, not a device choice.
- Grids (corners, Monte Carlo) are not run by hand here; express them as
  `klt sim` requests so they go to the batch fleet.
- Every request below carries `batch.capacity_wait_s = 600` from one Python definition
  (`sim/lib/genkit.py`, issue #181): the fleet is
  vCPU-budgeted, so a burst is refused (`batch_no_capacity` /
  `batch_concurrency_cap`) and the wait re-launches with jittered backoff for
  up to 600 s instead of failing at once. The pinned client accepts the field
  on any backend — unlike the `--wait-for-capacity 600` flag, which is
  batch-only — so no submit site passes the flag. Pass it by hand only for an
  ad-hoc request with no `batch` block, stating `--backend batch` (or running
  with `KLT_SIM_BACKEND=batch`, as on a dispatch worker) so the flag is
  accepted; `--batch-set` is itself always backend `batch` ("Always
  backend `batch`; never falls back to local ngspice", `klt sim --help` on
  0.9.0 and on the pinned 0.10.0).
- `lib/pdk_env.sh` is adopted from `2AMLogic/gf180-sram` by pinned reference;
  see [`../reuse.lock.json`](../reuse.lock.json).

## Dead-time smoke

```
sim/dead-time/run.sh     # one operating point via `klt sim --backend local` + a no-dead-time negative control
```

Real `gate_drive` into the real `power_stage` (netlists from `design/netlists/`),
typical process, 27 °C, Vin 5.0 V, 0.5 A DC sink on SW. Writes a new append-only
`sim/dead-time/records/<UTC>-<sha>.json`. Simulated, not measured; not a corner
run. See `design/README.md`.

## Soft-start follower at the 1.50 V reference

```
sim/soft-start-follower/run.sh    # one 2-unit control + one 135-unit grid, both through `klt sim` on the batch fleet
```

The transistor-level `soft_start` standalone, its reference input on an ideal source at 1.47, 1.50
and 1.53 V, over C-full and the 2.97-3.63 V control rail, driving the amplifier input directly
(2 pF). A 1.20 V control on each existing smoke load reproduces the published endpoints. It
measures the follower's settled error for decision record 0008 section 7.2 and grades no spec row.
See [`soft-start-follower/README.md`](soft-start-follower/README.md).

## Oscillator alone (row R7)

```
sim/osc-freq/run.sh    # trim sweep, step check, negative control and 45-unit grid through `klt sim` on the batch fleet
```

`osc_ramp` standalone: frequency over 100 cycles against 1.7 - 2.3 MHz on 5 process x 3 T x control rail
2.97 / 3.30 / 3.63 V at one trim code, plus the eight-code range at the typical point. It grades the
oscillator only, **not** the closed-loop R7 row on V(sw): ideal `IBIAS`, no per-part trim, no power
stage. See [`osc-freq/README.md`](osc-freq/README.md).

## PWM latch set margin

Run `python3 -I sim/pwm-set-margin/run.py` on a batch-enabled worker to characterize the clock window,
Q and PWM transitions, and duty at 11 control voltages per corner. The oscillator drives the comparator
open loop. See the [bench and edge definitions](pwm-set-margin/README.md).

## Switching frequency at the closed-loop bench settings (read before R7 / `f_min_condition`)

The simulated oscillator frequency depends on the max time step and the solver tolerances (issue #410).
`steady-state`, `current-limit`, `load-step` and `soft-start` run a 2.5 ns max step with default
tolerances and `gmin=1e-13`. On one closed-loop unit (typical, 27 C, 5.0 V) the `CLK` net then reads
**high**: **+2.5 %** against a converged reference over 100 us, and **+2.1 %** over 600 us against
the two finer full-length runs that finished (`reltol=1e-4` at 0.25 ns, and default tolerances at
0.1 ns; they agree within 0.03 % but are not converged references).
`device-stress` (100 ps step) reads within 0.1 % of the reference over 100 us.

This applies to every `f_sw` those benches report, including R7 (`steady-state`) and the R16
`f_min_condition` (`current-limit`), where a high reading can mark a unit that ran at or below 1.7 MHz as
not meeting the condition. It is **not an error bound**: one unit, the `CLK` net rather than V(sw), and the
loop does not regulate (#82). No bench setting was changed and no correction is applied. The collectors
write the same statement into new records; existing records are unchanged.
See [`clk-step/README.md`](clk-step/README.md).

## Shared bench harness

The five closed-loop benches -- `steady-state`, `current-limit`, `device-stress`, `load-step`,
`soft-start` -- are the same circuit with different loads, so they share one copy of it:
[`lib/bench_harness.spice`](lib/bench_harness.spice), which each `bench.spice` pulls in with
`.include ../lib/bench_harness.spice`. It holds the §0.3 package (VIN / SW / GND, 2 wires per net),
the die decoupling, the control-domain sources, the `Xtop ... buck_top` instance and the external
inductor and output capacitor with their parasitics (spec §0.2 P-T parts).

Each deck keeps what is its own: the header, its `.include` lines, the request-axis and
fixed-assumption `.param` lines, the load card, and two source cards:

- **`Vsrc`** -- `klt` rescales that PWL per corner and can only do so in the top-level deck (the
  reason `sim/device-stress/README.md` recorded when that deck was a copy).
- **`Iosc`** -- the current-limit bench sweeps the oscillator bias as `osc_k`, but writing one
  shared `{12u*osc_k}` card is *not* behaviour-preserving for the other four: ngspice evaluates the
  brace expression and re-parses the printed decimal, which lands one ulp away from the literal
  `12u`. Measured on issue #151, that one-bit change moved a 30 us single-unit probe's `V(out)`
  from -45.0 mV to -125.8 mV and its peak I(L) from 523.5 mA to 467.8 mA -- the startup transient
  amplifies it. Each deck therefore writes the card it needs, and the unit test below pins the
  four non-sweeping decks to the identical literal.

The `.param` lines stay in the decks, deliberately. `c_out` and `esr` are request axes in
`load-step/request_{tol,full}.json` and `c_wind` in `soft-start/probe_single3.json`, while the same
names are fixed assumptions elsewhere, so a deck's own axis defaults belong to that deck. This is
not a tool limit: a `klt sim` `corners.params` override does reach a `.param` declared in an
included file (probed for issue #151 -- `lfac=0.8` against `.param l_ind={3.3u*lfac}` in an include
gave 2.64 uH, not 3.3).

`sim/lib/test_device_stress.py` is the guard: it fails if a deck stops including the harness,
re-declares one of its element cards, drops its own `Vsrc` or `Iosc`, lets the oscillator-bias card
drift between the four decks that do not sweep it, stops defining a parameter the harness reads, or
lets any shared P-T part / package / rail value drift between the five decks. Every record
written after this change pins `sim/lib/bench_harness.spice` in its `files_sha256`; records written
before it pin the deck hashes of the day and are not edited.

## Corner-matrix coverage check

Every bench collector runs `klt corner-matrix check --report` (via `sim/lib/recordkit.py`) once
per klt sim report it is handed, diffing the declared matrix (`matrix_*.json`, written by the same
`gen_requests.py` run as the request) against **what actually simulated**, and carries the verdict
in the record's `environment.corner_matrix` block (one entry per report, naming the matrix file,
`matrix_size`, `observed_count` and the `missing` / `extra` / `duplicate` / `not_simulated` /
`non_finite` / `out_of_bounds` id lists). Coverage is the gate: the collector exits non-zero --
after writing the record, since a run that happened is evidence -- when a report `missing`, `extra`
or `duplicate`s any declared corner, or when klt refuses the check outright (e.g. a file with no
`corners[]` array, the shape of a committed `records/*.json`). A coverage failure means the run did
not cover its declared corner set exactly once -- a resumed or re-pointed `--report-out`, or a
report collected from the wrong outdir, surfaces here. Per-corner verdicts are recorded but never
gate on their own: `out_of_bounds` is every corner whose klt status is `fail`, so klt's own
`complete` flag and exit status fold a legitimately failing corner in and are not a coverage
verdict -- a bench that correctly records a failing corner still exits 0. The device-stress rows read
the same verdict into the record: R2 and R14 report `corner_set_complete` only when the report covers
the full grid exactly once, so clean units on an incomplete grid are `not_demonstrated`, never `pass`.

## Steady-state bench (rows R4, R6, R7, R8, R9/R10 pre-layout, R11)

```
python3 -I sim/steady-state/gen_requests.py     # rewrites request_grid.json, request_r8.json, matrix_*.json
klt sim --batch-set sim/steady-state/request_grid.json sim/steady-state/request_r8.json \
    --report-out ...
python3 -I sim/steady-state/collect.py --report GRID.json --report R8.json    # grade + write records/<UTC>-<sha>.json
```

The collector checks the grid report against `matrix_grid.json` and the R8 report against
`matrix_r8.json` (paired by the same grid/r8 detection that splits the units) -- see
"Corner-matrix coverage check" above for what the verdict records and what fails.

`bench.spice` wraps `buck_top.spice`: C-full (45) x load {0, 50, 250, 500 mA} = 180 units
(`request_grid.json`) plus the three R8 Vin / L combinations (`request_r8.json`), `.tran` to
600 us with the last 120 us saved. Grid parameters are the request axes (`iload`, `lfac`);
there is no separate params file. `sim/lib/rawgrade.py` reads each `waveform.raw` and applies
`buckmeas` (spec §0.4). A unit that did not settle, timed out, was lost, **or whose largest saved
time step exceeds the §0.4 T/200 limit** carries no value and the row reports `not_demonstrated`;
nothing is relaxed. The step rule gates all seven rows the grid feeds (R4, R6, R7, R8, R9, R10, R11)
-- see `spec/decision-records/0009-max-step-gates-graded-rows.md`. The committed record is simulated, pre-layout
evidence; R9/R10 are not the graded post-layout value. See the record for per-unit settling windows.

## Load-step bench (rows R12, R13(b), R13(c))

```
python3 -I sim/load-step/gen_requests.py      # rewrites request_{tol,full,avg}.json, matrix_*.json
klt sim --batch-set sim/load-step/request_tol.json sim/load-step/request_full.json \
    sim/load-step/request_avg.json --report-out ...
python3 -I sim/load-step/collect.py --tol TOL.json --full FULL.json --avg AVG.json    # grade + write records/<UTC>-<sha>.json
```

The collector checks each report against its matrix (`matrix_tol.json`, `matrix_full.json`,
`matrix_avg.json`) -- see "Corner-matrix coverage check" above.

`bench.spice` is the shared harness with a 50 -> 450 -> 50 mA load at 1 A/us
(steps at 600 / 680 us, `.tran` to 760 us, last 280 us saved). Each edge is graded by
`buckmeas.load_step_pair` only if the spec §0.4 settled test passes on the cycles just before it;
otherwise that step has no value. A run whose largest saved time step exceeds the §0.4 T/200 limit
carries no value for either edge (decision record `0009`), and R13(c) counts every unit it
withholds, by reason (`n_withheld_by_reason`: no waveform, unlocked clock, step violation) rather
than shrinking its table silently; any withheld unit keeps the row `not_demonstrated`, and
`n_units + n_withheld_switched` is the switched population the row was handed (decision record
`0010`). Requests: `request_tol` = C-typ x all 18 P-T tolerance
combinations (18 units); `request_full` = C-full (45) x the two deviation-binding tolerance corners
(Ceff 4.7 uF, ESR 10 mohm, L x0.8 / x1.2; 90 units); `request_avg` = the averaged model
(`avg_step.spice`: `design/averaged/buck_avg.spice` unchanged plus the same step) at Vin x 18
tolerance combinations (54 units). `design/averaged/records/` hold loop-gain metrics only, so the R13(c)
prediction is a transient run of the averaged model, stated as such in the record. C-full x the full
tolerance cube (810 units) is not run; the record states the argument and its limit. Simulated, never measured.

## Soft-start and current-limit benches (rows R15, R16, R6 no-trip clause)

```
python3 -I sim/soft-start/gen_requests.py       # request_grid.json, matrix_grid.json
python3 -I sim/current-limit/gen_requests.py    # request_ramp.json, request_min.json, matrix_*.json
KLT_SIM_BACKEND=batch klt sim --batch-set sim/soft-start/request_grid.json \
    sim/current-limit/request_ramp.json sim/current-limit/request_min.json \
    -o OUT --report-out BATCH.json
python3 -I sim/soft-start/collect.py --report <soft-start report>.json
python3 -I sim/current-limit/collect.py --ramp <ramp report>.json --min <min report>.json
```

The soft-start collector checks its report against `matrix_grid.json`; the current-limit
collector checks the ramp report against `matrix_ramp.json` and the min report against
`matrix_min.json` -- see "Corner-matrix coverage check" above.

Both benches include the same shared harness as `sim/steady-state/bench.spice`, so the external parts and
package are the same file, not a copy of it (see "Shared bench harness" below).
`TRIP` is internal to `buck_top`; it is saved hierarchically as `v(xtop.trip)`. Measurement code is
`buckmeas.soft_start` (0 -> 90 % of 1.8 V from EN on per-cycle means, monotonicity with a 1 mV floor,
overshoot above R4 max after the 20 MHz low-pass, peak I(L)) and `buckmeas.trip_event` (I(L) at the first
TRIP assertion). A run that never reaches 90 % has no soft-start time; a run whose TRIP never asserts
has no trip value, and the row is `not_demonstrated`, never a pass. A current-limit run whose largest
saved time step exceeds the §0.4 T/200 limit likewise has no trip value, so both R16 rows read
`not_demonstrated` (decision record `0009`); soft-start is the one bench where a step violation is an
R15 `fail` instead, which `0009` records and leaves as it is.

- `sim/soft-start/`: C-full x load {none, 3.6 ohm} = 90 units, `.tran 2.5n 700u`, saved from EN (20 us);
  rows R15 and the R6 clause (no TRIP in the last 100 us at 0 load).
- `sim/current-limit/`: C-full ramp 0 -> 3 A over 300 us from 600 us (45 units, trip current vs 0.70 - 2.1 A),
  and the R16 min-bound case (L -20 %, Vin 5.5 V, 500 mA held 160 us, 15 units). The oscillator free-runs,
  so "f min" is not forced: each unit's measured f is recorded and the min-bound row is `pass` only if
  every unit ran at or below 1.7 MHz.

Records are append-only under `records/`, simulated and pre-layout.

## Device stress and top-level dead time (rows R2, R14)

```
python3 -I sim/device-stress/gen_requests.py     # rewrites request_grid.json (135), request_ctyp.json (3), matrix_*.json
klt sim sim/device-stress/request_ctyp.json --backend batch \
    -o OUT --report-out ctyp.json   # or request_grid.json
python3 -I sim/device-stress/collect.py --report ctyp.json --set ctyp   # writes the R2 and the R14 record
```

The collector checks the report against `matrix_<set>.json` for the named `--set` -- see
"Corner-matrix coverage check" above -- and both rows read that verdict: `corner_set_complete` only
on exact coverage of the full grid.

One closed-loop `buck_top` run per (corner, load) serves both rows; `collect.py` writes
`sim/device-stress/records/<UTC>-<sha>.json` (R2) and `sim/dead-time/records/<UTC>-<sha>-top.json` (R14).
Details, the 100 ps step, the Vth definition and what has and has not run: [`device-stress/README.md`](device-stress/README.md).
