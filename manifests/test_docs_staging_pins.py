"""Tripwire: Guide's docs staging set vs evidence-pinned hygiene files.

Guide's create_docs_pr() in .loom/roles/guide-documents.md stages fixed docs
through stage_docs_paths(), subject to guide.docsMaintenance.pinnedPaths.
The content hashes of hygiene[] files in manifests/item*-inventory.json are
checked on every PR. See the item-10 recipe in manifests/README.md for the
regeneration steps required when editing one of those files.

The overlap between staged and evidence-pinned paths must equal ALLOWED_OVERLAP.
A change in either direction requires review. An unparseable staging anchor
also fails the test.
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

_ANCHOR_MOVED = "the `create_docs_pr` staging anchor moved - re-point this test"


def shell_function(text, name):
    match = re.search(rf"^{name}\(\)\s*\{{.*?^\}}", text, re.M | re.S)
    if match is None:
        raise ValueError(_ANCHOR_MOVED)
    return match.group()


def literal_add_paths(body):
    """Fixed git add arguments, excluding shell-expanded archive and hook paths."""
    paths = set()
    for add in re.finditer(r"^\s*git\s+(?:-C\s+\S+\s+)?add\s+(.+)$", body, re.M):
        for token in add.group(1).split():
            token = token.strip("'\"")
            if token.startswith("-") or "$" in token or "`" in token:
                continue
            paths.add(token)
    return paths


def run_staging_helper(helper, fixture_paths, excluded):
    """Exercise the extracted helper with unstaged files and read Git's index."""
    with tempfile.TemporaryDirectory() as tmp:
        for name in fixture_paths:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
                raise ValueError(f"Invalid staging fixture path: {name}")
            target = Path(tmp) / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("document edit\n")

        # Intent-to-add makes every fixture edit visible to git diff. Only a
        # subsequent git add by the helper puts its contents in the cached diff.
        script = f"""
git init -q
git add -N -f -- .
docs_pinned_paths() {{ printf '%s\\n' "$CONFIGURED_PINS"; }}
{helper}
stage_docs_paths >&2
git diff --cached --name-only -z
"""
        result = subprocess.run(
            ["bash", "-eu", "-c", script], cwd=tmp, capture_output=True, timeout=10,
            env={
                "PATH": os.environ["PATH"], "HOME": tmp, "DOCS_WT": tmp,
                "CONFIGURED_PINS": " ".join(excluded),
            },
        )
        if result.returncode:
            raise ValueError(f"Guide staging helper failed: {os.fsdecode(result.stderr)}")
        return {os.fsdecode(path) for path in result.stdout.split(b"\0") if path}


def staged_paths(guide_text, excluded=(), inventory_paths=()):
    """Collect direct additions and the fixed paths staged through the helper."""
    create = re.sub(r"\\\n\s*", " ", shell_function(guide_text, "create_docs_pr"))
    paths = literal_add_paths(create)
    if re.search(r"^\s*stage_docs_paths\s*$", create, re.M):
        stage = shell_function(guide_text, "stage_docs_paths")
        joined = re.sub(r"\\\n\s*", " ", stage)
        loop = re.search(r"^\s*for doc_path in ([^;\n]+);\s*do\s*$", joined, re.M)
        if loop is None:
            raise ValueError(_ANCHOR_MOVED)
        candidates = loop.group(1).split()
        if not candidates or any(not re.fullmatch(r"[\w./-]+", path) for path in candidates):
            raise ValueError(_ANCHOR_MOVED)
        # Include pins outside the loop so any way of staging one is observable.
        fixture_paths = set(candidates) | set(inventory_paths) | literal_add_paths(joined)
        paths.update(run_staging_helper(stage, fixture_paths, excluded))
    elif not paths:
        raise ValueError(_ANCHOR_MOVED)
    return paths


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
        config = json.loads(CONFIG_PATH.read_text())
        excluded = config.get("guide", {}).get("docsMaintenance", {}).get("pinnedPaths", [])
        pins = pinned_paths(inventories)
        overlap = staged_paths(GUIDE_PATH.read_text(), excluded, pins) & pins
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
    """Fixture-driven checks for staging and inventory changes."""

    def test_preseeded_staging_list_names_extra_pinned_path(self):
        text = (
            'stage_docs_paths() {\n'
            '  local staged_paths="LICENSE"\n'
            '  for doc_path in README.md; do\n'
            '    staged_paths="$staged_paths $doc_path"\n'
            '  done\n'
            '  git -C "$DOCS_WT" add -- $staged_paths\n'
            '}\n'
            'create_docs_pr() {\n'
            '  stage_docs_paths\n'
            '}\n'
        )
        inventory_paths = {"README.md", "LICENSE"}
        overlap = staged_paths(text, inventory_paths=inventory_paths) & inventory_paths
        with self.assertRaisesRegex(AssertionError, "Extra pinned paths staged: .*LICENSE"):
            check_overlap(overlap)

    def test_delegated_staging_honors_exclusions_and_keeps_direct_adds(self):
        text = (
            'stage_docs_paths() {\n'
            '  local pinned_paths="$(docs_pinned_paths)" staged_paths=""\n'
            '  for doc_path in README.md WORK_PLAN.md LICENSE; do\n'
            '    case " $pinned_paths " in *" $doc_path "*) continue ;; esac\n'
            '    staged_paths="$staged_paths $doc_path"\n'
            '  done\n'
            '  git -C "$DOCS_WT" add -- $staged_paths\n'
            '}\n'
            'create_docs_pr() {\n'
            '  stage_docs_paths\n'
            '  git -C "$DOCS_WT" add -- LICENSE\n'
            '  git -C "$DOCS_WT" add -- "$archive_rel"\n'
            '}\n'
        )
        self.assertEqual(staged_paths(text), {"README.md", "WORK_PLAN.md", "LICENSE"})
        self.assertEqual(
            staged_paths(text, {"README.md", "LICENSE"}), {"WORK_PLAN.md", "LICENSE"}
        )
        with self.assertRaisesRegex(ValueError, "anchor moved"):
            staged_paths(text.replace("WORK_PLAN.md", "$other_docs"))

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
        # If README.md stops being staged, the overlap shrinks: the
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
