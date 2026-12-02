"""Check Guide's docs PR staging against the item inventories' hygiene evidence.

Run Guide's staging code in a temporary repository with edits to every candidate
and evidence-pinned file. The resulting index must overlap the inventories in
exactly ALLOWED_OVERLAP. See manifests/README.md for the regeneration recipe
required when a docs PR changes an allowlisted file.
"""

import json
import os
import re
import subprocess
import tempfile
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

DOC_PATHS = {"WORK_LOG.md", "WORK_PLAN.md", "README.md"}
_ANCHOR_MOVED = "the `create_docs_pr` staging anchor moved - re-point this test"


def staging_script(guide):
    """Extract the caller up to its local commit, including its staging helpers."""
    caller = re.search(r"^create_docs_pr\(\) \{\n(.*?)^\}$", guide, re.M | re.S)
    if caller is None:
        raise ValueError(_ANCHOR_MOVED)
    commit = re.search(r'^  git -C "\$DOCS_WT" commit -m ', caller[1], re.M)
    if commit is None:
        raise ValueError(_ANCHOR_MOVED)

    # The older Guide stages paths directly and does not define these helpers.
    setup = re.findall(
        r"^WORK_LOG_ARCHIVE_GLOB=[^\n]+$|"
        r"^(?:docs_pinned_paths|stage_docs_paths)\(\) \{\n.*?^\}$",
        guide, re.M | re.S,
    )
    return "\n".join([
        *setup,
        "should_defer_for_pool_pressure() { return 1; }",
        "create_docs_pr() {",
        caller[1][:commit.start()],
        "}",
        "create_docs_pr",
    ])


def staged_paths(guide, evidence_paths=(), config=None):
    script = staging_script(guide)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = {
            "PATH": os.environ["PATH"],
            "HOME": tmp,
            "GIT_CONFIG_NOSYSTEM": "1",
            "DOCS_WT": tmp,
        }

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=root, env=env)

        # Start from tracked files so Git sees changes even for tracked-only adds.
        paths = DOC_PATHS.union(evidence_paths)
        for name in paths:
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or ".git" in relative.parts:
                raise ValueError(f"invalid fixture path: {name}")
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("base\n")
        loom = root / ".loom"
        (loom / "scripts").mkdir(parents=True, exist_ok=True)
        (loom / "config.json").write_text(json.dumps(config or {}))
        # create_docs_pr releases its lock when all candidate files are pinned.
        lock = loom / "scripts" / "docs-guide-lock.sh"
        lock.write_text("#!/bin/sh\nexit 0\n")
        lock.chmod(0o755)
        git("init", "-q")
        git("add", ".")
        git(
            "-c", "user.name=test", "-c", "user.email=test@localhost",
            "commit", "-qm", "baseline",
        )
        for name in paths:
            with (root / name).open("a") as f:
                f.write("\n")

        run = subprocess.run(
            ["bash", "-eu", "-o", "pipefail", "-c", script], cwd=root, env=env,
            capture_output=True, text=True, timeout=10,
        )
        if run.returncode:
            raise ValueError(f"Guide staging failed: {run.stderr.strip()}")
        names = git("diff", "--cached", "--name-only", "-z")
        return {os.fsdecode(name) for name in names.split(b"\0") if name}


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
    def test_staged_overlap_matches_allowlist(self):
        inventories = {
            p.name: json.loads(p.read_text())
            for p in MANIFESTS_DIR.glob("item*-inventory.json")
        }
        self.assertTrue(inventories, "no manifests/item*-inventory.json found")
        self.assertFalse(
            (REPO_ROOT / ".loom/docs-post-stage.sh").exists(),
            "Guide has a repo-specific post-stage hook; exercise it in the fixture",
        )
        evidence = pinned_paths(inventories)
        config = json.loads((REPO_ROOT / ".loom/config.json").read_text())
        check_overlap(staged_paths(GUIDE_PATH.read_text(), evidence, config) & evidence)

    def test_installed_guide_reads_and_applies_configured_pins(self):
        guide = GUIDE_PATH.read_text()
        unpinned = staged_paths(guide)
        self.assertIn("README.md", unpinned)
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        self.assertEqual(staged_paths(guide, config=config), unpinned - {"README.md"})

    def test_archive_loop_only_stages_matching_archives(self):
        archive = "work_log/WORK_LOG_2026-01.md"
        stray = "work_log/notes.md"
        paths = staged_paths(GUIDE_PATH.read_text(), {archive, stray})
        self.assertIn(archive, paths)
        self.assertNotIn(stray, paths)


def fixture_guide(staging, helpers=""):
    return (
        helpers + "\ncreate_docs_pr() {\n" + staging + "\n"
        '  git -C "$DOCS_WT" commit -m "docs"\n}\n'
    )


class NegativeCases(unittest.TestCase):
    def test_extra_literal_on_helper_add_is_seen(self):
        helper = """stage_docs_paths() {
  local doc_path staged_paths=""
  for doc_path in WORK_PLAN.md README.md; do
    staged_paths="$staged_paths $doc_path"
  done
  git -C "$DOCS_WT" add -- $staged_paths LICENSE
}"""
        evidence = {"README.md", "LICENSE"}
        paths = staged_paths(fixture_guide("  stage_docs_paths", helper), evidence)
        with self.assertRaisesRegex(AssertionError, "Extra pinned paths staged.*LICENSE"):
            check_overlap(paths & evidence)

    def test_direct_and_helper_staging_both_count(self):
        helper = """stage_docs_paths() {
  git -C "$DOCS_WT" add -- LICENSE
}"""
        caller = '  git -C "$DOCS_WT" add -- README.md\n  stage_docs_paths'
        self.assertEqual(
            staged_paths(fixture_guide(caller, helper), {"LICENSE"}),
            {"README.md", "LICENSE"},
        )

    def test_helper_without_pin_filter_really_stages_configured_pin(self):
        helper = """stage_docs_paths() {
  git -C "$DOCS_WT" add -- README.md
}"""
        config = {"guide": {"docsMaintenance": {"pinnedPaths": ["README.md"]}}}
        paths = staged_paths(fixture_guide("  stage_docs_paths", helper), config=config)
        self.assertEqual(paths, {"README.md"})

    def test_missing_staging_boundary_fails(self):
        for text in ("docs_pr() {\n}\n", "create_docs_pr() {\n  git add README.md\n}\n"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "anchor moved"):
                staged_paths(text)

    def test_unknown_staging_fails_even_after_a_recognized_add(self):
        text = fixture_guide("  git add README.md\n  unknown_staging_helper")
        with self.assertRaisesRegex(ValueError, "unknown_staging_helper"):
            staged_paths(text)

    def test_new_inventory_pin_detected_with_legacy_direct_staging(self):
        evidence = pinned_paths({
            "item9-inventory.json": {"benches": ["a.sh"]},
            "item10-inventory.json": {"hygiene": ["README.md"]},
            "item11-inventory.json": {"hygiene": ["WORK_PLAN.md"]},
        })
        text = fixture_guide('  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md README.md')
        paths = staged_paths(text, evidence)
        with self.assertRaisesRegex(AssertionError, "Extra pinned paths staged.*WORK_PLAN.md"):
            check_overlap(paths & evidence)

    def test_shrunk_overlap_names_stale_allowlist_entry(self):
        text = fixture_guide('  git -C "$DOCS_WT" add WORK_LOG.md WORK_PLAN.md')
        with self.assertRaisesRegex(AssertionError, "no longer staged.*README.md"):
            check_overlap(staged_paths(text) & {"README.md"})


if __name__ == "__main__":
    unittest.main()
