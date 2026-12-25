"""Check: evidence-pinned hygiene files vs Guide's docs staging set.

Guide's docs PR (`loom-daemon guide create-docs-pr`) stages a fixed list of
doc files, minus the paths listed in guide.docsMaintenance.pinnedPaths in
.loom/config.json, plus the work_log/WORK_LOG_YYYY-MM.md archives (pinned
ones skipped). The staging runs in the loom-daemon binary, so this test does
not model it and does not read .loom/roles/: GUIDE_DOC_PATHS and
WORK_LOG_ARCHIVE_GLOB below are this repo's own record of that file list. Any
file whose content hash is committed in a manifests/item*-inventory.json
hygiene[] attestation is re-verified by CI on every PR, so a docs PR that
edits a pinned file without re-attesting can never pass. See "Item 10 (repo
hygiene) and the verdict of record" in manifests/README.md for the
regeneration cascade a pinned edit must perform.

The check is the one invariant this repo owns: no hygiene[] path is a Guide
docs file unless config excludes it. A Loom resync that makes Guide stage
another pinned file (for example LICENSE) is not caught here; it fails at the
first docs PR that edits the file, in the "Re-attest T1 item 10" step of
.github/workflows/signoff.yml (#378).
"""

import fnmatch
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFESTS_DIR = Path(__file__).resolve().parent

GUIDE_DOC_PATHS = frozenset({"WORK_LOG.md", "WORK_PLAN.md", "README.md"})
WORK_LOG_ARCHIVE_GLOB = "work_log/WORK_LOG_[0-9][0-9][0-9][0-9]-[0-9][0-9].md"


def is_guide_docs_file(path):
    return path in GUIDE_DOC_PATHS or fnmatch.fnmatchcase(path, WORK_LOG_ARCHIVE_GLOB)


def pinned_paths(inventories):
    """Union of hygiene[] members across every item inventory.

    An inventory without a hygiene[] key (item 9's bench inventory, for
    instance) contributes nothing and must not crash the caller.
    """
    paths = set()
    for name in sorted(inventories):
        paths.update(inventories[name].get("hygiene", []))
    return paths


def unexcluded_pinned_paths(inventories, config):
    """Guide docs files in hygiene[] that pinnedPaths does not exclude."""
    excluded = set(
        config.get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", [])
    )
    return {p for p in pinned_paths(inventories) if is_guide_docs_file(p)} - excluded


def check_no_unexcluded_pins(inventories, config):
    """The single assertion the check exists for."""
    unexcluded = unexcluded_pinned_paths(inventories, config)
    if unexcluded:
        raise AssertionError(
            "Guide's docs PR stages evidence-pinned files it does not exclude: "
            f"{sorted(unexcluded)}. A docs PR editing one can never pass the "
            "signoff record check. Exclude it in "
            "guide.docsMaintenance.pinnedPaths in .loom/config.json, or drop "
            "it from the inventory's hygiene[]."
        )


class DocsStagingPins(unittest.TestCase):
    """The real repo state."""

    def test_no_unexcluded_pinned_docs_file(self):
        inventories = {
            p.name: json.loads(p.read_text())
            for p in sorted(MANIFESTS_DIR.glob("item*-inventory.json"))
        }
        self.assertTrue(
            inventories, "no manifests/item*-inventory.json found - glob broke"
        )
        config = json.loads((REPO_ROOT / ".loom/config.json").read_text())
        check_no_unexcluded_pins(inventories, config)


class NegativeCases(unittest.TestCase):
    """Synthetic inventories and config on which the check must fail."""

    def test_emptied_pinned_paths_fails(self):
        inventories = {"item10-inventory.json": {"hygiene": ["README.md"]}}
        config = {"guide": {"docsMaintenance": {"pinnedPaths": []}}}
        with self.assertRaisesRegex(AssertionError, r"\['README\.md'\]"):
            check_no_unexcluded_pins(inventories, config)

    def test_newly_pinned_docs_file_fails(self):
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        }
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        with self.assertRaisesRegex(AssertionError, r"\['WORK_PLAN\.md'\]"):
            check_no_unexcluded_pins(inventories, config)

    def test_inventory_without_hygiene_key_is_tolerated(self):
        inventories = {
            "item9-inventory.json": {"schema_version": 1, "benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        self.assertEqual(pinned_paths(inventories), {"README.md"})

    def test_docs_files_are_the_fixed_list_plus_monthly_archives(self):
        for path in ("WORK_LOG.md", "work_log/WORK_LOG_2026-10.md"):
            self.assertTrue(is_guide_docs_file(path), path)
        for path in ("LICENSE", "work_log/draft.md", "manifests/README.md"):
            self.assertFalse(is_guide_docs_file(path), path)


if __name__ == "__main__":
    unittest.main()
