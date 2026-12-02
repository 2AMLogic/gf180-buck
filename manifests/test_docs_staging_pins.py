"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's Document Maintenance phase stages a fixed file set inside
create_docs_pr() in .loom/roles/guide.md. On this repo some of those files are
evidence-pinned: their content hash is committed in a
manifests/item*-inventory.json hygiene[] attestation, and CI re-verifies it on
every PR, so a docs PR that edits a pinned file without re-attesting can never
pass. See "Item 10 (repo hygiene) and the verdict of record" in
manifests/README.md for the regeneration cascade a pinned edit must perform.

This test is green while the overlap between the staged set and the pinned set
is exactly ALLOWED_OVERLAP, and goes red with a named cause if a future Loom
resync widens the staged set onto another pinned file or shrinks it off the
allowlist. If the create_docs_pr
staging anchor cannot be parsed it FAILS rather than skips: an unparseable
anchor must never read as a pass. The generic defect (hardcoded staging set,
mergeability-blind skip of an open docs PR) is filed upstream at
rjwalters/loom#13897.
"""

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE_PATH = REPO_ROOT / ".loom" / "roles" / "guide.md"
MANIFESTS_DIR = Path(__file__).resolve().parent

# Pinned paths Guide's docs PR is known to stage today. Each entry here must be
# covered by the regeneration recipe in manifests/README.md (item-10 section).
# A new overlap is a deliberate change: extend the recipe and this allowlist
# together, or stop staging the file.
ALLOWED_OVERLAP = {"README.md"}

_ANCHOR_MOVED = "the `create_docs_pr` staging anchor moved - re-point this test"


def _function_body(text, name):
    """Body of the shell function `name() {` up to its closing `}` line."""
    anchor = re.search(rf"^{name}\(\)\s*\{{", text, re.M)
    if anchor is None:
        raise ValueError(_ANCHOR_MOVED)
    body = text[anchor.end():]
    close = re.search(r"^\}", body, re.M)
    return body[: close.start()] if close else body[:4000]


def _literal_add_paths(body):
    paths = set()
    for add in re.finditer(r"^\s*git\s+(?:-C\s+\S+\s+)?add\s+(.+)$", body, re.M):
        for token in add.group(1).split():
            token = token.strip("'\"")
            if token.startswith("-") or "$" in token or "`" in token:
                continue
            paths.add(token)
    return paths


def staged_paths(guide_text, config_pinned=()):
    """Effective paths create_docs_pr() stages, after Guide's own pin filter.

    Two staging shapes are recognized: the legacy fixed `git add` line inside
    create_docs_pr(), and the current helper, where create_docs_pr() calls
    stage_docs_paths() and that helper loops over literal doc names and adds
    those not in `guide.docsMaintenance.pinnedPaths` (`config_pinned`).

    Raises ValueError when the function anchor or a literal staging path cannot
    be found: an unparseable staging set would otherwise make the overlap check
    pass vacuously on an empty set. Shell-expanded arguments (the per-file
    archive `git add` loop) are not literal staged paths and are ignored.
    """
    joined = re.sub(r"\\\n\s*", " ", guide_text)
    body = _function_body(joined, "create_docs_pr")
    paths = _literal_add_paths(body)
    if not paths and re.search(r"^\s*stage_docs_paths\b", body, re.M):
        helper = _function_body(joined, "stage_docs_paths")
        loop = re.search(r"\bfor\s+\w+\s+in\s+([^;\n]+);\s*do", helper)
        adds = re.search(r"^\s*git\s+(?:-C\s+\S+\s+)?add\b.*\$", helper, re.M)
        if loop is None or adds is None:
            raise ValueError(_ANCHOR_MOVED)
        names = {t for t in loop.group(1).split() if "$" not in t and "`" not in t}
        paths = names - set(config_pinned)
        if not names:
            raise ValueError(_ANCHOR_MOVED)
        return paths
    if not paths:
        raise ValueError(_ANCHOR_MOVED)
    return paths


def config_pinned_paths():
    """guide.docsMaintenance.pinnedPaths from .loom/config.json (default [])."""
    cfg = json.loads((REPO_ROOT / ".loom" / "config.json").read_text())
    return set(cfg.get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", []))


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
        overlap = staged_paths(
            GUIDE_PATH.read_text(), config_pinned_paths()
        ) & pinned_paths(inventories)
        check_overlap(overlap)

    def test_parse_failure_is_a_failure_not_a_pass(self):
        # A resync that moves or rewrites the staging line must fail loudly
        # here, never skip-as-pass on an unparseable (empty) staged set.
        with self.assertRaises(ValueError) as no_anchor:
            staged_paths('docs_pr() {\n  git add -A\n}\n')
        self.assertIn("anchor moved", str(no_anchor.exception))
        with self.assertRaises(ValueError) as no_literals:
            staged_paths(
                'create_docs_pr() {\n'
                '  git -C "$DOCS_WT" add "$DOCS_STAGED"\n'
                '}\n'
            )
        self.assertIn("anchor moved", str(no_literals.exception))


class NegativeCases(unittest.TestCase):
    """Fixture-driven proof the tripwire trips; no .loom/roles/guide.md edit."""

    def test_widened_staged_set_fails(self):
        # Staging line widened onto a second pinned path (LICENSE is in
        # item10's hygiene[]): the overlap check must reject it, naming the
        # extra path and pointing at the recipe.
        text = (
            "create_docs_pr() {\n"
            '  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md README.md LICENSE\n'
            "}\n"
        )
        inventories = {
            "item9-inventory.json": {"schema_version": 1},
            "item10-inventory.json": {
                "hygiene": ["README.md", "LICENSE"],
            },
        }
        overlap = staged_paths(text) & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("LICENSE", str(ctx.exception))

    def test_new_pinned_inventory_fails(self):
        # Same staging line, but a future inventory pins WORK_PLAN.md: the
        # glob must pick the new inventory up and the check must fail.
        text = (
            "create_docs_pr() {\n"
            '  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md README.md\n'
            "}\n"
        )
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        }
        overlap = staged_paths(text) & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("WORK_PLAN.md", str(ctx.exception))

    def test_shrunk_overlap_message_names_the_stale_allowlist_entry(self):
        # When the upstream fix (rjwalters/loom#13897) lands and README.md
        # stops being staged, the overlap shrinks below the allowlist: the
        # failure must name the stale allowlist entry, not report an empty
        # "extra staged" list.
        text = (
            "create_docs_pr() {\n"
            '  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md\n'
            "}\n"
        )
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        overlap = staged_paths(text) & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("no longer staged", str(ctx.exception))
        self.assertIn("README.md", str(ctx.exception))

    def test_inventory_without_hygiene_key_is_tolerated(self):
        text = (
            "create_docs_pr() {\n"
            '  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md README.md\n'
            "}\n"
        )
        inventories = {
            "item9-inventory.json": {"schema_version": 1, "benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        overlap = staged_paths(text) & pinned_paths(inventories)
        check_overlap(overlap)  # no crash, and still exactly the allowlist

    HELPER_TEXT = (
        "stage_docs_paths() {\n"
        '  for doc_path in WORK_LOG.md WORK_PLAN.md README.md; do\n'
        '    git -C "$DOCS_WT" add -- $staged_paths\n'
        "  done\n"
        "}\n"
        "create_docs_pr() {\n"
        "  stage_docs_paths\n"
        "}\n"
    )

    def test_helper_shape_stages_all_three_when_unpinned(self):
        self.assertEqual(
            staged_paths(self.HELPER_TEXT),
            {"WORK_LOG.md", "WORK_PLAN.md", "README.md"},
        )

    def test_helper_shape_honors_config_pins(self):
        # A path declared in guide.docsMaintenance.pinnedPaths is never staged,
        # so the overlap shrinks and the allowlist check names the stale entry.
        eff = staged_paths(self.HELPER_TEXT, {"README.md"})
        self.assertEqual(eff, {"WORK_LOG.md", "WORK_PLAN.md"})
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(eff & {"README.md"})
        self.assertIn("no longer staged", str(ctx.exception))

    def test_helper_shape_widened_set_fails(self):
        text = self.HELPER_TEXT.replace("README.md;", "README.md LICENSE;").replace(
            "README.md do", "README.md LICENSE do"
        )
        self.assertIn("LICENSE", staged_paths(text))

    def test_unrecognized_helper_is_a_failure(self):
        text = (
            "stage_docs_paths() {\n"
            '  git -C "$DOCS_WT" add -A\n'
            "}\n"
            "create_docs_pr() {\n"
            "  stage_docs_paths\n"
            "}\n"
        )
        with self.assertRaises(ValueError):
            staged_paths(text)

    def test_archived_files_are_not_staged_paths(self):
        # The per-file archive loop stages shell-expanded paths; they are not
        # part of the literal staging set.
        text = (
            "create_docs_pr() {\n"
            '  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md README.md\n'
            '  for f in "$DOCS_WT"/work_log/*.md; do\n'
            '    git -C "$DOCS_WT" add -- "work_log/${f##*/}"\n'
            "  done\n"
            "}\n"
        )
        self.assertEqual(staged_paths(text), {"WORK_LOG.md", "WORK_PLAN.md", "README.md"})


if __name__ == "__main__":
    unittest.main()
