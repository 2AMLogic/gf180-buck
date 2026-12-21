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
- Full outdir (per-unit logs and raw files already collected) is host-local and
  moves with the session that last resumed the map: since 2026-12-20 it is
  `loom-crew-6:/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid`
  (gitignored `sim/build/` scratch), re-harvested from S3 by the map-only
  recovery below, so it holds every collected unit's raw file. The earlier copy
  on `loom-crew-8` (same path, 25 units) is superseded. On any other host,
  start from an empty outdir holding only this map, named exactly
  `batch-shards.json`; a map-only `--resume` re-downloads the finished shards
  (about 170 MB each, 35 s per 8 shards measured).
- `tools/` are the scripts the last session used (same worktree path on every
  worker): `status.sh` (one status line), `push-state.sh` (push the map again),
  `finalize-handoff.py` (fill the in-flight section), `render-note.py` (builder
  note from the map), `grade-summary.py` (partial dry-run grade, writes no
  record), `poll.py` (read every in-flight job's remote state once, or
  `--wait [MAX_S]` until all are terminal). They expect the outdir at
  `<worktree>/sim/build/issue-69-grid` on a checkout of `origin/main` at
  `/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69`.

To take over on a host without the outdir (from the issue worktree):

    git fetch origin grid-state/issue-69
    mkdir -p sim/build/issue-69-grid
    git show origin/grid-state/issue-69:grid-state/batch-shards.json > sim/build/issue-69-grid/batch-shards.json
    git show origin/grid-state/issue-69:grid-state/HANDOFF.md > sim/build/issue-69-grid/HANDOFF.md
    for t in status.sh push-state.sh render-note.py grade-summary.py finalize-handoff.py poll.py; do
      git show origin/grid-state/issue-69:grid-state/tools/$t > sim/build/issue-69-grid/$t
    done

A tool call cannot hold a client longer than one hour, so a session runs the
client in foreground windows (`timeout -s INT <seconds> klt sim ... --resume
...`) and ends each with SIGINT. Between two windows, do not start the next
`--resume` until every job the previous window left in flight reads `done`
(`python3 poll.py --wait`): `--resume` re-dispatches a unit whose job is still
running. Never leave the client running after the session ends
(`.loom/docs/long-running-compute.md`); fleet jobs outlive the client and the
next session harvests them.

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

## Measured on the 2026-12-21 resume (klt 0.10.10.dev9, host `loom-crew-6`)

- An idle fleet does not shorten a unit: all 12 slots were held for the whole
  step (fleet at 0 of 224 vCPU at the start, no `batch_no_capacity`) and every
  job still landed on `m6i.4xlarge`, 2825-3216 s of `runtime_s`, about 53 min
  wall from launch to `done`. The slowest of 24 was 97 % of `timeout_s` 3300,
  so one slower instance would read `batch_job_timeout`.
- **Spot reclaimed all 12 instances at once** (00:48Z, 30 min into their run):
  the harness wrote `state=interrupted` within 10 s, the client held the 12
  slots for its 300 s interrupted grace, then launched the next 12 pending
  shards and left the interrupted ones in the map under their job ids with
  `interrupted_at`. It re-launches nothing itself, and `klt sim --cancel`
  refuses such a job (`batch_cancel_nothing_to_cancel`, nothing written).
  `reconcile --apply` (every 2 h) relaunches an interrupted job from scratch
  and retries it on every pass for about 7.5 h, so an interrupted shard is
  neither lost nor done: read it before a resume (rule in the in-flight
  section). Twelve units, about 6 fleet-hours, were lost to the reclaim.
- A one-hour tool-call ceiling means a session runs the client in foreground
  windows. Measured cost of the windows: none, as long as each window is alive
  when a wave finishes (it harvests and launches the next wave at once) and
  the next window starts only after every job is terminal. A resume started
  while a job is still running re-dispatches that unit as a new job.
- A map-only resume into an empty outdir re-downloads every finished shard:
  10 shards (1.7 GB) in about 2 min on this host, inside the `--resume` itself.

<!-- handoff:auto-start -->
## In flight at the last handoff (2026-12-21T01:51Z, step-builder-69-1797808543 on `loom-crew-6`)

Map state: **58 collected**, **1 running on the fleet**, **12 interrupted** (Spot reclaim, not terminal), 0 submitted but never launched, 64 never submitted.

The 1 running jobs are all terminal by about **2026-12-21T01:52Z** (last launch + 3300 s + boot). Do not `--resume` before then, and read each id until it says `done`:

    klt-sim-b6f2f5d5f0b6
    klt sim --job-status <job-id> --format json

| job | unit | launched (UTC) |
|---|---|---|
| `klt-sim-b6f2f5d5f0b6` | `ss/5.000V/-40C/params:iload=0.5` | 00:53:54Z |

The 12 interrupted jobs were reclaimed by Spot at about 00:48Z, 30 min into their run. The client does not relaunch an interrupted job, and `klt sim --cancel` cannot close one (`batch_cancel_nothing_to_cancel`: no live instance, nothing written). The fleet's scheduled `reconcile --apply` (every 2 h) relaunches an interrupted job from scratch, retrying it on every pass for about 7.5 h, so each id is `running` again, `done`, or still waiting for that pass. Read every id before a resume and branch on what it says:

- `running`: wait. `--resume` re-dispatches a running shard as a new job and the relaunch is billed twice.
- `done`: nothing to do; the resume harvests it.
- still `interrupted`: reconcile has not passed since the reclaim. Waiting for it costs nothing (the resume would re-dispatch that unit first and reconcile would then relaunch the old job too: the same unit twice). A session that cannot wait may resume anyway; the map then points at the new job and the old relaunch is ignored, at most 12 units of duplicate fleet time.

    klt-sim-f627027cef65 klt-sim-d12b5c04a56f klt-sim-265bf24908ad klt-sim-88b639331ee5 klt-sim-7ce9c350abd4 klt-sim-67cd94df6354 klt-sim-496d96e0497c klt-sim-ea007b4d67b5 klt-sim-2156ba2c3886 klt-sim-6a09876590da klt-sim-da3461927baa klt-sim-e9caf0c9b450
    klt sim --job-status <job-id> --format json

| job | unit | launched (UTC) | interrupted (UTC) |
|---|---|---|---|
| `klt-sim-f627027cef65` | `ff/5.500V/-40C/params:iload=0.5` | 00:17:40Z | 00:48:24Z |
| `klt-sim-d12b5c04a56f` | `ff/5.500V/27C/params:iload=0` | 00:17:40Z | 00:48:26Z |
| `klt-sim-265bf24908ad` | `ff/5.500V/27C/params:iload=0.05` | 00:17:40Z | 00:48:27Z |
| `klt-sim-88b639331ee5` | `ff/5.500V/27C/params:iload=0.5` | 00:17:40Z | 00:48:25Z |
| `klt-sim-7ce9c350abd4` | `ff/5.500V/125C/params:iload=0` | 00:18:04Z | 00:48:16Z |
| `klt-sim-67cd94df6354` | `ff/5.500V/125C/params:iload=0.05` | 00:17:38Z | 00:48:24Z |
| `klt-sim-496d96e0497c` | `ff/5.500V/125C/params:iload=0.5` | 00:17:38Z | 00:48:23Z |
| `klt-sim-ea007b4d67b5` | `ss/4.500V/-40C/params:iload=0` | 00:18:05Z | 00:48:17Z |
| `klt-sim-2156ba2c3886` | `ss/4.500V/-40C/params:iload=0.05` | 00:18:05Z | 00:48:17Z |
| `klt-sim-6a09876590da` | `ss/4.500V/-40C/params:iload=0.5` | 00:18:04Z | 00:48:16Z |
| `klt-sim-da3461927baa` | `ss/4.500V/27C/params:iload=0` | 00:17:39Z | 00:48:24Z |
| `klt-sim-e9caf0c9b450` | `ss/4.500V/27C/params:iload=0.05` | 00:17:42Z | 00:48:25Z |

A relaunch reconcile completes is done by about 2026-12-21T03:47Z at the latest (interrupted + 2 h + 3300 s + boot).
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
- 2026-12-20T23:18Z to 2026-12-21T01:51Z, host loom-crew-6 (step
  `step-builder-69-1797808543`): map-only resume into an empty outdir. One
  `--resume` window 00:16Z-00:59Z (harvested the 10 left running, launched
  12; Spot reclaimed those 12 at 00:48Z; the client launched the next 12 at
  00:53Z), one `--attach --collect-partial` pass at 01:49Z. Fleet idle
  throughout (no `batch_no_capacity`). 58 collected, 12 interrupted, 1 read
  `interrupted` after the client's last read (`klt-sim-b6f2f5d5f0b6`, so the
  map still lists it as running: treat it as interrupted), 64 pending.
