"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's Step 5 (`loom-daemon guide create-docs-pr`, documented in
.loom/roles/guide-documents.md) stages a fixed list of doc files, minus the
paths listed in guide.docsMaintenance.pinnedPaths in .loom/config.json, plus
the work_log/WORK_LOG_YYYY-MM.md archives (pinned ones skipped). The staging
logic lives in the loom-daemon binary, so this test reads the contract the
role file documents rather than executing shell code. Any file whose content
hash is committed in a manifests/item*-inventory.json hygiene[] attestation is
re-verified by CI on every PR, so a docs PR that edits a pinned file without
re-attesting can never pass. See "Item 10 (repo hygiene) and the verdict of
record" in manifests/README.md for the regeneration cascade a pinned edit
must perform.

This test is green while the overlap between the staged set and the pinned set
is exactly ALLOWED_OVERLAP, and goes red with a named cause if a future Loom
resync widens the documented staged set onto another pinned file or shrinks it
off the allowlist. An unrecognized staging description raises ValueError.
"""

import fnmatch
import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE_PATH = REPO_ROOT / ".loom" / "roles" / "guide-documents.md"
MANIFESTS_DIR = Path(__file__).resolve().parent

# Pinned paths Guide's docs PR is known to stage today. Empty because
# .loom/config.json excludes README.md via guide.docsMaintenance.pinnedPaths;
# each entry added here must be covered by the regeneration recipe in
# manifests/README.md (item-10 section). A new overlap is a deliberate change:
# extend the recipe and this allowlist together, or exclude the file in config.
ALLOWED_OVERLAP = set()

_ANCHOR_MOVED = "Guide's docs staging anchor moved - re-point this test"


def staging_contract(guide_text):
    """Return (fixed doc paths, archive glob) the role file documents for Step 5."""
    if "loom-daemon guide create-docs-pr" not in guide_text:
        raise ValueError(f"{_ANCHOR_MOVED}: missing loom-daemon guide create-docs-pr")
    step = re.search(
        # One lazy character class, no nested quantifier: bounded backtracking.
        r"^\d+\.[ \t]+Stages ([`\w./,\- \t\n]*?)minus the paths the\s+repo declared evidence-pinned",
        guide_text,
        re.M,
    )
    if not step:
        raise ValueError(f"{_ANCHOR_MOVED}: missing fixed doc path list")
    docs = set(re.findall(r"`([\w./-]+)`", step.group(1)))
    archive_glob = re.search(r"^WORK_LOG_ARCHIVE_GLOB='([^']+)'$", guide_text, re.M)
    if not archive_glob:
        raise ValueError(f"{_ANCHOR_MOVED}: missing WORK_LOG_ARCHIVE_GLOB")
    return docs, archive_glob.group(1)


def staged_paths(guide_text, candidates=(), config=None):
    """Model the verb: documented fixed paths plus matching candidate archives,
    minus configured pinnedPaths."""
    docs, glob = staging_contract(guide_text)
    pins = set(
        (config or {}).get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", [])
    )
    staged = set(docs)
    staged.update(c for c in candidates if fnmatch.fnmatchcase(c, glob))
    return staged - pins


def pinned_paths(inventories):
    """Union of hygiene[] members across every item inventory.

    An inventory without a hygiene[] key (item 9's bench inventory, for
    instance) contributes nothing and must not crash the caller.
    """
    paths = set()
    for name in sorted(inventories):
        paths.update(inventories[name].get("hygiene", []))
    return paths


def check_overlap(overlap, allowed=None):
    """The single assertion the tripwire exists for."""
    if allowed is None:
        allowed = ALLOWED_OVERLAP
    if overlap != allowed:
        if overlap - allowed:
            direction = (
                "Extra pinned paths staged: "
                f"{sorted(overlap - allowed)} - extend the recipe and "
                "ALLOWED_OVERLAP together"
            )
        else:
            direction = (
                "Allowlisted pinned paths no longer staged (overlap shrank): "
                f"{sorted(allowed - overlap)} - prune the recipe and "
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
        config = json.loads((REPO_ROOT / ".loom/config.json").read_text())
        pins = pinned_paths(inventories)
        staged = staged_paths(GUIDE_PATH.read_text(), candidates=pins, config=config)
        check_overlap(staged & pins)
        self.assertEqual(staged, {"WORK_LOG.md", "WORK_PLAN.md"})

    def test_parse_failure_is_a_failure_not_a_pass(self):
        guide = GUIDE_PATH.read_text()
        for old, new in (
            ("loom-daemon guide create-docs-pr", "loom-daemon guide renamed"),
            ("Stages `WORK_LOG.md`", "Gathers `WORK_LOG.md`"),
            ("WORK_LOG_ARCHIVE_GLOB=", "RENAMED_GLOB="),
        ):
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, "anchor moved"):
                staged_paths(guide.replace(old, new))

    def test_guide_excludes_configured_path(self):
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        guide = GUIDE_PATH.read_text()
        unfiltered = staged_paths(guide)
        self.assertIn("README.md", unfiltered)
        self.assertEqual(staged_paths(guide, config=config), unfiltered - {"README.md"})


class NegativeCases(unittest.TestCase):
    """Exercise overlap changes in a scratch Git repository."""

    def test_unpinned_readme_fails(self):
        pins = {"README.md"}
        staged = staged_paths(GUIDE_PATH.read_text(), candidates=pins, config={})
        with self.assertRaisesRegex(AssertionError, r"Extra pinned paths staged: \['README\.md'\]"):
            check_overlap(staged & pins)

    def test_widened_staged_set_fails(self):
        # Seed the accumulator without changing the loop's literal file list.
        # Widen the documented fixed list without touching the rest of the contract.
        guide = GUIDE_PATH.read_text().replace(
            "Stages `WORK_LOG.md`, `WORK_PLAN.md` and `README.md`",
            "Stages `WORK_LOG.md`, `WORK_PLAN.md`, `LICENSE` and `README.md`",
        )
        pins = {"README.md", "LICENSE"}
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        staged = staged_paths(guide, candidates=pins, config=config)
        with self.assertRaisesRegex(AssertionError, r"Extra pinned paths staged: \['LICENSE'\]"):
            check_overlap(staged & pins)

    def test_new_pinned_inventory_fails(self):
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        }
        pins = pinned_paths(inventories)
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        staged = staged_paths(GUIDE_PATH.read_text(), candidates=pins, config=config)
        with self.assertRaisesRegex(AssertionError, r"Extra pinned paths staged: \['WORK_PLAN\.md'\]"):
            check_overlap(staged & pins)

    def test_shrunk_overlap_message_names_the_stale_allowlist_entry(self):
        pins = {"README.md"}
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        staged = staged_paths(GUIDE_PATH.read_text(), candidates=pins, config=config)
        with self.assertRaisesRegex(AssertionError, "no longer staged.*README.md"):
            check_overlap(staged & pins, allowed={"README.md"})

    def test_inventory_without_hygiene_key_is_tolerated(self):
        inventories = {
            "item9-inventory.json": {"schema_version": 1, "benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        self.assertEqual(pinned_paths(inventories), {"README.md"})

    def test_archive_staging_obeys_pattern_and_exclusions(self):
        archive = "work_log/WORK_LOG_2026-10.md"
        unrelated = "work_log/draft.md"
        excluded = "work_log/WORK_LOG_2026-11.md"
        config = {"guide": {"docsMaintenance": {"pinnedPaths": [excluded]}}}
        candidates = {archive, unrelated, excluded}
        staged = staged_paths(GUIDE_PATH.read_text(), candidates, config)
        self.assertEqual(staged & candidates, {archive})


if __name__ == "__main__":
    unittest.main()
