# layout/drc: DRC evidence for T1 item 3 (issue #23)

**Item 3 is NOT met.** The curated deck is clean, and the native 30 kÅ deck, run
on the pinned release `0.10.0`, reports six findings, all die-level density rules
(`M1.4`, `M2.4`, `M3.4`, `MT30.7`, `PL.8`, `DCF.1b`, one each). Decision
record 0001 section 8 item 7 assigns `MT30.7` to chip assembly.
[Decision record 0013](../../spec/decision-records/0013-density-rule-scope.md)
**proposes** the same scope for the other five. That proposal awaits
ratification. [`density.py`](density.py) reproduces the five ratios.

The native negative control (2026-12-28, issue #404) flagged every planted
thick-metal violation under its rule id at its drawn box. The production run
on `buck.gds` reported zero findings for those rule ids. Rule execution on
`buck.gds` was unmeasured (`unmeasured_rule_execution`), so the control
establishes only how the deck handled the planted geometries.

## Run of record

```
uvx --from klayout-tools==0.9.0 --with "klayout==0.30.12" klt drc layout/buck.gds \
    --deck gf180mcu --pdk gf180mcuA --format json -o layout/drc/curated-gf180mcu.json
uvx --from klayout-tools==0.9.0 klt drc --check layout/drc/curated-gf180mcu.json   # status: match
```

| Field | Value |
|---|---|
| klt | 0.9.0 (`5dbbad05`), pip KLayout 0.30.12 (engine pinned with `--with` above) |
| Deck | curated `gf180mcu`, content hash `sha256:cf44de63f0a5b01c1d09c4d58e0535e990aa4b070bcaae17fd3a94a67a1d97e1` |
| Input | `layout/buck.gds`, `sha256:a0539752adca050bb285844fb83255aa10413a316516bcc26968ba4d79d21542` (equals the committed GDS) |
| Status | `clean`, 0 findings, `rule_counts` empty. The 20 `metal2.enclosing.via2.1` findings carried by the pre-#176 GDS are gone (`body_ties` derives the Via2 band from the Metal2 ∩ Metal3-trunk intersection, #176). The deck's enclosing rules cannot see a cut with *no* metal on either side of it — `metal1.enclosing.via1.1` and `metal2.enclosing.via1.1` both sat clean over 1260 cuts with no Metal1 below and 720 with no Metal2 above (klayout-tools#5737, blind in both directions) — so `layout/check_layout.py` asserts cut coverage geometrically in both directions: `VIA1`/`VIA2`/`CONTACT` against the metal below and `VIA1` against Metal2, `VIA2` against Metal3 above (the Via1 probes added by #182). The gate buses no longer run under the left body-tie strip (#201): the bus left edge derives from the tie's Metal2 extent plus `2 x metal2.space.1`, and `metal2.space.1` — among the 57 checked rules — polices the new clearance. DRC has no connectivity, so the gate-to-tie short itself is asserted by `layout/check_layout.py`'s net-level Metal2 propagation and `gen_layout.py`'s generation-time invariant, not by this deck. |

The `0.9.0` in the two commands above is the client of this run of record, not
the repository's signoff pin (0.10.0, issue #356). It is version-specific on
purpose: the curated `gf180mcu` deck content hash differs between the two
releases (`sha256:09232d1d451d53937b8796d243788049c5f3b124531b0d089f9e37b1fe1c5ea9`
in the 0.10.0 package), so `klt drc --check layout/drc/curated-gf180mcu.json`
under 0.10.0 exits 3 with `provenance.deck.content_hash` drifted while the
input hash still matches, and the 0.10.0 deck has not been qualified for this
design. Replay the record with 0.9.0 exactly as written; qualifying the layout
under a newer deck is #23.

## Coverage (verbatim from the report)

- `coverage.layers_in_stream_without_rules`: `36/10`, `42/3`, `42/10`, `998/0`, `999/0`. Note `42/3` is the `Metal3_Slot` mark.
- `coverage.deck_scope`: 10.4.2 MIM Option B; 10.7 DRC_BJT Mark Layer; 7.12 Contact; 7.13 Metaln; 7.14 Vian; 7.15 MetalTop; 7.4 Nwell; 7.5 Comp; 7.7 Poly2; 7.8 Nplus; 7.9 Pplus; 9.1 Bond Pad; EF; ESD; GR; MDN; MDP; OFFGRID; SB.
- `coverage.rules_skipped`: 69 rules, including `metaltop.width.1`, `metaltop.space.1`, `metaltop.ongrid.1`. Full list in the JSON.
- `coverage.unmodeled_rules` includes `MT30.1a` through `MT30.8` (17 ids; 210 unmodeled in total) and `MSLOT.1` through `MSLOT.8`.

So the curated deck enforces no `MT30.*`, wide-metal spacing or slotting rule on
this GDS (decision record 0001 section 5.2 still holds on klt 0.9.0).

## Native 30 kA deck: run of record (2026-12-25, issue #385)

```
uvx --from klayout-tools==0.10.0 --with "klayout==0.30.12" klt drc layout/buck.gds \
    --engine klayout --klayout-binary /usr/bin/klayout --pdk gf180mcuA \
    --format json -o layout/drc/native-30k-gf180mcuA.json     # exit 3: violations
```

| Field | Value |
|---|---|
| klt | 0.10.0 (`9152898a`, released), standalone KLayout 0.30.12 |
| Deck | PDK-native `gf180mcu.drc`, content hash `sha256:e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8`, open_pdks `f6eeac7d`, variant `gf180mcuA`, with klt's `gf180mcu_3lm_prelude.rb` |
| Input | `layout/buck.gds`, `sha256:a0539752adca050bb285844fb83255aa10413a316516bcc26968ba4d79d21542` |
| Status | `violations`, 6 findings: `M1.4`, `M2.4`, `M3.4`, `MT30.7`, `PL.8`, `DCF.1b`, 1 each |
| Report | [`native-30k-gf180mcuA.json`](native-30k-gf180mcuA.json), verbatim |
| Coverage | `known: false` (`unmeasured_rule_execution`): the report does not establish which rules ran to completion, so an absent rule id is not a measured pass |

The same command on the previous stream (`a7afbfe7...2106c3`) reported 600753
findings (third attempt, below). `layout/gen_layout.py` was changed for each of
the in-block ones:

| Rule | Was | Change |
|---|---|---|
| `V1.2b`, `V2.2b` | 77160, 523578 | via pitch 0.52 to 0.62 um (0.36 um space) |
| `MSLOT3.1` | 2 | staggered Metal3 slot rows now also slot the left end of the SW and GND trunks |
| `MT30.8` | 1 | the clipped last LS strap, which fit one via column only, is not drawn |
| `DV.8`, `PL.9` | 4, 2 | `Dualgate` encloses all row poly by 0.4 um |

`MT30.5` (0.12 um MetalTop enclosure of Via2) had no findings before, by the
placement of the old grid. The new pitch moved cuts to within 0.06 um of a
Metal3 strip end (290 findings on an intermediate stream), so the generator now
insets Via2 by 0.12 um explicitly.

`layout/check_layout.py` asserts the 4x4-or-larger via space from the GDS
(negative control in `layout/test_layout.py`); it fails on the previous stream.

## Native 30 kA deck: negative control (2026-12-28, issue #404)

`layout/drc/gen_negative_control.py` builds a small, deliberately violating
stream (`layout/drc/negative-control.gds`; `layout/buck.gds` is not touched):
one planted thick-top-metal violation per shape, each declared with the rule id
the deck should report and the um box it was drawn in. It was run once with the
run of record's command options and pins, and the report is committed:

```
python3 layout/drc/gen_negative_control.py     # writes the GDS, prints its sha256 and the plants
uvx --from klayout-tools==0.10.0 --with "klayout==0.30.12" klt drc layout/drc/negative-control.gds \
    --engine klayout --klayout-binary /usr/bin/klayout --pdk gf180mcuA \
    --format json -o layout/drc/native-30k-negative-control.json     # exit 3: violations
python3 -m unittest discover -s layout -p 'test_*.py'     # layout/test_negative_control.py, as CI does
```

| Field | Value |
|---|---|
| klt, deck, PDK | As the run of record above: klt 0.10.0 (`9152898a`), standalone KLayout 0.30.12, deck content hash `sha256:e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8`, open_pdks `f6eeac7d`, variant `gf180mcuA`, klt's `gf180mcu_3lm_prelude.rb` |
| Input | `layout/drc/negative-control.gds`, `sha256:6a29a15e6ba1537374ce7dc16169b2124117e0ac9c780a9aa0861b32d45f3569` (the report's `provenance.input.content_hash`; the test rebuilds the GDS and checks both) |
| Status | `violations`, 77 findings under 16 rule ids |
| Report | [`native-30k-negative-control.json`](native-30k-negative-control.json), verbatim |
| Coverage | `known: false` (`unmeasured_rule_execution`), as on `buck.gds`; the control shows only that the planted geometries are flagged |

| Planted violation | Expected rule id | Findings in the planted box |
|---|---|---|
| 1.0 um wide Metal3 line | `MT30.1a` (min width 1.8) | 1 |
| 2.0 um wide Metal3 line with 1100 um edges | `MT30.1b` (2.2 past 1000 um) | 1 |
| two 5 um Metal3 lines 1.0 um apart | `MT30.2`, `MT30.3`, `MT30.4` (space 1.8) | 1 each, the same gap polygon |
| 2x2 Via2 array 0.05 um from the end of a 5 um Metal3 strip | `MT30.5` (enclosure 0.12) | 2 |
| Via2 0.15 um from the end of a 2.0 um Metal3 line | `MT30.6` (end-of-line enclosure 0.25) | 1 |
| 40 x 40 um Metal3 plate, no `Metal3_Slot` | `MSLOT3.1` (30 um slotting) | 1 |
| 6x6 Via2 array at 0.52 um pitch (0.26 um space) | `V2.2b` (0.36 in 4x4-or-larger arrays) | 60 |
| one Via2 in the middle of a Metal2/Metal3 patch | `MT30.8` (2x2 minimum) | 1 |

**Result: every planted violation is flagged under its rule id at its box. No
planted rule is "not shown to run"**: `NOT_SHOWN_TO_RUN` in the generator is
empty. `layout/test_negative_control.py` (CI, needs the `klayout` module, no
PDK) holds the committed report to that declaration. A marker counts for a
plant only if it lies in the plant's box (within 0.1 um) and its polygon, where
reported, covers part of that box. The test fails on a truncated marker list,
on a plant that is neither flagged at its box nor listed there, on a listing
whose rule the totals count, on a report made with other pins or on another GDS, on a generator that
no longer reproduces the committed GDS, and on any finding that is neither
planted nor die-level density. The six die-level density findings (`M1.4`,
`M2.4`, `M3.4`, `MT30.7`, `PL.8`, `DCF.1b`, one each over the whole extent) are
expected on a stream this sparse and are not planted. `MT30.8` fires once more
at the end-of-line plant, whose via is also a single top via over Metal2; the
declaration lists it there.

What the control adds to decision record 0001 section 5.2, from the deck code
(`rule_decks/metaltop_30k.rb`, `mslot.rb`, `via.rb` at `f6eeac7d`) and this run:

- `MT30.8` flags a single top via once lower metal is under it. The 0001 probe
  had no lower metal under its via, and the rule selects
  `top_metal.and(topmin1_metal)`, so it could not see that via. The
  "inconclusive" there is resolved: the rule runs and flags.
- `MT30.5` and `MT30.6` are enforced (0001: "coded (deck); not exercised").
- `MSLOT.1` is reported as `MSLOT3.1` on this variant.
- `V2.2b` only selects arrays whose merged footprint is at least 1.86 um on its
  short side (`with_bbox_min` after a 0.2 um size). A 4x4 array at 0.52 um
  pitch spans 1.82 um and is not selected (checked once on a scratch stream,
  not committed), which is why the plant is 6x6. The geometric 4x4-or-larger
  assertion in `layout/check_layout.py` stays the guard for small arrays.

Not exercised by the control: `MSLOT3.2` to `MSLOT3.9` (slot-mark geometry; it
draws no slot marks), `MT30.7` other than as the die-level density finding,
`V1.2b` (the same code path as `V2.2b`, on Via1), and `DV.8` / `PL.9`
(dualgate and poly, outside the thick-metal rules). The control shows that the
planted geometries are flagged on this klt and KLayout. It does not show that
any other rule ran to completion, or that a planted rule selects every
violating geometry (see the `V2.2b` 4x4 case above), so `coverage.known` stays
`false` and the zero findings on `buck.gds` stay just that.

## Native 30 kA deck: aborts (second attempt, 2026-11-06)

```
uvx --from klayout-tools==0.9.1 klt drc layout/buck.gds --engine klayout \
    --klayout-binary /usr/bin/klayout --pdk gf180mcuA --format json -o out.json
```

- klt 0.9.1, standalone KLayout 0.30.12 (>= the 0.30.9 floor, so the earlier
  `klayout_version_too_old` blocker is cleared). Input sha256 equals the committed GDS
  (`0d3d4c3a...66c0c`). Wall time about 85 s.
- The deck ran through the earlier decks, then exited 1 at `rule_decks/mslot.rb` with
  `undefined local variable or method 'metal4_drawn'` (`gf180mcu.drc:191`). `mslot.rb`
  uses `metal4_drawn` unconditionally and this variant is 3LM (no Metal4).
- Passing the variant's own defaults (`--deck-var metal_level=3LM --deck-var metal_top=30K`)
  gives the identical abort.
- klt refuses the partial report (it would need `--allow-deck-errors`). No report is
  committed: a partial report must not be counted as clean, and none of
  `metaltop_30k`, `density`, `mslot` is established as run to completion.
- Upstream friction filed: klayout-tools#5091 (also #4950 for the earlier binary gap;
  #4950 is closed — it delivered the pinned standalone-KLayout env). #5091 was closed
  `completed` on 2026-11-06; it delivered the structured abort cause with
  `decks_executed` and a 3LM documentation note, never a way to run the deck. At the
  time of this attempt, the live upstream dependency for running the native deck was
  **klayout-tools#4002** (make gf180mcu's native sign-off deck runnable from
  `klt drc --engine klayout`); it and the 3LM `mslot.rb` follow-ups (#6910 / #6916,
  PR #6956) have since closed — see the 2026-11-24 attempt below.

## Native 30 kA deck: completes on klt main, NOT clean (third attempt, 2026-11-24)

```
uvx --from "git+https://github.com/2AMLogic/klayout-tools@e41ef7a1eefe9c93e632cdd9a7a12896c1be3310" \
    --with "klayout==0.30.12" klt drc layout/buck.gds --engine klayout \
    --klayout-binary /usr/bin/klayout --pdk gf180mcuA --format json -o native.json
```

- klt `0.9.3.dev4930+ge41ef7a1eefe` (unreleased `main`; PyPI latest is 0.9.2, which still
  aborts), KLayout 0.30.12, open_pdks `f6eeac7d`, native deck `gf180mcu.drc` content hash
  `sha256:e7c7d2597890cfcb4cf0e5312f5652051a119fb3e1cc1772a6e5c04594bc65d8`, variant
  `gf180mcuA`, klt's `gf180mcu_3lm_prelude.rb` supplies the empty `metal4_drawn` that
  aborted earlier attempts (klayout-tools#6916, split from #6910, closed by PR #6956;
  klayout-tools#4002 / PR #4833 resolved the native main script earlier and was already in
  0.9.1/0.9.2 without fixing the 3LM `metal4_drawn` abort). Input hash equals the
  committed GDS (`a7afbfe7...2106c3`). `status: violations`, 600753 findings.
- Not committed: the JSON is 257 MB (600k findings, mostly one rule). It is reproducible
  with the command above.
- Rule counts: `V1.2b` 77160 and `V2.2b` 523578 (via space in 4x4-or-larger arrays,
  0.36 um), `DV.8` 4 and `PL.9` 2 (dualgate/poly, in `ROW_n_448` and `ROW_p_500`),
  `MSLOT3.1` 2 (30 um unslotted metal, Metal3 pads at x -12..128 um,
  y 32..94 and 235..297 um), `MT30.8` 1 (2x2 top-via array, bbox x 564.3..565.0 um,
  y 98..194.5 um), and die-level density rules `M1.4`, `M2.4`, `M3.4`, `MT30.7`, `PL.8`,
  `DCF.1b` 1 each (chip-assembly rules; MT30.7 is out-of-block per 0001 section 8 item 7).
- The deck's own coverage block is empty (`deck_scope`, `rules_skipped`,
  `layers_in_stream_without_rules` all `[]`; `coverage.unknown` names
  `unmeasured_rule_execution`), so it cannot be quoted as a disclosure; the curated block
  above remains the disclosure for that deck.
- Negative control not run at the time: a clean native result was then held to
  be the precondition. It was run on 2026-12-28 without one (issue #404, above):
  planted violations are checked by rule id and location next to the density
  findings, so a clean run is not needed for the control.

The in-block findings in this list are fixed; see the 2026-12-25 run of record
above.

## Acceptance criteria status

| AC | Status |
|---|---|
| Clean curated report, hashes match | Met (#176): `clean`, hashes above |
| Claim quotes coverage fields verbatim | Done above, for the record only |
| 30 kA family run to completion under pinned KLayout | Runs on released klt 0.10.0 but NOT clean: 6 density findings (run of record above); report coverage is `known: false` |
| Negative control on violating variant | Done (#404), native deck: the 10 planted rule ids (`MT30.1a` to `MT30.6`, `MT30.8`, `MSLOT3.1`, `V2.2b`) flagged their planted geometries with the run of record's pins; `layout/test_negative_control.py` holds the committed report to the declaration. The production run reported zero findings for those ids, execution unmeasured; item 3 stays unmet |
| Method recorded | Done: curated deck + native deck run, pins above |
| MT30.7 out-of-block | Listed as out-of-block per 0001 section 8 item 7 |
| `klt signoff` item 3 `met` | Unmet; not attested |

## To close this

1. ~~Regenerate the layout so `metal2.enclosing.via2.1` is clean~~ — done by #176,
   extended by #182: the curated run is clean and every cut is geometrically
   covered below and above in all six probes (asserted by
   `layout/check_layout.py`; the deck cannot check orphan cuts itself).
2. ~~Unblock native 30 kA execution on the 3LM variant (`gf180mcuA`)~~ — done
   upstream (`klayout-tools#4002` / PR #4833 resolved the native main script;
   `klayout-tools#6916`, split from #6910, / PR #6956 added
   `gf180mcu_3lm_prelude.rb` so `mslot.rb` no longer aborts on `metal4_drawn`;
   #5091 delivered the earlier structured abort disclosure), and released in
   `0.10.0`.
3. ~~Fix the in-block native-deck violations in `layout/gen_layout.py`~~ — done
   by #385: `V1.2b`, `V2.2b`, `MSLOT3.1`, `MT30.8`, `DV.8` and `PL.9` report no
   findings.
4. Rule on which of the remaining die-level density findings (`M1.4`, `M2.4`,
   `M3.4`, `PL.8`, `DCF.1b`; `MT30.7` is already out-of-block per decision
   record 0001 section 8 item 7) apply at block level versus chip assembly
   against decision record 0001 section 8.
   Proposed, not yet ratified:
   [decision record 0013](../../spec/decision-records/0013-density-rule-scope.md).
5. Run both decks to a clean result for the rules that apply to the block
   under step 4, then attest `klt signoff` item 3. The native negative control
   on a deliberately violating variant was completed in #404.
