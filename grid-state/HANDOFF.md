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

- One unit is 2800-2950 s of `runtime_s` on the fleet (about 48 min wall with
  boot and upload), whatever the corner, against `timeout_s` 3300. So the grid
  is about 110 fleet-hours: at 12 in flight that is 9-11 h, and the shared vCPU
  budget held 4-10 of the 12 slots on `batch_no_capacity` for most of the first
  hour. Budget four to five 3-hour sessions, not two.
- A raw is about 165-173 MB per unit (22 GB for the grid); the S3 download on
  collect took 35 s for 8 shards.
- `collect.py` grades about 3.5 s per unit: 8-10 min for the full grid.
- Map-only recovery is verified, not assumed: at 22:48Z a copy of
  `batch-shards.json` in an otherwise empty directory, `--attach <map>
  --collect-partial`, harvested all 8 finished shards and wrote a partial report
  in 35 s. `klt corner-matrix check --report` on it reads `coverage_complete:
  true` with the unrun units under `not_simulated`; the finished report needs
  `complete: true` and an empty `not_simulated`.
- First 8 units (typical, 4.5 V, all three loads): klt `pass` (ran to a
  verdict), R2 `fail` (SW min -1.3 to -3.3 V against -0.7 V; worst terminal
  5.9-9.8 V against 6.0 V) and R14 `fail` (overlap above zero on all 8), seven
  of eight unsettled under spec 0.4. Recorded here only as a expectation for
  the full grid: the records are the evidence, nothing here is a result.

## Session log

See `git log` of the state branch; each commit is one session's last map.
- 2026-12-19T21:47Z, host loom-crew-8 (step `step-builder-69-1797716411`): first
  launch, `--resume` live from the start, cold start (no earlier map on any
  host). 8 shards launched at once; the rest met `batch_no_capacity` (fleet at
  288 of 224 vCPU shared with other sweeps) and launched as capacity freed.
