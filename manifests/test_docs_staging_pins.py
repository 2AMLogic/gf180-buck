"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's stage_docs_paths() filters its candidate files against the repository's
guide.docsMaintenance.pinnedPaths configuration. Some files it stages are
evidence-pinned: their content hash is committed in a
manifests/item*-inventory.json hygiene[] attestation, and CI re-verifies it on
every PR, so a docs PR that edits a pinned file without re-attesting can never
pass. See "Item 10 (repo hygiene) and the verdict of record" in
manifests/README.md for the regeneration cascade a pinned edit must perform.

This test is green while the overlap between the staged set and the pinned set
is exactly ALLOWED_OVERLAP, and goes red with a named cause if a future Loom
resync widens the staged set onto another pinned file or shrinks it off the
allowlist. A missing or unreadable staging rule also fails the test.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE_PATH = REPO_ROOT / ".loom" / "roles" / "guide-documents.md"
CONFIG_PATH = REPO_ROOT / ".loom" / "config.json"
MANIFESTS_DIR = Path(__file__).resolve().parent

# Pinned paths Guide's docs PR is known to stage today. Each entry here must be
# covered by the regeneration recipe in manifests/README.md (item-10 section).
# A new overlap is a deliberate change: extend the recipe and this allowlist
# together, or stop staging the file.
ALLOWED_OVERLAP = {"README.md"}


def staged_paths(guide_text, config):
    """Run create_docs_pr up to its staged-file snapshot in a scratch repository."""

    def function(name):
        match = re.search(rf"^{name}\(\)\s*\{{\n.*?^\}}$", guide_text, re.M | re.S)
        if not match:
            raise ValueError(f"{name} staging anchor moved - re-point this test")
        return match.group()

    snapshot = '\n  DOCS_CHANGED_FILES="$(git -C "$DOCS_WT" diff --cached --name-only | paste -sd, -)"\n'
    staging, boundary, _ = function("create_docs_pr").partition(snapshot)
    if not boundary:
        raise ValueError("create_docs_pr snapshot anchor moved - re-point this test")
    if not re.search(r"^ +stage_docs_paths *$", staging, re.M):
        raise ValueError("create_docs_pr staging anchor moved - expected stage_docs_paths")

    archive_glob = re.search(r"^WORK_LOG_ARCHIVE_GLOB='[^'\n]+'$", guide_text, re.M)
    if not archive_glob:
        raise ValueError("WORK_LOG_ARCHIVE_GLOB anchor moved - re-point this test")

    # Capture the index at Guide's snapshot using NUL-delimited paths. The
    # rest of create_docs_pr commits, pushes and opens a PR.
    script = "\n".join([
        archive_glob.group(),
        function("docs_pinned_paths"),
        function("stage_docs_paths"),
        staging,
        '  git -C "$DOCS_WT" diff --cached --name-only -z > "$DOCS_WT/.git/staged-paths"',
        "}",
        "create_docs_pr",
    ])
    with tempfile.TemporaryDirectory() as tmp:
        # Read pins from config even when the invoking shell has Guide's test
        # override set. Keep inherited GIT_* settings out of both repositories.
        env = {"PATH": os.environ["PATH"], "DOCS_WT": tmp}
        # Use the real tracked filenames so a new candidate (including a nested
        # path) can be staged. Only the scratch repository receives Git writes.
        subprocess.run(
            ["git", "checkout-index", "--all", f"--prefix={tmp}/"],
            cwd=REPO_ROOT, env=env, check=True,
        )
        (Path(tmp) / ".loom" / "config.json").write_text(json.dumps(config))
        subprocess.run(["git", "init", "-q"], cwd=tmp, env=env, check=True)
        # docs_pinned_paths suppresses jq errors, so a missing jq must be loud.
        subprocess.run(["jq", "--version"], env=env, stdout=subprocess.DEVNULL, check=True)
        run = subprocess.run(
            ["bash", "-eu", "-c", script],
            cwd=tmp, env=env, capture_output=True, text=True,
        )
        if run.returncode:
            raise ValueError(f"create_docs_pr staging failed ({run.returncode}): {run.stderr.strip()}")
        snapshot_path = Path(tmp) / ".git" / "staged-paths"
        if not snapshot_path.exists():
            raise ValueError("create_docs_pr returned before its staged-file snapshot")
        staged = snapshot_path.read_bytes()
    return {os.fsdecode(path) for path in staged.split(b"\0") if path}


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
            f"together, or stop staging the file. {direction}"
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
        staged = staged_paths(GUIDE_PATH.read_text(), json.loads(CONFIG_PATH.read_text()))
        check_overlap(staged & pinned_paths(inventories))

    def test_unreadable_staging_rule_fails(self):
        guide = GUIDE_PATH.read_text()
        for anchor in ("create_docs_pr() {", "stage_docs_paths() {",
                       "docs_pinned_paths() {", "  stage_docs_paths\n",
                       "WORK_LOG_ARCHIVE_GLOB=", "  DOCS_CHANGED_FILES="):
            with self.subTest(anchor=anchor), self.assertRaisesRegex(ValueError, "anchor moved"):
                staged_paths(guide.replace(anchor, "missing"), {})

    def test_invalid_staging_command_fails_even_after_a_valid_add(self):
        guide = GUIDE_PATH.read_text().replace(
            "stage_docs_paths() {\n",
            'stage_docs_paths() {\n  git add -- README.md\n  git add -- "$undefined_path"\n',
        )
        with self.assertRaisesRegex(ValueError, "undefined_path"):
            staged_paths(guide, {})


class NegativeCases(unittest.TestCase):
    """Fixture-driven checks for changes to the evidence overlap."""

    def test_pinned_file_staged_by_caller_fails(self):
        guide = GUIDE_PATH.read_text().replace(
            "  stage_docs_paths\n",
            '  stage_docs_paths\n  git -C "$DOCS_WT" add -- LICENSE\n',
        )
        staged = staged_paths(guide, json.loads(CONFIG_PATH.read_text()))
        with self.assertRaisesRegex(AssertionError, r"Extra pinned paths staged: \['LICENSE'\]"):
            check_overlap(staged & {"README.md", "LICENSE"})

    def test_widened_staged_set_fails(self):
        # Staging line widened onto a second pinned path (LICENSE is in
        # item10's hygiene[]): the overlap check must reject it, naming the
        # extra path and pointing at the recipe.
        guide = GUIDE_PATH.read_text().replace(
            "stage_docs_paths() {\n", 'stage_docs_paths() {\n  git add -- LICENSE\n'
        )
        staged = staged_paths(guide, {})
        inventories = {
            "item9-inventory.json": {"schema_version": 1},
            "item10-inventory.json": {
                "hygiene": ["README.md", "LICENSE"],
            },
        }
        overlap = staged & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("LICENSE", str(ctx.exception))

    def test_new_pinned_inventory_fails(self):
        # Same staging line, but a future inventory pins WORK_PLAN.md: the
        # glob must pick the new inventory up and the check must fail.
        staged = {"WORK_LOG.md", "WORK_PLAN.md", "README.md"}
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        }
        overlap = staged & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("WORK_PLAN.md", str(ctx.exception))

    def test_shrunk_overlap_message_names_the_stale_allowlist_entry(self):
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        staged = staged_paths(GUIDE_PATH.read_text(), config)
        self.assertIn("WORK_PLAN.md", staged)
        inventories = {
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        overlap = staged & pinned_paths(inventories)
        with self.assertRaises(AssertionError) as ctx:
            check_overlap(overlap)
        self.assertIn("no longer staged", str(ctx.exception))
        self.assertIn("README.md", str(ctx.exception))

    def test_inventory_without_hygiene_key_is_tolerated(self):
        staged = {"WORK_LOG.md", "WORK_PLAN.md", "README.md"}
        inventories = {
            "item9-inventory.json": {"schema_version": 1, "benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
        }
        overlap = staged & pinned_paths(inventories)
        check_overlap(overlap)  # no crash, and still exactly the allowlist


if __name__ == "__main__":
    unittest.main()
