"""Check that the ROADMAP.md header names a commit in the history of HEAD.

An absent or malformed stamp fails, as does a resolvable commit outside
that history. Ancestry checks skip with a reason in shallow clones or when
the stamped commit is missing. CI uses a full-history checkout.
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ROADMAP_PATH = REPO_ROOT / "ROADMAP.md"

# The stamp lives in the header block near the top of the file; searching
# only the first lines keeps a body quote of the same shape from shadowing
# the header stamp if one is ever added.
_STAMP_SEARCH_LINES = 15
_STAMP_RE = re.compile(r"`main` @ `([0-9a-f]{7,40})`")


def parse_stamp(text):
    """The stamped `main` @ `<sha>` from the ROADMAP.md header block.

    Raises ValueError when the header block carries no parseable stamp: the
    caller fails, it never passes on an unusable anchor.
    """
    header = "\n".join(text.splitlines()[:_STAMP_SEARCH_LINES])
    m = _STAMP_RE.search(header)
    if m is None:
        raise ValueError(
            "no parseable `main` @ `<sha>` status stamp in the first "
            f"{_STAMP_SEARCH_LINES} lines of ROADMAP.md - the header stamp "
            "anchor moved or was removed; restore it or re-point this test"
        )
    return m.group(1)


def _git(args, cwd=REPO_ROOT):
    return subprocess.run(
        ["git"] + args, cwd=str(cwd), capture_output=True, text=True
    )


def is_shallow(cwd=REPO_ROOT):
    r = _git(["rev-parse", "--is-shallow-repository"], cwd)
    if r.returncode != 0:
        raise unittest.SkipTest(
            f"cannot probe shallow state of {cwd} "
            f"(git rev-parse --is-shallow-repository exited {r.returncode}); "
            "cannot judge the stamp"
        )
    return r.stdout.strip() == "true"


def object_missing(sha, cwd=REPO_ROOT):
    return _git(["cat-file", "-e", f"{sha}^{{commit}}"], cwd).returncode != 0


def assert_stamp_ancestor(sha, cwd=REPO_ROOT):
    """The stamp sha is an ancestor of HEAD: pass, fail, or skip-with-reason."""
    if is_shallow(cwd):
        raise unittest.SkipTest(
            f"shallow clone at {cwd}: {sha} may simply be absent from a "
            "truncated object store, so ancestry cannot be judged here "
            "(CI checks out with fetch-depth: 0 to run this for real)"
        )
    if object_missing(sha, cwd):
        raise unittest.SkipTest(
            f"stamped object {sha} is missing from the object store at "
            f"{cwd} (this is the state where --is-ancestor exits 128); "
            "cannot judge ancestry"
        )
    r = _git(["merge-base", "--is-ancestor", sha, "HEAD"], cwd)
    if r.returncode == 1:
        raise AssertionError(
            f"ROADMAP.md stamps `main` @ `{sha}`, which is resolvable but is "
            f"NOT an ancestor of HEAD at {cwd}: a typo, or a sha from an "
            "abandoned branch. Re-stamp the header from a main commit."
        )
    if r.returncode != 0:
        raise unittest.SkipTest(
            f"git merge-base --is-ancestor exited {r.returncode} for {sha} "
            f"({r.stderr.strip()}); cannot judge ancestry"
        )


def _run(args, cwd):
    # Empty stdin, never the caller's: `git hash-object --stdin` would
    # otherwise wait on a terminal or harness socket that never reaches EOF.
    return subprocess.run(
        args, cwd=str(cwd), stdin=subprocess.DEVNULL,
        capture_output=True, text=True)


def scratch_repo(tmp):
    """A two-commit scratch git repo on `main`; returns (repo_path, sha)."""
    repo = Path(tmp) / "scratch"
    repo.mkdir()
    assert _run(["git", "init", "-b", "main", "."], repo).returncode == 0
    _run(["git", "config", "user.email", "stamp-test@example.com"], repo)
    _run(["git", "config", "user.name", "stamp-test"], repo)
    (repo / "design").mkdir()
    (repo / "design" / "root.spice").write_text("* root\n")
    assert _run(["git", "add", "-A"], repo).returncode == 0
    assert _run(["git", "commit", "-m", "root"], repo).returncode == 0
    sha = _run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    return repo, sha


def unrelated_root_commit(repo):
    """A resolvable commit with no parent, outside the scratch repo's
    history - the "typo / abandoned branch" sha as a real object."""
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=str(repo),
        input="unrelated\n", capture_output=True, text=True)
    assert blob.returncode == 0, blob.stderr
    tree = subprocess.run(
        ["git", "mktree"], cwd=str(repo),
        input=f"100644 blob {blob.stdout.strip()}\tx.spice\n",
        capture_output=True, text=True)
    assert tree.returncode == 0, tree.stderr
    commit = _run(
        ["git", "commit-tree", tree.stdout.strip(), "-m", "unrelated root"],
        repo)
    assert commit.returncode == 0, commit.stderr
    return commit.stdout.strip()


class RoadmapHeaderStamp(unittest.TestCase):
    """The real repo state."""

    def test_header_stamp_is_parseable(self):
        # ValueError propagates as a test error: an absent/unparseable
        # stamp must fail, never pass vacuously.
        parse_stamp(ROADMAP_PATH.read_text(encoding="utf-8"))

    def test_stamp_sha_is_ancestor_of_head(self):
        sha = parse_stamp(ROADMAP_PATH.read_text(encoding="utf-8"))
        assert_stamp_ancestor(sha)


class StampParsing(unittest.TestCase):
    """Fixture-driven proof an unusable anchor fails."""

    def test_absent_header_fails(self):
        with self.assertRaises(ValueError):
            parse_stamp("# Roadmap\n\nNo status line here.\n")

    def test_stamp_with_wrong_shape_fails(self):
        with self.assertRaises(ValueError):
            parse_stamp("**Status as of 2026-11-15; main at a3cb225.**\n")

    def test_abbreviated_and_full_sha_both_parse(self):
        text = "**Status as of 2026-11-15, `main` @ `a3cb225f`; ok.**\n"
        self.assertEqual(parse_stamp(text), "a3cb225f")
        full = "a" * 40
        self.assertEqual(
            parse_stamp(f"**`main` @ `{full}`; ok.**\n"), full)

    def test_body_shadowing_is_ignored(self):
        # A quote of the stamp shape deeper in the file must not satisfy
        # the header search.
        body = "# Roadmap\n\n" + "\n" * 20 + "see `main` @ `1111111`\n"
        with self.assertRaises(ValueError):
            parse_stamp(body)


class StampAncestry(unittest.TestCase):
    """Fixture-driven ancestry outcomes in throwaway scratch repos."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="roadmap-stamp-")
        self.addCleanup(self._tmp.cleanup)
        self.repo, self.root_sha = scratch_repo(self._tmp.name)

    def test_resolvable_non_ancestor_fails(self):
        sha = unrelated_root_commit(self.repo)
        with self.assertRaises(AssertionError) as ctx:
            assert_stamp_ancestor(sha, cwd=self.repo)
        self.assertIn("NOT an ancestor", str(ctx.exception))
        self.assertIn(sha[:7], str(ctx.exception))

    def test_ancestor_passes(self):
        assert_stamp_ancestor(self.root_sha, cwd=self.repo)

    def test_missing_object_skips_not_fails(self):
        missing = _run(
            ["git", "hash-object", "--stdin"], self.repo).stdout.strip()
        with self.assertRaises(unittest.SkipTest) as ctx:
            assert_stamp_ancestor(missing, cwd=self.repo)
        self.assertIn("missing from the object store", str(ctx.exception))

    def test_shallow_clone_skips_not_fails(self):
        clone = Path(self._tmp.name) / "shallow"
        r = _run(
            ["git", "clone", "--depth", "1",
             f"file://{self.repo.resolve()}", str(clone)], self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        with self.assertRaises(unittest.SkipTest) as ctx:
            assert_stamp_ancestor(self.root_sha, cwd=clone)
        self.assertIn("shallow clone", str(ctx.exception))


class HelperStdin(unittest.TestCase):
    """`_run` children never hold the test runner's stdin."""

    def test_run_child_does_not_inherit_callers_stdin(self):
        # Stand a pipe that never reaches EOF in for fd 0: the shape of a
        # terminal or an agent harness socket, where an inheriting
        # `git hash-object --stdin` waits forever. The child reports which
        # file its stdin is instead of reading it, so a regression fails
        # here rather than hanging the suite.
        read_end, write_end = os.pipe()
        saved = os.dup(0)
        try:
            os.dup2(read_end, 0)
            inherited = os.fstat(read_end)
            r = _run(
                [sys.executable, "-c",
                 "import os; s = os.fstat(0); print(s.st_dev, s.st_ino)"],
                REPO_ROOT)
        finally:
            os.dup2(saved, 0)
            for fd in (saved, read_end, write_end):
                os.close(fd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(
            r.stdout.split(),
            [str(inherited.st_dev), str(inherited.st_ino)],
            "_run handed the caller's stdin to its child")


if __name__ == "__main__":
    unittest.main()
