# Device-stress grid run: durable state for the #69 handoff

`batch-shards.json` is the `klt sim` shard map of the 135-unit
`sim/device-stress/request_grid.json` batch run (one unit per job,
`max_concurrent_jobs: 12`, `.tran 100p 600u 540u 100p`). It is the only state a
later session needs: the map carries every shard's job id, and klt reads each
job's result from the fleet's S3 job prefix.

The grid needs more fleet-hours than one builder step (135 units at 20-55 min
each, 12 jobs in flight, on a shared vCPU budget), so each session resumes this
map, makes progress, and pushes the map back. Nothing is re-billed: a shard
whose job already finished is harvested from S3 by the next `--resume`.

## Where things are

- State branch: `origin/grid-state/issue-69` (this directory is its `grid-state/`).
- Full outdir (per-unit logs and raw files already collected) is host-local:
  `loom-crew-8:/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid`
  (gitignored `sim/build/` scratch). On any other host, start from an empty
  outdir holding only this map, named exactly `batch-shards.json`.
- `tools/` are the scripts the last session used (same worktree path on every
  worker): `status.sh` (one status line), `push-state.sh` (push the map again),
  `finalize-handoff.py` (fill the in-flight section), `render-note.py` (builder
  note from the map), `grade-summary.py` (partial dry-run grade, writes no
  record). They expect the outdir at
  `<worktree>/sim/build/issue-69-grid` on a checkout of `origin/main` at
  `/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69`.

To take over on a host without the outdir (from the issue worktree):

    git fetch origin grid-state/issue-69
    mkdir -p sim/build/issue-69-grid
    git show origin/grid-state/issue-69:grid-state/batch-shards.json > sim/build/issue-69-grid/batch-shards.json
    git show origin/grid-state/issue-69:grid-state/HANDOFF.md > sim/build/issue-69-grid/HANDOFF.md
    for t in status.sh push-state.sh render-note.py grade-summary.py finalize-handoff.py; do
      git show origin/grid-state/issue-69:grid-state/tools/$t > sim/build/issue-69-grid/$t
    done

If the outdir above already exists on the host, use it as it is: its map is
the same or newer than the branch's, and its raw files save a re-download.

## Commands (from a checkout of `origin/main`, in the issue worktree)

Resume (harvest finished shards, launch the outstanding ones, wait for the rest):

    klt sim --backend batch --wait-for-capacity 600 --resume --format json \
      -o <OUTDIR> --report-out <OUTDIR>/report.json sim/device-stress/request_grid.json

Collect only, once every shard has a terminal job:

    klt sim --backend batch --attach <OUTDIR>/batch-shards.json --format json \
      -o <OUTDIR> sim/device-stress/request_grid.json

Grade, once the report holds all 135 units:

    klt corner-matrix check sim/device-stress/matrix_grid.json --report <OUTDIR>/report.json --format json
    python3 -I sim/device-stress/collect.py --report <OUTDIR>/report.json --set grid --dry
    python3 -I sim/device-stress/collect.py --report <OUTDIR>/report.json --set grid

`collect.py` reads each unit's `waveform.raw` at the path the report names, so
it runs on the host that holds the outdir the report was written on.

Stop a session's client with SIGINT (never SIGKILL): klt then writes the report
for the shards that finished and leaves the map resumable. Fleet jobs already
launched keep running; nothing on the dispatch host does.

## Before resuming: let in-flight jobs finish

`--resume` harvests a shard only if its job is already terminal. A shard whose
job is still `running` at resume time is re-dispatched as a new job, so the old
one is billed twice. The builder note on the issue lists the job ids that were
still running when the last session ended and the earliest time they can all be
done (launch time + 55 min, `timeout_s` 3300). If that time has not passed,
read them first and wait for `done`:

    klt sim --job-status <job-id> --format json

## Final PR, once the report holds 135 units

- Records are append-only: `sim/device-stress/records/<UTC>-<sha>.json` (R2) and
  `sim/dead-time/records/<UTC>-<sha>-top.json` (R14), written by `collect.py`
  beside the 2026-11-02 C-typ pair. Never edit or remove an older record.
- Update `sim/device-stress/README.md` "What ran": it still says the grid is
  the open remainder. Add the grid record (verdicts, binding corner per row,
  pass / fail / no-value counts, settled counts, zero-overlap verdicts, run
  length `.tran 100p 600u 540u 100p`, 100 ps whole-run step, simulated
  pre-layout, batch job ids by reference to the record's `environment.report`).
- The same run is the `-top` dead-time record and the device-stress grid in the
  remaining scope of #123: evaluate those items against the results and
  reference #123 without a closing keyword (`Part of #123` plus the
  `Loom-Issue: 2AMLogic/gf180-buck#123` trailer); #69 itself is a full close.
- Commit title follows the repo's record commits, e.g.
  `docs: record the full C-full device-stress grid (R2, R14)`.
- Tests: `python3 -I -m unittest discover sim/lib`. CI also re-runs
  `klt signoff` and the item 1 / 9 / 10 attestations; `sim/device-stress/README.md`
  and `records/` are not in `item9-inventory.json`, but run the three
  `klt signoff --attest <n> --inventory ... --check ...` commands from
  `.github/workflows/signoff.yml` before pushing.
- Afterwards delete `grid-state/issue-69` and this scratch outdir.

## Measured on this run (2026-12-19, klt 0.10.8.dev155, ngspice-47 fleet image)

- One unit is 2000-2190 s of `runtime_s` on `c7i.4xlarge` and 2800-2950 s on
  `m6i.4xlarge` (about 35 or 50 min wall with boot and upload), whatever the
  corner, against `timeout_s` 3300: the slowest seen is 89 % of the cap, so
  watch a slow instance at a slow corner for a `batch_job_timeout`. The grid
  is roughly 80-110 fleet-hours: 7-11 h at 12 in flight, and the shared vCPU
  budget held 4-12 of the 12 slots on `batch_no_capacity` for most of the
  first two hours. Budget three or four more 3-hour sessions.
- A raw is about 165-173 MB per unit (22 GB for the grid); the S3 download on
  collect took 35 s for 8 shards.
- `collect.py` grades about 3.5 s per unit: 8-10 min for the full grid.
- Map-only recovery is verified, not assumed: at 22:48Z a copy of
  `batch-shards.json` in an otherwise empty directory, `--attach <map>
  --collect-partial`, harvested all 8 finished shards and wrote a partial report
  in 35 s. `klt corner-matrix check --report` on it reads `coverage_complete:
  true` with the unrun units under `not_simulated`; the finished report needs
  `complete: true` and an empty `not_simulated`.
- First 25 units (typical at 4.5, 5.0 and 5.5 V, ff at 4.5 V): klt `pass` (ran
  to a verdict), R2 `fail` on all 25 (SW min -4.4 to -1.1 V against -0.7 V;
  worst terminal 5.7-10.9 V against 6.0 V) and R14 `fail` on all 25 (overlap
  above zero), 4 of 25 settled under spec 0.4. Recorded here only as an
  expectation for the full grid: the records are the evidence, nothing here
  is a result.
- A session ends with SIGINT to the client (it exits in about 15 s, writes the
  report for the shards that finished and leaves the map resumable), then one
  `--attach <map> --collect-partial -o <OUTDIR>` pass, then this branch is
  pushed again. Launching right up to the SIGINT is fine: those jobs finish on
  the fleet and the next session harvests them, as long as it waits for the
  ids below.

<!-- handoff:auto-start -->
## In flight at the last handoff (2026-12-20T00:01Z, step-builder-69-1797716411 on `loom-crew-8`)

Map state: **25 collected**, **10 running on the fleet**, 12 submitted but never launched, 88 never submitted.

The 10 running jobs are all terminal by about **2026-12-20T00:47Z** (last launch + 3300 s + boot). Do not `--resume` before then, and read each id until it says `done`:

    klt-sim-fd951073080e klt-sim-db0766251127 klt-sim-1cf632e62ae4 klt-sim-1ed5191071ba klt-sim-bd6708e1660d klt-sim-e3d272591273 klt-sim-7aaa0d1ae21f klt-sim-550598884486 klt-sim-7f640b190947 klt-sim-548a916e8769
    klt sim --job-status <job-id> --format json

| job | unit | launched (UTC) |
|---|---|---|
| `klt-sim-fd951073080e` | `ff/4.500V/125C/params:iload=0.5` | 23:25:32Z |
| `klt-sim-db0766251127` | `ff/5.000V/-40C/params:iload=0` | 23:26:20Z |
| `klt-sim-1cf632e62ae4` | `ff/5.000V/-40C/params:iload=0.5` | 23:28:17Z |
| `klt-sim-1ed5191071ba` | `ff/5.000V/27C/params:iload=0` | 23:34:30Z |
| `klt-sim-bd6708e1660d` | `ff/5.000V/27C/params:iload=0.05` | 23:34:35Z |
| `klt-sim-e3d272591273` | `ff/5.000V/27C/params:iload=0.5` | 23:48:14Z |
| `klt-sim-7aaa0d1ae21f` | `ff/5.000V/125C/params:iload=0` | 23:40:26Z |
| `klt-sim-550598884486` | `ff/5.000V/125C/params:iload=0.05` | 23:42:37Z |
| `klt-sim-7f640b190947` | `ff/5.000V/125C/params:iload=0.5` | 23:46:55Z |
| `klt-sim-548a916e8769` | `ff/5.500V/-40C/params:iload=0` | 23:48:14Z |

A shard still `running` at resume time is dispatched again as a new job (billed twice), which is why the wait matters. The submitted and pending shards are launched by the next `--resume` under their recorded job ids.
<!-- handoff:auto-end -->

## Session log

See `git log` of the state branch; each commit is one session's last map.
- 2026-12-19T21:47Z to 23:50Z, host loom-crew-8 (step
  `step-builder-69-1797716411`): first launch, `--resume` live from the start,
  cold start (no earlier map on any host). 8 shards launched at once; the rest
  met `batch_no_capacity` (fleet at 288 of 224 vCPU shared with other sweeps)
  and launched as capacity freed. SIGINT at 23:50Z, last harvest 00:01Z:
  25 collected, 10 left running, 12 held, 88 pending.
