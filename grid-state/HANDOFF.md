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

## Measured on the 2026-12-27 resume (klt 0.10.14.dev890, host `loom-crew-4`)

- Map-only recovery into an empty outdir: the `--resume` harvest re-downloaded all 103 finished
  shards (96 collected + 7 the last session left launched, all `done` six days later) in 11 min,
  17.0 GB, about 7 s per shard, sequential, before it dispatched anything. Nothing was re-billed.
- **The fleet was over-subscribed the whole step.** `klt sim --list-jobs` at the dispatch: shared
  vCPU budget 640 (raised from 224), 368-384 vCPU in use (23-24 instances, all `m6i.4xlarge`),
  and 55 launch reservations holding 1760 vCPU for 52 waiting launches -- other sweeps. Every
  launch attempt reserves 32 vCPU (twice the instance's 16), so the budget admits at most 20
  fleet-wide. At 18:06Z it was still 17 instances in use and 22 reservations (704 vCPU), the
  oldest 1 h 34 min old. Refusals were `batch_no_capacity` on `shared_vcpu_budget`, and
  `batch_concurrency_cap` on `instance_cap` once.
- **Client behaviour under saturation (observed, klt 0.10.14):** each pending shard is
  submitted and gets its own `--wait-for-capacity 600` window, several in parallel; a refused
  shard is "left submitted, not launched, will retry after the other shards finish", and the
  client moves to the next pending one. So all 32 were submitted within 25 min and then cycled.
  The capacity retry passes (fresh budget per pass) begin only once every running sibling is
  terminal. Launches went through 1-3 at a time as other sweeps' jobs ended: 6 in 75 min.
- **klt 0.10.14 keeps a running shard on resume (issue #10613; source-read, not exercised on
  this run):** `sim_batch_shard_map.attached()` / `resumed_shards()` treat a `launched` entry
  whose job the harvest probe reads as non-terminal as attached, and poll it under its job id
  instead of dispatching its units again ("never a `launched` shard, whose job was paid for").
  That supersedes the "a resume re-dispatches a running shard" rule above for this client
  version. A shard whose status the probe cannot read, or one still `interrupted`, is still
  re-dispatched, so read those ids first as before.
- **The dispatch host was heavily loaded by other sweeps** (load average 46-58 on 16 cores,
  local ngspice jobs): a read-only partial grade of the 103 collected units did not finish in
  20 min, against the 3.5 s per unit measured on an idle host. Budget 30+ min for the 135-unit
  `collect.py` grade on a loaded host, and run it in a window that can outlast a tool call.

<!-- handoff:auto-start -->
## In flight at the last handoff (2026-12-27T18:51Z, step-builder-69-1798388644 on `loom-crew-4`)

Map state: **109 collected**, **12 running on the fleet**, **1 interrupted** (Spot reclaim, not terminal), 13 submitted but never launched, 0 never submitted.

The 12 running jobs are all terminal by about **2026-12-27T19:43Z** (last launch + 3300 s + boot). Do not `--resume` before then, and read each id until it says `done`:

    klt-sim-5f6ffca4a808 klt-sim-bfbfa7db5d67 klt-sim-27f7e2ec1287 klt-sim-f83958fd7812 klt-sim-168854a8b32b klt-sim-95f8e836df3e klt-sim-67ec03637b13 klt-sim-e3e3303e4fe3 klt-sim-f28e165c9f43 klt-sim-ea4f046c055b klt-sim-05281c09efbf klt-sim-433f6e82e338
    klt sim --job-status <job-id> --format json

| job | unit | launched (UTC) |
|---|---|---|
| `klt-sim-5f6ffca4a808` | `fs/5.500V/27C/params:iload=0.5` | 18:35:08Z |
| `klt-sim-bfbfa7db5d67` | `fs/5.500V/125C/params:iload=0` | 18:36:08Z |
| `klt-sim-27f7e2ec1287` | `fs/5.500V/125C/params:iload=0.5` | 18:35:07Z |
| `klt-sim-f83958fd7812` | `sf/4.500V/-40C/params:iload=0` | 18:36:02Z |
| `klt-sim-168854a8b32b` | `sf/4.500V/-40C/params:iload=0.05` | 18:35:07Z |
| `klt-sim-95f8e836df3e` | `sf/4.500V/-40C/params:iload=0.5` | 18:33:37Z |
| `klt-sim-67ec03637b13` | `sf/4.500V/27C/params:iload=0.05` | 18:34:54Z |
| `klt-sim-e3e3303e4fe3` | `sf/4.500V/125C/params:iload=0.05` | 18:35:08Z |
| `klt-sim-f28e165c9f43` | `sf/4.500V/125C/params:iload=0.5` | 18:36:08Z |
| `klt-sim-ea4f046c055b` | `sf/5.000V/-40C/params:iload=0` | 18:36:09Z |
| `klt-sim-05281c09efbf` | `sf/5.000V/-40C/params:iload=0.05` | 18:35:32Z |
| `klt-sim-433f6e82e338` | `sf/5.000V/-40C/params:iload=0.5` | 18:44:26Z |

The 1 interrupted jobs were reclaimed by Spot at about 18:37Z, 30 min into their run. The client does not relaunch an interrupted job, and `klt sim --cancel` cannot close one (`batch_cancel_nothing_to_cancel`: no live instance, nothing written). The fleet's scheduled `reconcile --apply` (every 2 h) relaunches an interrupted job from scratch, retrying it on every pass for about 7.5 h, so each id is `running` again, `done`, or still waiting for that pass. Read every id before a resume and branch on what it says:

- `running`: wait. `--resume` re-dispatches a running shard as a new job and the relaunch is billed twice.
- `done`: nothing to do; the resume harvests it.
- still `interrupted`: reconcile has not passed since the reclaim. Waiting for it costs nothing (the resume would re-dispatch that unit first and reconcile would then relaunch the old job too: the same unit twice). A session that cannot wait may resume anyway; the map then points at the new job and the old relaunch is ignored, at most 1 units of duplicate fleet time.

    klt-sim-f637e7e5ff8b
    klt sim --job-status <job-id> --format json

| job | unit | launched (UTC) | interrupted (UTC) |
|---|---|---|---|
| `klt-sim-f637e7e5ff8b` | `fs/5.500V/125C/params:iload=0.05` | 18:35:07Z | 18:37:47Z |

A relaunch reconcile completes is done by about 2026-12-27T21:36Z at the latest (interrupted + 2 h + 3300 s + boot).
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
- 2026-12-21T06:35Z to 2026-12-21T09:18Z, host loom-crew-6 (step
  `step-builder-69-1797834637`), same outdir as the session before it (raw
  files kept). Two `--resume` windows (06:35Z-06:59Z, 07:50Z-08:45Z) with a
  read-only wait between them for the 12 in-flight jobs to finish, then one
  `--attach --collect-partial` pass cut at 150 s by its own cap (09:16Z).
  96 collected, 7 launched, 32 pending. The 4 shards the previous handoff
  listed as interrupted were re-dispatched by the first window under new job
  ids (reconcile had relaunched each at 02:41Z and Spot reclaimed it again
  within 125-1244 s; nothing had relaunched them for 3.8 h). Their old ids
  `klt-sim-88b639331ee5`, `klt-sim-67cd94df6354`, `klt-sim-ea007b4d67b5`,
  `klt-sim-da3461927baa` are orphans: ignore anything they produce. All four
  units are collected under the new ids.
- The fleet was busy (other sweeps at 11 jobs): most launches met
  `batch_no_capacity` first and went through at 0.4-0.6 launches a minute, so
  a fresh wave took 15-25 min to fill. Two Spot reclaims this session
  (`klt-sim-d4f82f4bdb25` 08:45Z, `klt-sim-e83cc7fdb117` about 09:17Z).
- Windows cost nothing when each SIGINT lands after the client has filled the
  slots and the next `--resume` starts once every in-flight job is terminal.
- `poll.py` treats `interrupted` as terminal for `--wait`: a reclaimed job is
  re-dispatched by the next `--resume`, so there is nothing to wait for.
- 2026-12-27T16:29Z to 18:51Z, host loom-crew-4 (step `step-builder-69-1798388644`), map-only resume into an empty
  outdir. One client invocation for the whole step (run under `timeout -s INT` with a hard
  cap inside the session's budget). The harvest took the 7 launched shards the 2026-12-21
  handoff listed (all `done`). The fleet was over-subscribed throughout (above): 6 launched in
  the first 75 min, then the 18:33Z capacity retry pass landed 13 at once as other sweeps'
  jobs ended; 109 collected at the end, 13 left running, 13 submitted and refused on capacity,
  0 never submitted. One Spot reclaim (`klt-sim-f637e7e5ff8b`, about 18:38Z). Nothing ran
  locally. **klt 0.10.14 did not exit on SIGINT (twice) or SIGTERM with 13 shards running:**
  it sat in a futex wait with its 13 poller threads, so it was SIGKILLed at 18:50Z; the map
  (last write 18:44Z) and checkpoint were already durable, the partial report was not
  rewritten, and the fleet jobs were unaffected. (The in-run harvests are not in
  `checkpoint.json`, only in the map; a resume re-attaches those 6 from S3, about a minute.)
