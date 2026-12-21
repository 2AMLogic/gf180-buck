# Work Plan

Roadmap generated from GitHub label state by the Guide role. Only the region
between the markers is machine-generated.

**Note on holds:** the priority, proposal, and epic sections below list label
membership regardless of holds. An entry there may still carry a hold label
(`loom:blocked`, `loom:operator`, and others) and is not takeable work.
`## Ready` is the only hold-filtered queue; check an issue's labels, not its
placement in this document, before starting on it.

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T16:31:06Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#350**: feat(sim): install the pinned simulation PDK with sim/setup-pdk.sh *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#82**: Diagnose closed-loop non-regulation: no switched unit passes the §0.4 settled test (R4 fail, blocks R12/R13/R2/R14 grading) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#59**: T1 item 5c: load-step bench and averaged-model cross-check (R12, R13b/c) as klt sim envelopes *(held)*
- **#62**: Draw device-level layout for the control blocks (gate_drive, osc_ramp, pwm_comp, soft_start, ocp_sense, compensator) *(held)*
- **#69**: T1 item 5b remainder: run the R2 / R14 C-full grid (135 units at 100 ps) on the fleet
- **#96**: Remove 600-line buck_top_kelvin.spice copy: 6-line delta from buck_top.spice *(held)*
- **#109**: Lay out gate_drive and connect GH/GL to the power-stage gate buses (first split of #62) *(held)*
- **#111**: Lay out osc_ramp, pwm_comp, soft_start, ocp_sense, compensator and route the control strip (second split of #62) *(held)*
- **#123**: Resize gate_drive final stages MP_HG5/MP_LG5: 0.189 um fingers below the 0.30 um Dualgate COMP minimum (r7-q53) *(held)*
- **#345**: sim/env.sh refuses the PDK revision fleet workers ship, so local evidence cannot be regenerated there
- **#356**: klt pin (0.9.0) no longer matches the fleet runner (0.10.0): every batch grid fails with batch_runner_version_mismatch

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#69**: T1 item 5b remainder: run the R2 / R14 C-full grid (135 units at 100 ps) on the fleet

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#173**: design/averaged/records: six committed records re-inline a byte-identical 3404-line payload (24,669 of design/'s 29,098 lines)
- **#271**: Share the switch-node ringing guard between clock extraction and R7 grading
- **#298**: Simplify stressmeas.py redundant waveform scans, bisect dead_time slicing, and dead test locals
- **#345**: sim/env.sh refuses the PDK revision fleet workers ship, so local evidence cannot be regenerated there
- **#356**: klt pin (0.9.0) no longer matches the fleet runner (0.10.0): every batch grid fails with batch_runner_version_mismatch

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#350**: feat(sim): install the pinned simulation PDK with sim/setup-pdk.sh — closes #345 *(held: champion ratification hold)*
- **#360**: docs: refresh the roadmap to 2026-12-21

## Proposed

Issues carrying `loom:curated`.

- **#5**: Track the gap to T1 (klayout-tools design-evidence-tiers.md) *(curated)* *(held)*
- **#23**: T1 item 3 (DRC clean): klt drc on the buck GDS plus the PDK-native 30 kA MetalTop rule family, coverage disclosed *(curated)* *(held)*
- **#24**: T1 item 4 (LVS clean): klt lvs of the buck layout against its schematic netlist *(curated)* *(held)*
- **#26**: T1 item 6 (Monte Carlo): classify the statistical rows and produce klt yield evidence for R4 (and any other matching-dependent row) *(curated)* *(held)*
- **#69**: T1 item 5b remainder: run the R2 / R14 C-full grid (135 units at 100 ps) on the fleet *(curated)*
- **#82**: Diagnose closed-loop non-regulation: no switched unit passes the §0.4 settled test (R4 fail, blocks R12/R13/R2/R14 grading) *(curated)* *(held)*
- **#109**: Lay out gate_drive and connect GH/GL to the power-stage gate buses (first split of #62) *(curated)* *(held)*
- **#123**: Resize gate_drive final stages MP_HG5/MP_LG5: 0.189 um fingers below the 0.30 um Dualgate COMP minimum (r7-q53) *(curated)* *(held)*
- **#173**: design/averaged/records: six committed records re-inline a byte-identical 3404-line payload (24,669 of design/'s 29,098 lines) *(curated)*
- **#274**: Run the PR 273 item 9 attestation on a batch-enabled worker *(curated)* *(held)*
- **#302**: Complete item 9 signoff for the waveform grader on feature/issue-300 *(curated)* *(held)*
- **#309**: Run the PR 305 item 9 cold start on a batch-enabled worker *(curated)* *(held)*
- **#345**: sim/env.sh refuses the PDK revision fleet workers ship, so local evidence cannot be regenerated there *(curated)*
- **#356**: klt pin (0.9.0) no longer matches the fleet runner (0.10.0): every batch grid fails with batch_runner_version_mismatch *(curated)*
- **#361**: manifests/test_roadmap_stamp.py hangs when stdin stays open: git hash-object --stdin inherits the caller's stdin *(curated)*

## Proposed (Architect / Hermit)

- **#362**: Characterize the soft-start follower at the chosen 1.50 V reference *(architect)*
- **#363**: Require exact corner coverage for a passing R2 or R14 grid record *(architect)*
- **#364**: Detect R14 gate overlap between consecutive waveform samples *(architect)*
- **#96**: Remove 600-line buck_top_kelvin.spice copy: 6-line delta from buck_top.spice *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 1 |
| Important | 9 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 7 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 2 |
| Curated | 15 |
| Architect / Hermit proposals | 4 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
