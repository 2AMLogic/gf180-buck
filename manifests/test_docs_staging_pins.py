"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's create_docs_pr() calls stage_docs_paths() in .loom/roles/guide-documents.md.
The helper skips files listed in guide.docsMaintenance.pinnedPaths. Any file
whose content hash is committed in a manifests/item*-inventory.json hygiene[]
attestation is re-verified by CI on every PR, so a docs PR that edits a pinned
file without re-attesting can never pass. See "Item 10 (repo hygiene) and the
verdict of record" in manifests/README.md for the regeneration cascade a pinned
edit must perform.

This test is green while the overlap between the staged set and the pinned set
is exactly ALLOWED_OVERLAP, and goes red with a named cause if a future Loom
resync widens the staged set onto another pinned file or shrinks it off the
allowlist. An unrecognized staging set raises ValueError.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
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


def staging_fixture(guide_text):
    """Extract Guide's staging code and the literal doc paths it expects on disk."""

    def function(name):
        match = re.search(rf"^{name}\(\) *\{{\n.*?^\}}$", guide_text, re.M | re.S)
        if not match:
            raise ValueError(f"{_ANCHOR_MOVED}: missing {name}()")
        return match.group()

    caller = function("create_docs_pr")
    snapshot = re.search(r"^[ \t]*DOCS_CHANGED_FILES=", caller, re.M)
    archive_glob = re.search(r"^WORK_LOG_ARCHIVE_GLOB=.+$", guide_text, re.M)
    if not snapshot or not archive_glob:
        raise ValueError(_ANCHOR_MOVED)
    staging = caller[:snapshot.start()]
    if not re.search(r"^[ \t]*stage_docs_paths[ \t]*$", staging, re.M):
        raise ValueError(f"{_ANCHOR_MOVED}: missing stage_docs_paths call")

    helper = function("stage_docs_paths")
    loop = re.search(
        r"^[ \t]*for doc_path in ([\w./-]+(?:[ \t]+[\w./-]+)*); do$", helper, re.M
    )
    if not loop:
        raise ValueError(f"{_ANCHOR_MOVED}: expected a literal doc_path list")

    script = "\n".join((
        archive_glob.group(),
        function("docs_pinned_paths"),
        helper,
        staging + "}",
        "create_docs_pr",
    ))
    return script, set(loop.group(1).split())


def staged_paths(guide_text, candidates=(), config=None):
    """Observe the Git index with all fixed docs and candidate pins modified."""
    script, docs = staging_fixture(guide_text)
    paths = docs.union(candidates)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        # Keep the scratch index, Git configuration and Guide overrides local.
        env = {
            "PATH": os.environ["PATH"], "HOME": tmp, "DOCS_WT": tmp,
            "GIT_CONFIG_NOSYSTEM": "1",
        }

        def run(*args):
            return subprocess.run(
                args,
                cwd=repo,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
                timeout=15,
            ).stdout

        for name in paths:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
                raise ValueError(f"Expected a repository-relative file: {path}")
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).touch()
        (repo / ".loom").mkdir(exist_ok=True)
        config = config or {}
        (repo / ".loom/config.json").write_text(json.dumps(config))
        if shutil.which("jq") is None:
            pins = config.get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", [])
            # Guide falls back to jq for an empty override. A space matches no path.
            env["LOOM_GUIDE_DOCS_PINNED_PATHS"] = " ".join(pins) or " "
        run("git", "init", "-q")
        run("git", "add", ".")
        run(
            "git", "-c", "user.name=Guide", "-c", "user.email=guide@example.invalid",
            "commit", "-qm", "Fixture baseline",
        )
        for path in paths:
            with (repo / path).open("a") as f:
                f.write("\n")
        try:
            run("bash", "-euo", "pipefail", "-c", script)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"Guide staging failed: {os.fsdecode(exc.stderr).strip()}") from exc
        names = run("git", "diff", "--cached", "--name-only", "-z")
        return set(os.fsdecode(names).split("\0")[:-1])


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
            ("\nstage_docs_paths() {", "\nrenamed() {"),
            ("for doc_path in ", 'for doc_path in "$MORE_DOCS" '),
        ):
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, "anchor moved"):
                staged_paths(guide.replace(old, new))

    def test_missing_staging_call_fails(self):
        guide = GUIDE_PATH.read_text().replace("\n  stage_docs_paths\n", "\n")
        with self.assertRaisesRegex(ValueError, "anchor moved.*stage_docs_paths"):
            staged_paths(guide)

    def test_unresolved_staging_input_fails(self):
        guide = GUIDE_PATH.read_text().replace('staged_paths=""', 'staged_paths="$MORE_DOCS"')
        with self.assertRaisesRegex(ValueError, "Guide staging failed: .*MORE_DOCS"):
            staged_paths(guide)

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
        guide = GUIDE_PATH.read_text().replace('staged_paths=""', 'staged_paths="LICENSE"')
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
