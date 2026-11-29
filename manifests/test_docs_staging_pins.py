"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's Document Maintenance phase stages a fixed file set inside
stage_docs_paths() in .loom/roles/guide.md, minus any path this repo declares
in `guide.docsMaintenance.pinnedPaths` (.loom/config.json). On this repo some
of those files are evidence-pinned: their content hash is committed in a
manifests/item*-inventory.json hygiene[] attestation, and CI re-verifies it on
every PR, so a docs PR that edits a pinned file without re-attesting can never
pass. See "Item 10 (repo hygiene) and the verdict of record" in
manifests/README.md for the regeneration cascade a pinned edit must perform.

Every evidence-pinned file that Guide would stage must be declared in
`pinnedPaths` (Guide then never stages it), so the effective overlap is
exactly ALLOWED_OVERLAP (empty). The test goes red with a named cause if a
pinned file is staged because it is missing from `pinnedPaths`, or if a future
Loom resync widens the fixed staging set onto another pinned file. If the
stage_docs_paths staging anchor cannot be parsed it FAILS rather than skips:
an unparseable anchor must never read as a pass. The upstream fix
(rjwalters/loom#13897) is the `pinnedPaths` mechanism itself.
"""

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE_PATH = REPO_ROOT / ".loom" / "roles" / "guide.md"
MANIFESTS_DIR = Path(__file__).resolve().parent

CONFIG_PATH = REPO_ROOT / ".loom" / "config.json"

# Evidence-pinned paths Guide's docs PR is still allowed to stage. Empty: every
# pinned path is declared in guide.docsMaintenance.pinnedPaths so Guide never
# stages it. A non-empty entry is a deliberate change: extend the regeneration
# recipe in manifests/README.md (item-10 section) and this allowlist together.
ALLOWED_OVERLAP = set()

_ANCHOR_MOVED = "the `stage_docs_paths` staging anchor moved - re-point this test"


def declared_pinned(config):
    """Paths in guide.docsMaintenance.pinnedPaths (Guide never stages these)."""
    return set(
        config.get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", [])
    )


def staged_paths(guide_text, declared=frozenset()):
    """Literal doc paths stage_docs_paths() would stage, minus `declared`.

    Parses the `for doc_path in A B C; do` list in stage_docs_paths() and drops
    any path declared in guide.docsMaintenance.pinnedPaths, mirroring the
    function's own exclusion. Raises ValueError when the function anchor or the
    literal list cannot be found: an unparseable staging set would otherwise
    make the overlap check pass vacuously on an empty set.
    """
    joined = re.sub(r"\\\n\s*", " ", guide_text)
    anchor = re.search(r"^stage_docs_paths\(\)\s*\{", joined, re.M)
    if anchor is None:
        raise ValueError(_ANCHOR_MOVED)
    body = joined[anchor.end():]
    close = re.search(r"^\}", body, re.M)
    body = body[: close.start()] if close else body[:4000]
    loop = re.search(r"^\s*for\s+\w+\s+in\s+([^;\n]+);\s*do", body, re.M)
    if loop is None:
        raise ValueError(_ANCHOR_MOVED)
    paths = set()
    for token in loop.group(1).split():
        token = token.strip("'\"")
        if token.startswith("-") or "$" in token or "`" in token:
            continue
        paths.add(token)
    if not paths:
        raise ValueError(_ANCHOR_MOVED)
    return paths - set(declared)


def pinned_paths(inventories):
    """Union of hygiene[] members across every item inventory.

    An inventory without a hygiene[] key (item 9's bench inventory, for
    instance) contributes nothing and must not crash the caller.
    """
    paths = set()
    for name in sorted(inventories):
        paths.update(inventories[name].get("hygiene", []))
    return paths


def check_overlap(overlap):
    """The single assertion the tripwire exists for."""
    if overlap != ALLOWED_OVERLAP:
        if overlap - ALLOWED_OVERLAP:
            direction = (
                "Extra pinned paths staged: "
                f"{sorted(overlap - ALLOWED_OVERLAP)} - extend the recipe and "
                "ALLOWED_OVERLAP together"
            )
        else:
            direction = (
                "Allowlisted pinned paths no longer staged (overlap shrank): "
                f"{sorted(ALLOWED_OVERLAP - overlap)} - prune the recipe and "
                "ALLOWED_OVERLAP to match"
            )
        raise AssertionError(
            "Guide's docs staging set no longer matches the evidence-pinned "
            "allowlist: a docs PR editing a pinned file it stages can never "
            "pass the signoff record check, and every change to the overlap "
            "is a deliberate one. Update the regeneration recipe in "
            "manifests/README.md (item-10 section) and ALLOWED_OVERLAP "
            "together, or stop staging the file (upstream: "
            f"rjwalters/loom#13897). {direction}"
        )


_LOOP = (
    "stage_docs_paths() {\n"
    "  for doc_path in %s; do\n"
    "    :\n"
    "  done\n"
    "}\n"
)


class DocsStagingPins(unittest.TestCase):
    """The real repo state."""

    def test_staged_overlap_matches_allowlist(self):
        inventories = {
            p.name: json.loads(p.read_text())
            for p in sorted(MANIFESTS_DIR.glob("item*-inventory.json"))
        }
        self.assertTrue(
            inventories, "no manifests/item*-inventory.json found - glob broke"
        )
        declared = declared_pinned(json.loads(CONFIG_PATH.read_text()))
        overlap = staged_paths(GUIDE_PATH.read_text(), declared) & pinned_paths(
            inventories
        )
        check_overlap(overlap)

    def test_parse_failure_is_a_failure_not_a_pass(self):
        # A resync that moves or rewrites the staging loop must fail loudly
        # here, never skip-as-pass on an unparseable (empty) staged set.
        with self.assertRaises(ValueError) as no_anchor:
            staged_paths("docs_pr() {\n  git add -A\n}\n")
        self.assertIn("anchor moved", str(no_anchor.exception))
        with self.assertRaises(ValueError) as no_literals:
            staged_paths(_LOOP % '"$DOC_SET"')
        self.assertIn("anchor moved", str(no_literals.exception))


class NegativeCases(unittest.TestCase):
    """Fixture-driven proof the tripwire trips; no .loom/roles/guide.md edit."""

    def test_undeclared_pinned_path_is_staged_and_fails(self):
        # README.md is evidence-pinned but missing from pinnedPaths: Guide
        # would stage it, so the overlap check must reject it by name.
        text = _LOOP % "WORK_LOG.md WORK_PLAN.md README.md"
        inventories = {"item10-inventory.json": {"hygiene": ["README.md"]}}
        overlap = staged_paths(text, declared_pinned({})) & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("README.md", str(ctx.exception))

    def test_declared_pinned_path_is_not_staged(self):
        text = _LOOP % "WORK_LOG.md WORK_PLAN.md README.md"
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        self.assertEqual(
            staged_paths(text, declared_pinned(config)),
            {"WORK_LOG.md", "WORK_PLAN.md"},
        )
        inventories = {"item10-inventory.json": {"hygiene": ["README.md"]}}
        check_overlap(
            staged_paths(text, declared_pinned(config)) & pinned_paths(inventories)
        )

    def test_widened_staged_set_fails(self):
        # Staging loop widened onto a second pinned path (LICENSE is in
        # item10's hygiene[]) that pinnedPaths does not declare.
        text = _LOOP % "WORK_LOG.md WORK_PLAN.md README.md LICENSE"
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        inventories = {
            "item9-inventory.json": {"schema_version": 1},
            "item10-inventory.json": {"hygiene": ["README.md", "LICENSE"]},
        }
        overlap = staged_paths(text, declared_pinned(config)) & pinned_paths(
            inventories
        )
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("LICENSE", str(ctx.exception))

    def test_new_pinned_inventory_fails(self):
        # A future inventory pins WORK_PLAN.md: the glob must pick it up and
        # the check must fail until pinnedPaths declares it.
        text = _LOOP % "WORK_LOG.md WORK_PLAN.md README.md"
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        }
        overlap = staged_paths(text, declared_pinned(config)) & pinned_paths(
            inventories
        )
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("WORK_PLAN.md", str(ctx.exception))

    def test_inventory_without_hygiene_key_is_tolerated(self):
        text = _LOOP % "WORK_LOG.md WORK_PLAN.md README.md"
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        inventories = {
            "item9-inventory.json": {"schema_version": 1, "benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        overlap = staged_paths(text, declared_pinned(config)) & pinned_paths(
            inventories
        )
        check_overlap(overlap)  # no crash, and exactly the (empty) allowlist

    def test_shrunk_overlap_message_names_the_stale_allowlist_entry(self):
        # If ALLOWED_OVERLAP ever gains an entry that is later no longer
        # staged, the failure must name it, not report an empty "extra" list.
        global ALLOWED_OVERLAP
        saved = ALLOWED_OVERLAP
        ALLOWED_OVERLAP = {"README.md"}
        try:
            with self.assertRaises(AssertionError) as ctx:
                check_overlap(set())
        finally:
            ALLOWED_OVERLAP = saved
        self.assertIn("no longer staged", str(ctx.exception))
        self.assertIn("README.md", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
