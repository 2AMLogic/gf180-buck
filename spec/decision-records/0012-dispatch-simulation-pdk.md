# 0012 — Both PDK revisions stay: simulation keeps `c6d73a35`, provided by `sim/setup-pdk.sh`

- **Status**: Recorded 2026-12-18. **No ratified row changed.** Supersedes decision record
  [0002](0002-pdk-variant-pins.md), as 0002 §2.3 requires once a model file differs between the
  pins. Both pins 0002 named are retained. Nothing in [`../target-spec.md`](../target-spec.md) is
  relaxed.
- **Date**: 2026-12-18
- **Raised by**: issue #345. Dispatch workers ship gf180mcu at `f6eeac7d…`, `sim/env.sh` refuses
  that revision, and the local-only evidence (the item-1 netlist freshness checks and the item-9
  cold start) could not be regenerated on them.
- **Decision selected**: option `a` of the issue's operator decision, "provision the existing
  simulation pin alongside the fleet PDK", auto-selected under `--yolo` (confidence 82 %) on
  2026-12-18. Not an operator ruling.
- **Claims made**: none. This record changes no number on record and re-runs no graded bench (§4).

## 1. Finding

Two revisions of one PDK are in play, and until now only one of them had ever been hashed:

| | Simulation pin | Layout / spec pin |
|---|---|---|
| Variant | `gf180mcuD` | `gf180mcuA` (30 kÅ MetalTop) |
| open_pdks revision | `c6d73a35f524070e85faff4a6a9eef49553ebc2b` | `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` |
| Declared in | [`../../sim/pdk.json`](../../sim/pdk.json) | [`../target-spec.md`](../target-spec.md) header |
| Used for | every simulated number; `design/netlist.sh` | metal stack, EM tables, DRC, LVS, extraction |

The variant name in the second column does not by itself select the KLayout DRC or LVS rules.
Read on 2026-12-25 from the ciel install of `f6eeac7d…` on one AWS dispatch worker:

| Result | What selects it |
|---|---|
| PDK KLayout DRC deck (`libs.tech/klayout/tech/drc/gf180mcu.drc`) | The revision, for the deck files: `libs.tech/klayout` is identical across variants A–D (`diff -rq`, `__pycache__` aside). A deck switch, for the metal option: `$variant` names a preset in `drc/options.rb` (`gf180mcuA` gives `metal_top=30K`, `metal_level=3LM`, `mim_option=A`), and each of the three can be passed to override it. `klt drc --engine klayout --pdk gf180mcuA` passes `variant=gf180mcuA`. |
| PDK KLayout LVS deck (`libs.tech/klayout/tech/lvs/gf180mcu.lvs`) | The revision, for the deck files. Deck switches, for the metal option: `$metal_top`, `$metal_level` and `$mim_option`, which default to `9K`, `6LM` and `B`. The deck does not read a variant name, so an LVS run for the 30 kÅ stack passes all three. |
| `magic`, `netgen` and `openrcx` files | The variant directory: these differ between `gf180mcuA` and `gf180mcuD`. |

The curated decks of `klt` are not PDK files; they change with the `klt` version.

`sim/env.sh` resolves an install, reads its revision from the resolved `.../versions/<revision>/`
path, and refuses anything but the simulation pin, by revision and by the sha256 of both model
files. A stock dispatch worker carries only `f6eeac7d…` under `~/.ciel` (#345, 2026-12-18), so
there `source sim/env.sh`, `design/netlist.sh --check`, `sim/smoke/run.sh` and `sim/cold-start.sh`
all stop at `PDK_MISMATCH` before any of them does its work.

0002 §3 compared the model files across **variants at one revision** and said so: `f6eeac7d…` was
not installed on the host that produced it, so equality of the two revisions was "not established".
0002 §2.3 fixed the consequence: "If a model file ever differs between the pins, this record is
superseded and the comparison in §3 is re-run at the new pins." §3 below is that comparison. Both
model files differ, so this record supersedes 0002.

The revisions are not interchangeable for netlisting either. Under
`libs.tech/xschem/symbols`, 15 files differ between them and 6 exist only at `f6eeac7d…`
(`nfet3_03v3`, `nfet3_05v0`, `nfet3_06v0`, `pfet3_03v3`, `pfet3_05v0`, `pfet3_06v0`). The 15
include the four transistor symbols the design instantiates (`nfet_03v3`, `pfet_03v3`, `nfet_06v0`,
`pfet_06v0`). A `design/netlist.sh --check` run against the fleet's revision would netlist through
different symbols than the committed netlists came from, so it would not be the check item 1
records.

## 2. Decision

1. **Both pins are retained, unchanged.** Simulated numbers depend on `gf180mcuD` at `c6d73a35…`
   (`sim/pdk.json`); metal, EM, DRC, LVS and post-layout results depend on `f6eeac7d…` and the
   30 kÅ metal option that `gf180mcuA` names (spec header). For KLayout DRC and LVS that option is
   set by the deck switches in §1, not by the directory the deck is read from; this corrects the
   attribution to the variant alone in the 0002 §1 table. No simulated number is re-based and no
   spec fact is re-read.
2. **The gate is not relaxed.** `sim/pdk.json`, `sim/env.sh` and `sim/lib/pdk_env.sh` are
   unchanged. A worker's `f6eeac7d…` install is still refused for simulation; nothing accepts it.
3. **The simulation pin is provisioned, side by side with the fleet's revision.**
   [`sim/setup-pdk.sh`](../../sim/setup-pdk.sh) reads the revision and variant from `sim/pdk.json`,
   downloads the official release (`efabless/volare`, tag `gf180mcu-<revision>`), extracts
   `gf180mcuD` into a staging directory under the caller's `<dest>`, verifies it there through
   `sim/env.sh`, checks the PDK xschem symbol files required by the schematics, and publishes it
   with one rename to `<dest>/versions/<revision>/gf180mcuD`, preserving any other variants of
   the revision. It prints that path, which the job exports as `GF180_PDK_PATH`. It writes
   nowhere else:
   `<dest>` is `--dest`, else `$GF180_PDK_DEST`, else
   `${XDG_CACHE_HOME:-$HOME/.cache}/gf180-buck/pdk`, and a destination inside `~/.ciel`,
   `~/.volare` or `~/.local` is refused, including their resolved locations. The publication
   hierarchy must be physically under the destination. Its resolved path must contain no colon
   because xschem uses colons to separate symbol directories. The decks' `sed` substitution
   and unquoted ngspice model paths also rule out whitespace, single and double quotes,
   semicolons, ampersands, vertical bars and backslashes.
   The procedure is [`sim/README.md`](../../sim/README.md).
4. **That `GF180_PDK_PATH` is a simulation and netlisting setting only.** It is read by
   `sim/lib/pdk_env.sh`, so it selects the PDK for every bench under `sim/` and for
   `design/netlist.sh`. The layout environment keeps its own pin, `gf180mcuA` at `f6eeac7d…`, and
   DRC, LVS, extraction and the EM budget do not read the variable. KLayout DRC and LVS follow
   that environment's PDK revision and their deck switches (§1), not its variant directory.
5. **Why both revisions are kept.** Moving the simulation pin to `f6eeac7d…` changes the bytes of
   both model files, which re-opens the model basis of every simulated number on record: each
   would have to be regenerated and reviewed before it could be graded under the new pin (0002
   §2.3), and the committed netlists would have to be re-derived through the different symbols.
   Moving the layout / spec pin the other way re-opens the PDK facts the spec cites. Keeping both
   costs side-by-side storage (1.3 GB per `gf180mcuD` install after a 770 MB download on the
   worker in §3) and one provisioning step per host.
6. **Rejected: migrate the simulation pin to `f6eeac7d…`** (option `b` of the issue). It would
   unify provisioning, at the price in item 5. §3.1 finds no parameter difference between the
   model files, so nothing on record shows a modelling reason to move.

## 3. Model-file comparison at both pins (the comparison 0002 §3 asked for)

Run on 2026-12-18 on one AWS dispatch worker (Ubuntu, GNU tar 1.35, zstd 1.5.5), from three
installs on it:

```sh
rev=c6d73a35f524070e85faff4a6a9eef49553ebc2b
for v in A B C D; do
  sha256sum ~/.ciel/gf180mcu$v/libs.tech/ngspice/{sm141064,design}.ngspice    # f6eeac7d…
  sha256sum ~/.volare/gf180mcu$v/libs.tech/ngspice/{sm141064,design}.ngspice  # c6d73a35…
done
# c6d73a35… as sim/setup-pdk.sh installs it, from the official release assets:
sha256sum <dest>/versions/$rev/gf180mcuD/libs.tech/ngspice/{sm141064,design}.ngspice
diff -rq <dest>/versions/$rev/gf180mcuD/libs.tech/xschem/symbols ~/.ciel/gf180mcuD/libs.tech/xschem/symbols
```

| File | `c6d73a35…` (simulation pin) | `f6eeac7d…` (layout / spec pin) |
|---|---|---|
| `libs.tech/ngspice/sm141064.ngspice` | `6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa` | `f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24` |
| `libs.tech/ngspice/design.ngspice` | `091cb530bf85160a1f07878fb81f789ca367d018991c8ab41a584cd1a85c6692` | `7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561` |

- At `c6d73a35…` both values equal `model_files` in `sim/pdk.json`, in all three installs: the
  worker's `~/.volare` and the `sim/setup-pdk.sh` release install agree with the pin.
- At `f6eeac7d…` both values differ from the pin, in all four variants.
- Within each revision the files are identical across variants A, B, C and D. 0002 §3's finding
  therefore holds at both revisions; what does not hold is equality **between** them.
- The release install and the worker's `~/.volare` install of `c6d73a35…` differ nowhere else in
  the whole `gf180mcuD` tree except that the volare install has a `SOURCES` file and the release
  has `libs.ref/gf180mcu_osu_sc_gp12t3v3` and `gf180mcu_osu_sc_gp9t3v3`, which this repo does not
  use. The smoke bench agrees: with the release install it prints the same five numbers on
  ngspice-47 ([`sim/smoke/records/20261218T225609Z-d56b7a5aa8d2.md`](../../sim/smoke/records/20261218T225609Z-d56b7a5aa8d2.md))
  as with the volare install ([`20261203T034521Z-ceaafd480ab9.md`](../../sim/smoke/records/20261203T034521Z-ceaafd480ab9.md)).
- Symbols: 60 files at `c6d73a35…`, 66 at `f6eeac7d…`; 15 differ (the 13 FET symbols `nfet_*` /
  `pfet_*`, and `npolyf_s`, `npolyf_u`) and 6 exist only at `f6eeac7d…` (§1).

**Limit of this comparison**: one worker, one day. `f6eeac7d…` was hashed from that worker's ciel
install, not from a release download.

### 3.1 What differs inside the model files

Compared on 2026-12-24 on one AWS dispatch worker: `~/.volare/gf180mcuD` (`c6d73a35…`) against
`~/.ciel/gf180mcuD` (`f6eeac7d…`), all four files under `libs.tech/ngspice`.

**Result: no difference in any parameter value, expression, device, node or section order** in
`sm141064.ngspice`, `design.ngspice`, `sm141064_mim.ngspice` or `smbb000149.ngspice`, under the
normalisation below. This covers the `nfet_03v3`, `pfet_03v3`, `nfet_06v0` and `pfet_06v0`
model cards in every process corner. The byte differences are notation: comments and trailing
space, line continuation and one-or-many `.param` statements, quotes and braces around
expressions, spacing around operators, the order of `name=value` pairs on a line, the section
name after `.endl`, and the included file name (`….spice` at `f6eeac7d…`, `….ngspice` at
`c6d73a35…`; at `f6eeac7d…` the two names hold the same bytes, checked for `sm141064` and
`sm141064_mim`). Letter case is also ignored.

The script, run as `python3 -I compare.py <c6d73a35 file> <f6eeac7d file>`; it printed `0` for each
of the four files:

```python
import difflib, re, sys

def lines(path):
    joined = []
    for raw in open(path, errors="replace"):
        s = raw.strip()
        if not s or s.startswith("*"):
            continue
        s = re.split(r"\s\$|;", s)[0].strip().lower()
        if s.startswith("+"):
            joined[-1] += " " + s[1:].strip()
        elif s:
            joined.append(s)
    out = []
    for s in joined:
        s = re.sub(r"['{}]", "", s)
        s = re.sub(r"\s*([=,*/+?:\-])\s*", r"\1", s)
        s = re.sub(r"\s*\)", ")", re.sub(r"\(\s*", "(", s))
        s = re.sub(r"\s+", " ", s)
        if s.startswith(".lib "):
            s = s.replace(".spice", ".ngspice")
        if s.startswith(".param "):
            out += [".param " + x for x in re.split(r" (?=[\w.]+=)", s[7:])]
        elif s.startswith(".endl"):
            out.append(".endl")
        else:
            t = s.replace(" (", " ").split(" ")
            out.append(" ".join([x for x in t if "=" not in x] + sorted(x for x in t if "=" in x)))
    return out

a, b = lines(sys.argv[1]), lines(sys.argv[2])
ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
print(sum(op[0] != "equal" for op in ops))
```

**Not evaluated**: this is a comparison of the text, not of simulator behaviour. No bench was run
against the `f6eeac7d…` files, so it is not shown that ngspice evaluates the two notations to the
same numbers, and it does not let a result at one pin be graded under the other (0002 §2.3).

## 4. No recorded verdict changes

No graded bench was run for this record and nothing under `design/**/records/` or the closed-loop
`sim/*/records/` was added or edited. The new record files are two smoke-bench records. The first
is from the `sim/setup-pdk.sh` verification named in §3, written by `sim/cold-start.sh` because the
model file's path was new; its five numbers equal the previous record's. The smoke bench now keys
duplicate records on the model files' sha256 (which `sim/env.sh` holds equal to the pin) instead of
the install path, so a throwaway `<dest>` no longer adds a record. Records written before that
carry no hash, so the second new record is the first one that does. The T1 item 9 and item 10
attestations are regenerated because `sim/smoke/run.sh` and `spec/target-spec.md` changed. The other runs of that
verification (`design/netlist.sh --check` and the rest of the cold start) are reported in the
pull request. All of them are toolchain checks, not spec claims.

## 5. Not established here

- **Fleet provisioning.** Baking the pinned revision into the worker image, or running
  `sim/setup-pdk.sh` at worker bootstrap, and the live check on a freshly provisioned worker are
  a worker-spec change in 2AMLogic/2am (`infra/aws/loom-worker/`), to be filed there and linked
  from #345. This record covers the repository side only.
- **Only the two model files are hash-pinned.** `sim/setup-pdk.sh` verifies the revision and
  the sha256 of `sm141064.ngspice` and `design.ngspice`. It also checks that each PDK symbol
  required by the schematics exists and is readable and nonempty. The symbol bytes and other
  files come from the release tag, without individual pinned hashes.
- **Gap against §1: the symbols are not hash-checked.** §1 rests on symbol bytes to say the two
  revisions are not interchangeable for netlisting, but a tree with the pinned model bytes and
  other symbols passes both `sim/env.sh` and `sim/setup-pdk.sh`. `design/netlist.sh --check` would
  show a symbol change only where it alters a netlist. For reference, not enforced, the six
  symbols under `libs.tech/xschem/symbols` in the `~/.volare` install of `c6d73a35…`
  (2026-12-24); the four FET symbols differ at `f6eeac7d…`, the other two do not:

  | Symbol | sha256 |
  |---|---|
  | `cap_mim_2f0fF.sym` | `92b17e147decfc1db183bd19bf8765f10d138fc4e569bbfe5748a73f925a9a18` |
  | `nfet_03v3.sym` | `023ce996e9e5610c94c5bf10c4bbe42c6d908ebcf94e2fc4f5af82d0c8ee5320` |
  | `nfet_06v0.sym` | `aa4851c0d72745060e5b4365b587e41f94d0016096277f1d5dddd20d2abb5bf5` |
  | `pfet_03v3.sym` | `475330c2f3c799db333fe3a47e38f3661c3b604274f2f43118e2b58849f46176` |
  | `pfet_06v0.sym` | `db98f5fa748a42e29611c55aaaed1ff71157640e553cfbe45a15868783fc093d` |
  | `ppolyf_u.sym` | `fc2ba2fc483f39d47770844dedfd95133eee206ce0c232ae870637572dff0378` |
- 0002 §4's first residual stands: why the spec's PDK facts were read at `f6eeac7d…` while
  simulation was pinned at `c6d73a35…` is recorded nowhere, and this record does not invent a
  reason.
- **0002 §4's second residual, carried forward and widened to cover revisions.** 0002 asked how
  `klt` selects the metal option and whether the KLayout DRC/LVS decks differ between variants A
  and D. §1 answers part of it at `f6eeac7d…`: the deck files do not differ across A–D, and
  `klt drc` selects the option by passing `variant`. Still not established:
  - whether the KLayout DRC/LVS decks differ between `c6d73a35…` and `f6eeac7d…`, or ship at
    `c6d73a35…` at all. They were not compared, so a DRC or LVS result at one revision says
    nothing about the other;
  - whether the decks differ across variants at `c6d73a35…`;
  - which switches a `klt lvs` run passes to the PDK LVS deck, and which metal option the curated
    `klt` decks assume.
