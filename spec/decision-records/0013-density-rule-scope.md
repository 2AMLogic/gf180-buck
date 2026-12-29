# 0013 — Scope of the native-deck density findings: `M1.4`, `M2.4`, `M3.4`, `PL.8`, `DCF.1b` proposed as chip-assembly rules

- **Status**: `proposed`. Not ratified. **No ratified row is changed**, no layout, report or
  earlier record is edited, and T1 item 3 (#23) stays **not met**.
- **Date**: 2026-12-28
- **Raised by**: issue #403; step 4 of "To close this" in
  [`../../layout/drc/README.md`](../../layout/drc/README.md).
- **Extends, if ratified**: [0001](0001-ratify-target-spec.md) section 8 item 7, which rules
  `MT30.7` a chip-assembly rule. That ruling is unchanged and `MT30.7` is not re-decided here.

## 1. Question

The native 30 kÅ deck reports six findings on `layout/buck.gds`
([`native-30k-gf180mcuA.json`](../../layout/drc/native-30k-gf180mcuA.json)), one each, all die-level
density rules. Five have no ruling. For each: is it a rule this block must meet on its own GDS, or
one the chip integrator must meet on the assembled die?

## 2. The rules, the area and the values

Source: `libs.tech/klayout/tech/drc/rule_decks/density.rb`, open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, variant `gf180mcuA`.

| Rule | Rule text (the deck's message) | Numerator | Minimum | Value on this layout | Area short of the minimum |
|---|---|---|---|---|---|
| `M1.4` | "Metal1 coverage over the entire die shall be >30%" (refer to section 13.0; "Customer needs to ensure enough dummy metal") | Metal1 34/0 + 34/4 | 30 % | 1.911 % (66 512.9 µm²) | 977 660 µm² |
| `M2.4` | "Metal2 coverage over the entire die shall be >30%" (same note) | Metal2 36/0 + 36/4 | 30 % | 2.725 % (94 828.3 µm²) | 949 345 µm² |
| `M3.4` | "metal3 coverage over the entire die shall be >30%" (same note) | Metal3 42/0 + 42/4 | 30 % | 10.601 % (368 988.0 µm²) | 675 185 µm² |
| `PL.8` | "Poly2 coverage over the entire die shall be 14%. Dummy poly2 lines must be added to meet the minimum poly2 density requirement." | Poly2 30/0 + 30/4 | 14 % | 1.465 % (50 992.3 µm²) | 436 289 µm² |
| `DCF.1b` | "Global density for active layers (COMP+ Dummy COMP) shall be >= 25%" | COMP 22/0 + 22/4 | 25 % | 1.785 % (62 117.0 µm²) | 808 027 µm² |

**Area measured over** (all five): `extent.sized(0.0).area`, the bounding box of everything in the
file. Here that is x −1332 to 1306 µm, y −400 to 919.4 µm, **3 480 577.2 µm²**: the die-outline
marker 999/0, which is also the box on all six findings.

All five values are below their thresholds, consistent with the findings; no discrepancy. `M3.4`
counts the area under the `Metal3_Slot` mark (42/3); net of it the value is 10.302 %.

### Reproduction

Input `layout/buck.gds`,
`sha256:a0539752adca050bb285844fb83255aa10413a316516bcc26968ba4d79d21542`. All five values:

```
uv run --no-project --with klayout==0.30.12 python layout/drc/density.py
```

The committed report has no ratio lines. The deck logs them when run directly (standalone KLayout
0.30.12), and they agree with the script to the three places shown:

```
klayout -b -r $PDK_ROOT/gf180mcuA/libs.tech/klayout/tech/drc/gf180mcu.drc \
    -rd input=$PWD/layout/buck.gds -rd report=/tmp/density.lyrdb \
    -rd variant=gf180mcuA -rd decks=density
```

## 3. What the value on the block GDS means

The 3 480 577 µm² box is not a die. It comes from a marker drawn by `layout/gen_layout.py`: a
900 µm control area that is reserved but not drawn, and a 400 µm margin. There are no signal pads
or seal ring ([`../../layout/README.md`](../../layout/README.md)). Both numerator and denominator
will change before any die exists.

The verdict depends on the box chosen. Over the bounding box without the two marker layers 998/0
and 999/0 (722 851 µm²; printed by the same script, **not an area any rule is defined over**):

| `M1.4` | `M2.4` | `M3.4` | `PL.8` | `DCF.1b` |
|---|---|---|---|---|
| 9.2 % | 13.1 % | **51.0 %, above 30 %** | 7.1 % | 8.6 % |

So four of the five would still fail on a tight box. That is stated so it is not hidden: **the
drawn power stage does not meet them by its own geometry, and fill or neighbouring circuitry will
have to supply the difference.** It is not the reason for the proposed scope.

## 4. Proposal

| Rule | Proposed scope | Reason |
|---|---|---|
| `M1.4` | chip assembly | Defined over the entire die. The design manual's section 13.3 adds dummy metal when **total die** metal density is below 30 % |
| `M2.4` | chip assembly | As `M1.4` |
| `M3.4` | chip assembly | As `M1.4`. Same layer and same area as `MT30.7` on this 3LM stack (the deck computes one number for both), which 0001 section 8 item 7 already places at chip assembly |
| `PL.8` | chip assembly | Defined over the entire die. Section 13.2 applies dummy Poly2 when the **total** pattern density is below 14 %, and generates it only in the prime die |
| `DCF.1b` | chip assembly | A **global** minimum. Section 13.1 generates dummy COMP with one algorithm over the prime die and frame. Local density is left to other rules (below) |

The common reason: each is a ratio over the whole die, and this block's GDS is one part of a die
whose outline, remaining blocks and frame are not drawn. A pass or a fail on the block box
measures the box. **No rule is proposed as in-block**, so this record opens no layout or fill
follow-up issue.

This covers only the five global minimums (and, unchanged, `MT30.7`). It moves no other rule: any
other native finding, including spacing and enclosure rules of the dummy-fill decks, stays where it
is raised. It does not rule on the manual's local active-density requirement `DCF.1a`, which
`density.rb` does not check and for which this project has no verdict.

## 5. What a chip integrator must do

If this block is taped out on its own, this project is the integrator and these are part of die
completion ([`../../ROADMAP.md`](../../ROADMAP.md)); no issue tracks that work today.

The three metal targets are strict: the rule text says `>30%`, so design to more than 30 %. The
deck is looser than its own text and flags only a value **below** 30 %, so a die at exactly 30 %
produces no finding and still does not meet the rule.

For every rule below: draw the final die outline, place all blocks, generate fill, then run the
native deck (density **and** dummy-fill decks) on the assembled GDS. The die-level ratio must be
read from that run, not from this record.

| Rule | Integrator action |
|---|---|
| `M1.4` | Bring Metal1 + Metal1 dummy to more than 30 % of the die (manual 13.3; `libs.tech/klayout/tech/scripts/fill_metal.rb`) |
| `M2.4` | The same for Metal2 |
| `M3.4` | The same for Metal3, which is also MetalTop: meet `MT30.7` with the same fill, at the thick-metal dummy spacing (`DM.2c`, 2.0 µm) |
| `PL.8` | Bring Poly2 + dummy Poly2 to at least 14 % (manual 13.2; `fill_poly2.rb`) |
| `DCF.1b` | Bring COMP + dummy COMP to at least 25 % and at most 70 % (`DCF.1d`) (manual 13.1; `fill_comp.rb`) |

Two constraints specific to this block:

- **Fill near the power stage changes what was verified.** Fill placed inside or next to the
  block adds capacitance near the switch node and the gate buses. The integrator must either
  exclude it (`NDMY` for COMP, `PMNDMY` for Poly2 and metal) and make up the density elsewhere, or
  re-extract with the fill and re-run the post-layout rows (R9, R10, switching behaviour).
- **The stock fill script does not give compliant fill on this stack.** `fill_metal.rb` spaces
  Metal3 dummies at 1.2 µm and keeps 2.0 µm for Metal5, but the thick top metal here is Metal3,
  which needs 2.0 µm (`DM.2c`). The native `dummy_metal3` deck checks only 0.98 µm (`DM3.2b`), so
  **a zero count from it does not establish `DM.2c`**. Generate 3LM fill with Metal3 spaced at
  2.0 µm, and check that spacing independently of the deck.
- **Density trials at this outline** (scratch copies, not committed, not extracted, not run through
  the other native decks). Coverage below is merged area, from `density.py <filled.gds>`:

  | Fill | `M1` | `M2` | `M3` | `PL` | `DCF` | Metal3 dummy spacing under 2.0 µm (KLayout `space_check` on 42/4) |
  |---|---|---|---|---|---|---|
  | Stock `fill_all.rb` | 37.7 % | 35.4 % | 43.3 % | 45.1 % | 36.6 % | **violated** (1 127 165 edge pairs; none under 0.98 µm) |
  | Metal3 at 2.0 µm, 3LM | 37.7 % | 35.4 % | 31.4 % | 45.1 % | 36.6 % | none, to other dummies or to drawn Metal3 |

  The first row measures density only and is not compliant fill. The second changes two lines of a
  copy of `fill_metal.rb` (`do_layers` to `Metal1`–`Metal3`, and `"Metal3" => 2`); run as
  `klayout -zz -r fill_all.rb -rd input=... -rd output=...` (`-rd threads=N` raises a `TypeError`
  in this PDK revision). So the thresholds are reachable with thick-top spacing at this outline,
  with 1.4 points of margin on Metal3. On that second stream the native `dummy_metal3` deck
  reported 0 violations. A combined `density` and dummy-fill run on it was stopped on time during
  the `DM1` rules, so **the other dummy-fill decks have no completed result for it**.
- **Do not take a near-threshold ratio from the deck's log on a filled die.** On the stock-filled
  stream the deck logged `M1` 39.4 %, `M2` 36.9 %, `M3` 44.8 %, `PL` 48.8 %, `DCF` 39.6 %, and on
  the 2.0 µm stream `M3` 32.0 % against 31.4 % merged. The deck adds drawn and dummy areas
  **without merging overlapping dummy shapes**, so overlapping fill is counted twice. A die could
  pass the deck while its merged density is below the minimum; check the merged value too.

## 6. What ratification would and would not do

- It would settle which of the six findings item 3 counts against the block: none of them.
- It would **not** meet item 3. The committed native run still has `status: violations` and
  `coverage.known: false`, the negative control has not been run, and nothing here establishes how
  `klt signoff` is to treat a finding ruled out of block.
- It would not waive the rules. They remain obligations on the assembled die, as in section 5.
