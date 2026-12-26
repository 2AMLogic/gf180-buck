# manifests/

Block manifest and tier verdict of record, graded by `klt signoff`.

| File | What it is |
|---|---|
| `gf180-buck.json` | Block manifest: `kind: analog`; cites the item-1 and item-10 attestation envelopes (its `content_hash` is the sha256 of `item10-inventory.json`, the input the envelope is bound to). |
| `item1-attestation.json` | Envelope from `klt signoff --attest 1` over `design/inventory-item1.json` (every schematic, symbol, the generator, the compensator values and the netlists derived from them). Never hand-written. |
| `item2-attestation.json` | Envelope from `klt signoff --attest 2 --input layout/buck.gds`; cited with the GDS sha256. Never hand-written. Its committed envelope was produced by the pinned 0.10.0; CI does not re-attest it, the manifest grade does re-hash the GDS. |
| `item10-inventory.json` | T1 item 10 attestation inventory: hygiene files plus the audit commands whose exit status is attested. |
| `item10-attestation.json` | Envelope from `klt signoff --attest 10`. Never hand-written. |
| `item9-inventory.json` | T1 item 9 attestation inventory: every bench file, the `sim/cold-start.sh` cold start, PDK and tool pins. |
| `item9-attestation.json` | Envelope from `klt signoff --attest 9`. Never hand-written; the cold start needs the PDK and ngspice, so it is written locally, see [`../sim/README.md`](../sim/README.md#cold-start). The manifest cites it with the sha256 of `item9-inventory.json`. |
| `check_readme.py` | The README structure and relative-link check the inventory runs. |
| `design-evidence-tiers.md` | Vendored, byte-identical copy of klayout-tools `docs/design-evidence-tiers.md` at commit `44cc42323184a2f3a440b89789bf174488a6b1e4`. Do not edit. |
| `gf180-buck.signoff.json` | Verdict of record: raw `klt signoff` output. Never hand-written. |

## Regenerating the verdict of record

Run from the repository root, with the pinned `klt` in a throwaway
environment (not a host install):

```
uvx --from "klayout-tools==0.10.0" klt signoff \
    --manifest manifests/gf180-buck.json \
    --tiers-doc manifests/design-evidence-tiers.md \
    --format json > manifests/gf180-buck.signoff.json
```

### Item 1 (design sources)

Whenever a schematic, symbol, `gen_schematics.py`, `design/compensator.md` or a
netlist changes: run `design/netlist.sh` (regenerates the netlists) and
`design/netlist.sh --check` (all `match`), then re-attest with a `klt` that
supports `klt netlist --ignore-comments` (the pinned 0.10.0 does; the
netlist freshness checks are `local_only` and run only here):

```
klt signoff --attest 1 --inventory design/inventory-item1.json \
    -o manifests/item1-attestation.json
```

Both `netlist.sh` commands need the pinned PDK revision. On a worker whose
gf180mcu install is another revision (`sim/env.sh` refuses it with
`PDK_MISMATCH`), run the one-line `sim/setup-pdk.sh` invocation from
[`../sim/README.md`](../sim/README.md#pinned-pdk-on-a-worker-that-ships-another-revision)
first.

Copy the full `sha256:`-prefixed value printed by the following command into
`evidence["1"].content_hash` in `manifests/gf180-buck.json`. It covers the
inventory and its listed files.

```sh
jq -r '.provenance.input.content_hash' manifests/item1-attestation.json
```

Then follow the item-10 steps below. CI re-runs `--attest 1 ... --check`
(netlist checks skipped there). Note that `klt signoff --manifest` alone does
not go stale when a listed member changes, only the `--check` does
(klayout-tools#4764).

### Item 2 (layout)

After `python3 layout/gen_layout.py` (see `layout/README.md`), re-attest with the pinned klt 0.10.0 (command in `layout/README.md`), set `evidence["2"].content_hash` in `gf180-buck.json` to `sha256:$(sha256sum layout/buck.gds)`, then do the item-10 steps below.

### Item 10 (repo hygiene) and the verdict of record

Regenerate the item-10 envelope first whenever the inventory, any file it
lists, or a check's outcome changes. `klt` must be on `PATH` (the inventory
runs `klt signoff ... --check` as a check), so use a throwaway venv, not a host
install: `python3 -m venv /tmp/klt && /tmp/klt/bin/pip install klayout-tools==0.10.0`
and put `/tmp/klt/bin` on `PATH`:

```
klt signoff --attest 10 --inventory manifests/item10-inventory.json \
    -o manifests/item10-attestation.json
```

Then set the `content_hash` in `gf180-buck.json` to
`sha256:$(sha256sum manifests/item10-inventory.json)` and regenerate the
record as below. The inventory's `signoff-record-fresh` check reads the
committed record, so attest while the record is still fresh for the current
inventory (a changed inventory makes the cited envelope stale until it is
re-attested): after a normal edit, re-attest, update the hash, regenerate the
record, and confirm both `--check` runs below exit 0.

Exit code 0 (every T1 item met) and 3 (grader ran, items unmet) are both
valid runs; the redirect captures the report either way. Paths are relative
because the report records `source_doc` verbatim.

Refresh the vendored checklist from upstream:

```
gh api 'repos/2AMLogic/klayout-tools/contents/docs/design-evidence-tiers.md?ref=44cc42323184' \
    -H 'Accept: application/vnd.github.raw' > manifests/design-evidence-tiers.md
```

Verify without writing anything:

```
klt signoff --attest 10 --inventory manifests/item10-inventory.json \
    --check manifests/item10-attestation.json
klt signoff --manifest manifests/gf180-buck.json \
    --tiers-doc manifests/design-evidence-tiers.md \
    --check manifests/gf180-buck.signoff.json
```

#### Evidence-pinned hygiene files and Guide's docs staging (the regeneration cascade)

Guide's docs PR (`loom-daemon guide create-docs-pr`, documented in
`.loom/roles/guide-documents.md`) stages
`WORK_LOG.md`, `WORK_PLAN.md`, and `README.md` unless the repo excludes paths
through `guide.docsMaintenance.pinnedPaths` in `.loom/config.json`. Because
`README.md` is a `hygiene[]` member of the item-10 inventory, a routine Guide
docs PR that edits it changes its content hash and cannot pass CI without
re-attesting item 10. **Decision:** this repository opts `README.md` into
`guide.docsMaintenance.pinnedPaths` in `.loom/config.json` so routine Guide
docs PRs stage only `WORK_LOG.md` and `WORK_PLAN.md` (warning instead of
staging `README.md` edits) without triggering README re-attestation.

Any PR intentionally editing **any** `hygiene[]` member (including `README.md`)
must still regenerate exactly two committed files — the record twice and the
envelope once, in this order — with the throwaway-venv `klt` from above:

```
klt signoff --manifest manifests/gf180-buck.json \
    --tiers-doc manifests/design-evidence-tiers.md \
    --format json > manifests/gf180-buck.signoff.json
klt signoff --attest 10 --inventory manifests/item10-inventory.json \
    -o manifests/item10-attestation.json
klt signoff --manifest manifests/gf180-buck.json \
    --tiers-doc manifests/design-evidence-tiers.md \
    --format json > manifests/gf180-buck.signoff.json
```

The record comes first: the attest pass runs the inventory's checks, and its
`signoff-record-fresh` check reads the committed record, which the member edit
just invalidated — so an attest-first run exits 3 and writes nothing, silently
leaving item 10 demoted. After the first regeneration the committed record
matches a fresh render (item 10 `unmet` at that point), so the attest pass
passes and `-o` writes the envelope with the new member hash — it writes
nothing on failure — and the second regeneration grades the fresh envelope:
item 10 `met` again. Require exit 0 from the attest pass (an unchecked,
copy-pasted attest that exits 3 changes nothing); exit 3 from the two
record-regeneration passes is expected and not an error, per the exit-code
note above. After the cascade, both `--check` runs above exit 0.

`gf180-buck.json` is **not** edited for a member-only change: its
`evidence["10"].content_hash` pins `item10-inventory.json` (see the table
above), which the edit does not change. Only a changed *inventory* updates
that hash, per the paragraph above.

`manifests/test_docs_staging_pins.py` checks the half of that contract this
repo owns: no `hygiene[]` path in any `manifests/item*-inventory.json` is one
of Guide's docs files (`WORK_LOG.md`, `WORK_PLAN.md`, `README.md` and the
`work_log/WORK_LOG_YYYY-MM.md` archives, a constant in the test) unless
`guide.docsMaintenance.pinnedPaths` in `.loom/config.json` excludes it. It
fails if the `README.md` exclusion is removed or if an inventory newly pins a
docs file. It does not read `.loom/roles/` or model the staging verb, so a
Loom resync that makes Guide stage another pinned file (for example
`LICENSE`) is no longer caught at resync time: it fails at the first docs PR
that edits that file, in the `Re-attest T1 item 10` step of
`.github/workflows/signoff.yml` (#378).
The original staging issue is documented in
[rjwalters/loom#13897](https://github.com/rjwalters/loom/issues/13897).

## CI

`.github/workflows/signoff.yml` re-runs the same command with the pinned
`klayout-tools==0.10.0`, accepts exit 0 or 3 (anything else fails), and
`cmp`s the fresh output against the committed record. Changing the manifest,
cited evidence, or the vendored checklist without regenerating the record
fails the check. A second step runs `klt signoff --attest 10 ... --check`
against the committed envelope and fails on drift. The version is pinned exactly because the record is
byte-compared; bump the pin and regenerate the record in the same PR.

The pin is also the simulation client. Since 0.10.0, item 9's
`tool_version` check compares `pins.tools.klt` in `item9-inventory.json`
with the full running client version. A known mismatch fails the check.
A version containing `+unknown` passes it with `unverifiable: true`,
leaving the match unconfirmed. The other tool and PDK pins are validated
for format and recorded as declared, without comparison to the host (see
[`sim/README.md`](../sim/README.md#cold-start)).

`klt sim --backend batch` (the `design/averaged/run.sh` grid) refuses to
run when the fleet runner's klt differs from the submitting client
(`batch_runner_version_mismatch`). When the fleet rolls out a new version,
move the exact released client pin in the workflow, `item9-inventory.json`,
and every install and run instruction together. Regenerate the item-9
envelope with the cold start, update its inventory `content_hash` in
`gf180-buck.json`, run the item-10 and verdict cascade above, and run the
fleet grid from the candidate tree.
