# Work Log

Chronological record of merged PRs and closed issues, newest first.
Maintained by the Guide role.

## Entries

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)

### 2026-12-29

- **PR #420**: chore(loom): resync installed Loom to v0.20.203
- **PR #418**: refactor(sim): simplify buckmeas.py waveform filtering, windowing and slicing
- **PR #417**: chore(loom): resync installed Loom to v0.20.200
- **PR #416**: chore(loom): resync installed Loom to v0.20.199
- **PR #408**: test(drc): negative control for the native 30 kA deck (#404)
- **PR #415**: Measure the closed-loop clock bias of the bench solver settings (R7, f_min_condition)
- **Issue #300** (closed): Simplify buckmeas.py: lazy lowpass and single windowing in load_step_pair, bisect crossings/R11 slicing, and dead locals
- **Issue #302** (closed): Complete item 9 signoff for the waveform grader on feature/issue-300
- **Issue #404** (closed): Run a negative control on the native 30 kA DRC deck
- **Issue #410** (closed): osc_ramp simulated frequency is time-step sensitive; check the closed-loop R7 benches

### 2026-12-28

- **PR #407**: Propose which native-deck density findings belong to chip assembly (decision record 0013)
- **PR #411**: Standalone oscillator bench: R7 across corners (miss, 32/45 at one trim code)
- **PR #406**: Include the soft-start follower bench in the item 9 attestation
- **PR #402**: chore(loom): resync installed Loom to v0.20.196
- **PR #350**: feat(sim): install the pinned simulation PDK with sim/setup-pdk.sh
- **PR #401**: Verify averaged-model record dedupe on the batch fleet and commit the first runs.jsonl row
- **PR #246**: feat: write a full averaged-model record only for a new results_sha256
- **PR #273**: refactor(sim): share one Schmitt-guarded switch-node detector between R7 and the bench clock
- **Issue #274** (closed): Run the PR 273 item 9 attestation on a batch-enabled worker
- **Issue #403** (closed): Propose which native-deck density findings apply to the buck block and which belong to chip assembly
- **Issue #405** (closed): Measure the oscillator frequency across corners with a standalone bench (row R7)
- **Issue #372** (closed): Include the soft-start follower bench in the item 9 attestation
- **Issue #345** (closed): sim/env.sh refuses the PDK revision fleet workers ship, so local evidence cannot be regenerated there
- **Issue #173** (closed): Verify averaged-model record dedupe on the batch fleet and commit the first runs.jsonl row
- **Issue #271** (closed): Share the switch-node ringing guard between clock extraction and R7 grading

### 2026-12-27

- **PR #399**: chore(loom): resync installed Loom to v0.20.193

### 2026-12-26

- **PR #397**: test: remove the ROADMAP stamp distance warning
- **PR #396**: chore(loom): resync installed Loom to v0.20.187
- **Issue #390** (closed): Drop the warn-only ROADMAP stamp-distance check, keep the stamp ancestry assertion
- **PR #394**: chore(loom): resync installed Loom to v0.20.186

### 2026-12-25

- **PR #393**: chore(loom): resync installed Loom to v0.20.184
- **PR #369**: fix(sim): gate R2/R14 pass on exact corner coverage
- **Issue #363** (closed): Require exact corner coverage for a passing R2 or R14 grid record
- **PR #389**: fix(layout): clear the in-block native 30 kA DRC findings
- **PR #387**: test: check hygiene[] against pinnedPaths without parsing Loom role prose
- **Issue #385** (closed): Fix the native 30 kA DRC violations drawn by layout/gen_layout.py (via-array spacing, trunk slots, dualgate)
- **Issue #378** (closed): Simplify the Guide staging-pin test: check config against hygiene[] without parsing Loom role prose

### 2026-12-24

- **PR #382**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #381**: test: replace gate-bus test's checker-copy helpers with _ref_cuts
- **Issue #380** (closed): Gate-bus layout test: use the existing _ref_cuts oracle instead of a copy of check_layout's bbox helpers
- **PR #305**: perf(sim): drop redundant scans in stressmeas peaks and dead time
- **PR #357**: chore: move the klt pin to 0.10.0 and regenerate signoff evidence
- **Issue #309** (closed): Run the PR 305 item 9 cold start on a batch-enabled worker
- **Issue #298** (closed): Simplify stressmeas.py redundant waveform scans, bisect dead_time slicing, and dead test locals
- **Issue #356** (closed): klt pin (0.9.0) no longer matches the fleet runner (0.10.0): every batch grid fails with batch_runner_version_mismatch

### 2026-12-22

- **PR #375**: chore(loom): resync installed Loom to v0.20.165
- **PR #373**: chore(loom): resync installed Loom to v0.20.164

### 2026-12-21

- **PR #370**: feat(sim): characterize soft-start follower at the 1.50 V reference
- **Issue #362** (closed): Characterize the soft-start follower at the chosen 1.50 V reference
- **PR #368**: fix: detect R14 gate overlap between waveform samples
- **Issue #364** (closed): Detect R14 gate overlap between consecutive waveform samples
- **PR #366**: fix: stop roadmap stamp test helpers reading the caller's stdin
- **Issue #361** (closed): manifests/test_roadmap_stamp.py hangs when stdin stays open: git hash-object --stdin inherits the caller's stdin
- **PR #360**: docs: refresh the roadmap to 2026-12-21
- **PR #359**: perf(sim): skip unused steady-state work in the R2/R14 collector
- **Issue #358** (closed): Skip unused steady-state calculations in the R2/R14 collector

### 2026-12-19

- **PR #352**: perf(sim): stream the rawgrade ASCII reader instead of holding the file
- **Issue #351** (closed): Stream rawgrade ASCII parsing to remove full-file intermediate allocations

### 2026-12-18

- **PR #348**: docs: use the envelope input hash for item 1
- **Issue #347** (closed): Correct item-1 manifest hash instructions in manifests/README.md
- **PR #346**: refactor: run klt netlist --check once per block in design/netlist.sh
- **Issue #344** (closed): Run klt netlist --check once per block in design/netlist.sh

### 2026-12-17

- **PR #342**: Bump Repo Skills 0.26.1 -> 0.29.20

### 2026-12-16

- **PR #341**: chore(loom): resync installed Loom to v0.20.144
- **PR #340**: chore(loom): resync installed Loom to v0.20.136

### 2026-12-13

- **PR #339**: chore(loom): resync installed Loom to v0.20.125

### 2026-12-10

- **Issue #332** (closed): design/averaged/extract.py: ngspice_banner and ngspice come from different runner-report fields, with no consistency check

### 2026-12-08

- **PR #336**: chore(loom): resync installed Loom to v0.20.112

### 2026-12-07

- **PR #334**: chore(loom): resync installed Loom to v0.20.108
- **PR #333**: fix(averaged): quote the runner's ngspice banner, refuse mismatches
- **Issue #328** (closed): Take the averaged-model fleet grid out of sim/cold-start.sh: item-9 re-attests park PRs on a batch-enabled worker for a result unchanged in 36 runs
- **PR #331**: refactor(sim): take the averaged grid out of the item-9 cold start
- **PR #330**: chore(loom): resync installed Loom to v0.20.103
- **PR #327**: chore(loom): resync installed Loom to v0.20.101

### 2026-12-06

- **PR #325**: chore(loom): resync installed Loom to v0.20.100
- **PR #323**: chore(loom): resync installed Loom to v0.20.92

### 2026-12-04

- **Issue #263** (closed): Decide whether to opt README.md into guide.docsMaintenance.pinnedPaths (Loom v0.20.65 capability, currently unused)
- **PR #321**: chore: exclude README.md from Guide docs staging via pinnedPaths
- **PR #320**: chore(loom): resync installed Loom to v0.20.87
- **Issue #255** (closed): Docs-staging tripwire names the wrong anchor when the stage_docs_paths() parse fails
- **PR #318**: chore(loom): resync installed Loom to v0.20.86
- **PR #316**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **Issue #304** (closed): Skip duplicate dead_time scan and GATE_VECTORS check in sim/device-stress/collect.py
- **PR #307**: perf(sim): reuse device-stress dead time and rawgrade's vector check
- **Issue #293** (closed): Parse each device-stress waveform once when grading R2 and R14
- **PR #296**: perf(sim): grade device-stress settling from the collector's own parse of the waveform
- **Issue #295** (closed): Grade each steady-state step-gate fixture once across row assertions
- **PR #297**: test(sim): share one grade per steady-state step-gate combination
- **Issue #292** (closed): Simplify per-polygon Region loops and duplicate mutant harness in layout/check_layout.py and layout/test_layout.py
- **PR #294**: perf(layout): index cut bboxes in check_layout, dedupe test harness

### 2026-12-02

- **PR #285**: refactor: simplify Metal3 slotting and trim unused layout data
- **Issue #283** (closed): Remove false TAIL_PAD_FREE pad-slot scaffolding and unread leftovers from layout/gen_layout.py (GDS unchanged)
- **PR #281**: refactor(sim): consolidate report_env, test loader, drop dead code
- **Issue #279** (closed): Route soft-start and device-stress report provenance through recordkit.report_env, share one test collector loader, and drop dead collector helpers
- **PR #269**: feat(sim): gate the buck-ideal record write on the evidence fields
- **Issue #257** (closed): Gate the sim/buck-ideal record write: 25 of 27 records carry byte-identical evidence
- **PR #267**: refactor: drop the never-invoked CLI from sim/lib/rawgrade.py
- **Issue #261** (closed): Remove the never-invoked CLI from sim/lib/rawgrade.py (no caller in any commit; misnames itself grade.py)

### 2026-11-24

- **PR #250**: docs: record native 30 kA DRC run on klt main, item 3 unmet

### 2026-11-23

- **PR #247**: chore: stop tracking generator-local buck.info.json
- **Issue #159** (closed): Stop tracking layout/buck.info.json and generate test metadata in a temporary directory
- **PR #242**: refactor(sim): single-source the batch capacity wait in genkit
- **Issue #181** (closed): Single-source the batch capacity wait in genkit.BATCH: nine generated requests carry none, three mechanisms solve it
- **PR #239**: feat(sim): gate the smoke record write on the evidence fields
- **Issue #180** (closed): Gate the sim/smoke record write: 5 of 6 records carry a byte-identical result block

### 2026-11-19

- **PR #234**: feat(sim): record sharded-batch provenance and the resolved backend in sim records
- **Issue #232** (closed): Record sharded-batch provenance and the resolved backend in sim records
- **PR #231**: docs: record full C-full soft-start and current-limit envelopes (R15, R16, R6)
- **Issue #60** (closed): T1 item 5d: soft-start and current-limit benches (R15, R16) as klt sim envelopes
- **PR #229**: test: accept either klt diagnostic for a malformed-measurements report
- **Issue #227** (closed): Make the malformed-measurements test pass with both klt diagnostics

### 2026-11-18

- **PR #224**: ci: add merge_group trigger to the signoff workflow
- **Issue #223** (closed): Merge queue: add the merge_group trigger to the required-check workflow(s)

### 2026-11-17

- **PR #219**: chore(loom): resync installed Loom to v0.19.1306

### 2026-11-16

- **PR #215**: chore(loom): resync installed Loom to v0.19.1302
- **PR #212**: fix(sim): key-presence coverage gate and a coerced klt message
- **Issue #211** (closed): corner_matrix_check: a falsy or non-string klt envelope message bypasses or crashes the coverage gate
- **Issue #214** (closed): Guide WORK_PLAN regeneration is non-atomic: sections disagree about label state within one commit
- **PR #210**: fix(sim): bound the corner_matrix refusal message a record commits
- **Issue #209** (closed): Bound the corner_matrix refusal message a collector writes into an append-only record

### 2026-11-15

- **PR #208**: feat: gate each bench collector on corner-matrix coverage of the handed report
- **Issue #202** (closed): Wire `klt corner-matrix check --report` into each bench collector: carry the coverage verdict in the committed record
- **PR #205**: test: fail a ROADMAP.md stamp off main, warn on doc-excluding drift
- **Issue #199** (closed): ROADMAP.md header-sha staleness is invisible until review: consider a CI ancestry/age check
- **PR #195**: docs: refresh ROADMAP to a13150c, drop volatile per-PR review state
- **Issue #190** (closed): ROADMAP.md carries per-PR review states that rot within a day: refresh, and drop the volatile fields
- **PR #204**: fix(layout): keep the gate buses clear of the body-tie Metal2; propagate net Metal2 outside the array box
- **Issue #201** (closed): Power-stage gate buses are shorted to their body-tie Metal2 (GH→VIN, GL→GND): 3.9 um^2 of shared Metal2 each
- **PR #198**: fix(layout): clip straps and cuts to the row extent; span the LS gate strap
- **Issue #182** (closed): Clear the 1260 orphan Via1 cuts in the power-stage strap arrays (build_array row/strap extent mismatch)
- **PR #197**: docs: add static hold caveat to WORK_PLAN preamble
- **Issue #194** (closed): WORK_PLAN.md renders no Blocked section, so a loom:blocked issue appears as takeable Important work
- **PR #196**: fix(sim): device-stress R2/R14 read the spec 0.4 whole-run step gate
- **PR #191**: docs: correct README status to the verdict of record (4/11 T1) and re-attest item 10
- **Issue #177** (closed): README status is stale: says 1 of 11 T1 items and "nothing is designed yet"; the verdict of record is 4 of 11
- **Issue #170** (closed): sim/device-stress/collect.py computes the spec 0.4 step flag but no verdict reads it (R2, R14)
- **PR #192**: fix(sim): R13(c) counts every withheld unit by reason, not just step violations
- **PR #188**: feat(sim): keep the fleet runner's klt provenance in every bench record
- **PR #185**: test: tripwire docs staging set against evidence-pinned hygiene files
- **PR #175**: docs: roadmap as of 2026-11-13
- **Issue #186** (closed): recordkit.REMOTE_FIELDS drops the fleet runner's klt version from every bench record
- **Issue #174** (closed): Guide docs maintenance stages README.md, which is evidence-pinned in item 10: any README edit produces an unmergeable docs PR that stalls the docs pipeline
- **Issue #171** (closed): R13(c) silently drops no-waveform and unlocked-clock units from its table (the row can read pass on a smaller set)
- **PR #187**: docs(layout): cite klayout-tools#4002 as the live native-deck dependency
- **Issue #178** (closed): layout/drc/README.md cites closed klayout-tools#5091 as the live upstream blocker; the deck-subset ticket is #4002
- **PR #167**: feat(sim): gate R16, R12, R13 and the steady-state rows on the spec 0.4 max-step rule
- **Issue #161** (closed): Gate R16, R12 and the steady-state rows on the spec 0.4 max-step rule, with a decision record

### 2026-11-14

- **PR #184**: fix(layout): enclose body-tie Via2 arrays in Metal2 via the Metal2/trunk intersection
- **Issue #176** (closed): Clear the 20 metal2.enclosing.via2.1 findings in the power-stage layout generator
- **PR #183**: refactor: consolidate design/averaged onto sim/lib record plumbing and axes
- **Issue #169** (closed): Consolidate design/averaged onto sim/lib: it re-implements recordkit and re-declares the P-T tolerance box
- **PR #166**: sim: wait 600 s for fleet capacity on the averaged grid's batch submit
- **Issue #162** (closed): design/averaged/run.sh submits its batch grid with no capacity wait, so a re-attest fails on a busy fleet
- **Issue #179** (closed): README layout block omits manifests/: fix it in a PR that also re-attests T1 item 10
- **PR #168**: chore(attest): pin ngspice 47 and state that inventory pins are unverified
- **Issue #165** (closed): Item 9 inventory and sim/README pin ngspice 46, but the dispatch hosts now produce records with ngspice 47
- **PR #160**: refactor: move the item 9 inventory and envelope under manifests/
- **Issue #154** (closed): Move the item 9 inventory and envelope into manifests/: attest/ and evidence/ are one-file top-level directories

### 2026-11-13

- **PR #163**: refactor(sim): single-source the step rule, SW clock and no-waveform guard in sim/lib
- **Issue #152** (closed): Single-source the spec 0.4 step rule, the 41-cycle clock guard and the no-waveform unit guard in sim/lib (hand-copied into 3-5 collectors)
- **PR #158**: refactor(sim): share one closed-loop bench harness across the five benches
- **Issue #151** (closed): Extract the bench harness copied into five sim bench.spice decks into one shared include
- **PR #156**: docs: scope the sim/README cold-start claim to the three benches it runs
- **Issue #153** (closed): Correct the cold-start 'every shipped bench' claim: sim/cold-start.sh runs 3 of the 6 attested runners
- **Issue #157** (closed): Correct the sim/cold-start.sh header comment at the next item 9 re-attestation

- **PR #150**: test: run layout/test_layout.py in CI as a generator-vs-GDS drift guard
- **Issue #143** (closed): Wire or remove orphan layout/test_layout.py: no CI, script, or doc runs it
- **PR #147**: refactor: drop unread assignments and no-op statements from layout scripts
- **Issue #144** (closed): Remove dead statements from layout/check_layout.py and layout/gen_layout.py (~25 lines, GDS unchanged)
- **PR #148**: feat: run the real unit tests from package.json test/check:ci and in CI
- **Issue #145** (closed): Wire package.json test/check:ci to the real unit tests: placeholders echo 'No tests configured' and exit 0

### 2026-11-12

- **PR #140**: Bump Repo Skills 0.25.10 -> 0.26.1
- **PR #137**: refactor: share one threshold-crossing helper, drop rawgrade temp-file round trip
- **Issue #135** (closed): Consolidate three duplicate threshold-crossing helpers in sim/lib and drop rawgrade temp-file round trip

### 2026-11-11

- **PR #136**: docs: correct DR-0008 1.25 V node-high margin and add errata
- **Issue #133** (closed): DR-0008 §3 table: 1.25 V row quotes the low-corner node as node-high
- **PR #132**: docs: add DR-0008 moving error-amplifier common mode to 1.50 V
- **Issue #131** (closed): Move the error amplifier's input common mode into the op-amp's 1.20-2.70 V range (reference and divider change)

### 2026-11-07

- **PR #126**: sim(dead-time): re-grade sf/125 C overlap at the corner Vth, record decision 0007
- **PR #125**: sim(dead-time): add PVT corner grid and record for MP_HG5/MP_LG5 finger change
- **PR #124**: fix(gate_drive): split MP_HG5/MP_LG5 into 15 fingers to clear comp.width.mv.1
- **PR #121**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #118**: docs(layout): record native 30 kA DRC abort on klt 0.9.1 and KLayout 0.30.12
- **PR #117**: feat: add netlist finger-width and gate-length pre-check
- **Issue #116** (closed): Add a netlist geometry pre-check: finger width (W/nf) and L against gf180mcu minimums
- **Issue #101** (closed): Remove 250-line literal PWL table from bench_ss77_dense.spice: a one-line PULSE does the same
- **Issue #23** (open, item 3 unmet): native 30 kA DRC re-run on klt 0.9.1 + KLayout 0.30.12 aborts in the PDK `mslot.rb` (`metal4_drawn` on a 3LM stack); evidence in `layout/drc/README.md`; friction filed as klayout-tools#5091

### 2026-11-05

- **Issue #29** (closed): T1 item 9 (testbenches shipped): testbench inventory and klt signoff --attest 9 envelope
- **PR #113**: feat: attest T1 item 9 testbenches with a single cold-start command
- **PR #112**: docs(layout): record curated DRC run on buck.gds and blocked native 30 kA deck
- **Issue #22** (closed): T1 item 2 (layout): buck GDS with power-path widths and via counts per the R18 electromigration budget

### 2026-11-04

- **PR #107**: chore: remove unreferenced steady-state long-probe sim request
- **PR #105**: docs: add errata E4 to control-rail record 0003
- **Issue #106** (closed): Remove orphan sim/steady-state/request_long_probe.json
- **Issue #103** (closed): Control-rail record 0003: wording and accounting follow-ups from the #46 key reviews
- **PR #46**: docs: add errata to control-rail record for rcosc cite, pass device, sibling Iq
- **Issue #45** (closed): spec: §2.1 gf180-rcosc supply window cite (2.97-3.63 V) disagrees with rcosc's Supply row (3.0-3.6 V); §1 thick-oxide list omits the pass device

### 2026-11-03

- **PR #99**: docs: trace the R15 drawdown to a lost PWM latch set and read the OCP trip at 0.407 A at a hot corner
- **PR #98**: docs: record R16 ramped-load trip probe reading 0.554 A at the typical corner (partial)
- **PR #97**: docs: trace on-time termination to the OCP trip at 0.565 A and raise decision 0005 (partial)
- **PR #95**: docs: record operator ruling to source a >= 8 MHz error amplifier from gf180-opamp
- **Issue #77** (closed): Diagnose R15/R16 failures at many corners seen in the partial soft-start and current-limit benches

### 2026-11-02

- **PR #94**: docs: record 3.6 ohm probe showing a fixed 0.563 A on-time termination
- **PR #93**: docs: record R15 single-corner probe at the 3.6 ohm load (partial)
- **PR #90**: docs: record R15 single-corner probe with kelvin control return and non-limiting error amp (partial)
- **PR #89**: refactor: move load-step collector and generator onto sim/lib recordkit and genkit
- **PR #88**: docs: diagnose closed-loop non-regulation as error-amp GBW instability (partial)
- **PR #87**: docs: record kelvin control-return probe for closed-loop non-regulation (partial)
- **PR #86**: docs: record die-ground-referenced R15 probe showing vc/out excursions are a bench artifact
- **PR #85**: docs: record partial diagnosis of closed-loop non-regulation (die-ground bounce)
- **Issue #81** (closed): Finish #74 dedupe: move sim/load-step collector and generator onto sim/lib recordkit/genkit
- **PR #80**: docs: record single-corner R15 start-up probe and partial diagnosis
- **PR #79**: refactor: share sim record and request-generator plumbing in sim/lib
- **Issue #74** (closed): Dedupe sim collector and request-generator plumbing into sim/lib
- **PR #68**: sim: add load-step bench, step-pair grading and R13(c) cross-check
- **PR #76**: sim: add soft-start and current-limit benches with partial R15/R16 records
- **Issue #58** (closed): T1 item 5b: device-stress and dead-time benches (R2, R14) as klt sim envelopes
- **PR #72**: sim: grade device-stress completeness against the full 135-unit grid
- **Issue #71** (closed): device-stress collect.py: ctyp (3-unit) set can read R2/R14 'pass', contradicting README
- **PR #70**: sim: add R2 device-stress and top-level R14 benches with a C-typ fleet record
- **PR #66**: sim: add steady-state bench on buck_top with first C-full record
- **Issue #57** (closed): T1 item 5a: steady-state switched bench (R4, R6, R7, R8, R11, pre-layout R9/R10) as klt sim envelopes

### 2026-11-01

- **PR #64**: chore: remove duplicate design/xschemrc and document netlist.sh
- **PR #63**: feat: generate power-stage GDS with EM-budgeted slotted Metal3 trunks
- **Issue #52** (closed): Consolidate duplicate xschemrc files and netlisting recipes under design/
- **PR #56**: feat: scale VREF_SS to 0.6 V with a 1:1 divider in buck_top and add reference smoke
- **Issue #53** (closed): VREF_SS ceiling (1.2 V) vs compensator Vref (0.6 V) mismatch at the top level
- **Issue #21** (closed): T1 item 1 (design sources): transistor-level buck schematics (power stage, gate drive with dead time, PWM, soft start, current limit) and derived netlists with item-1 attestation
- **PR #54**: feat: add compensator and top-level schematics, attest T1 item 1
- **Issue #35** (closed): T1 item 1d: type-III network, top-level schematic, netlists and item-1 attestation
- **PR #49**: feat: controller schematics and netlists for oscillator, PWM, soft start and Ron-sense OCP
- **Issue #34** (closed): T1 item 1c: controller schematics (oscillator/ramp, PWM comparator, soft start, Ron-sense current limit)
- **PR #50**: docs: record 162-point averaged loop-gain sweep run on the batch fleet
- **Issue #17** (closed): design: averaged power-stage model and type-III compensator with AC loop-gain sweep over P-T tolerances (R13a, T1 item 1)
- **PR #48**: feat: power-stage and gate-drive schematics with dead-time smoke
- **Issue #33** (closed): T1 item 1b: power-stage and gate-drive schematics with dead time (HS/LS, level shift)
- **PR #37**: docs(spec): record the 3.3 V control-rail decision
- **Issue #32** (closed): T1 item 1a: record the 3.3 V control-rail choice (residual 3)
- **PR #43**: Bump Repo Skills 0.24.7 -> 0.25.1

