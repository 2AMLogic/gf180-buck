"""Tests for sim/setup-pdk.sh against a stand-in for gh: no network, no real PDK.

The installer takes the revision, variant and model-file hashes from a pin
file, so every test hands it a fixture pin (through PDK_PIN_FILE, the hook
sim/env.sh documents) whose two model files are a few synthetic bytes. A stub
`gh` first on PATH logs its argv (one argument per line, a blank line after
each call) and copies fixture .tar.zst assets into the requested --dir
instead of downloading. The assets are laid out like the volare release: each
carries gf180mcuD/<subtree>, with a decoy gf180mcuA beside it.

$GH_STUB_MODE=fail makes the stub exit 1. $GH_STUB_HOOK, when set, is a shell
command the stub runs after the copy (the "another run published first" race).

Run: python3 -I -m unittest discover sim/lib
"""

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

SIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPT = os.path.join(SIM, "setup-pdk.sh")
BASH = shutil.which("bash") or "/bin/bash"
VARIANT = "gf180mcuD"
DECOY_VARIANT = "gf180mcuA"
REV = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
OTHER_REV = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
MODEL = "libs.tech/ngspice/sm141064.ngspice"
DESIGN = "libs.tech/ngspice/design.ngspice"
IP = "libs.ref/gf180mcu_fd_io/top.spice"
FILES = {MODEL: b".model fixture_nmos nmos\n", DESIGN: b"* fixture corner defaults\n"}
SYMBOLS = (
    "cap_mim_2f0fF.sym", "nfet_03v3.sym", "nfet_06v0.sym",
    "pfet_03v3.sym", "pfet_06v0.sym", "ppolyf_u.sym",
)
SYMBOL_FILES = {f"libs.tech/xschem/symbols/{name}": b"v {fixture symbol}\n" for name in SYMBOLS}
INSTALL_FILES = {**FILES, **SYMBOL_FILES}
TAMPERED = {**INSTALL_FILES, MODEL: b".model fixture_nmos nmos, tampered\n"}
SCRUB = (
    "GF180_PDK_PATH",
    "PDK",
    "PDK_ROOT",
    "GF180_PDK_DEST",
    "XDG_CACHE_HOME",
    "PDK_PIN_FILE",
    "GH_STUB_LOG",
    "GH_STUB_ASSETS",
    "GH_STUB_MODE",
    "GH_STUB_HOOK",
)

GH_STUB = r"""#!/usr/bin/env bash
set -euo pipefail
[[ "${1:-}" != --fixture-probe ]] || exit 0
printf '%s\n' "$@" >> "$GH_STUB_LOG"
echo >> "$GH_STUB_LOG"
[[ "${GH_STUB_MODE:-ok}" == ok ]] || { echo "gh: simulated download failure" >&2; exit 1; }
dir=""
while [[ $# -gt 0 ]]; do
  case "$1" in --dir) dir="$2"; shift 2 ;; *) shift ;; esac
done
[[ -n "$dir" ]] || { echo "gh stub: no --dir" >&2; exit 2; }
cp "$GH_STUB_ASSETS"/*.tar.zst "$dir/"
[[ -z "${GH_STUB_HOOK:-}" ]] || bash -c "$GH_STUB_HOOK"
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_files(base, tree):
    for rel, content in tree.items():
        path = os.path.join(base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content)


def snapshot(base):
    found = {}
    for dirpath, _dirs, names in os.walk(base):
        for name in names:
            path = os.path.join(dirpath, name)
            with open(path, "rb") as fh:
                found[os.path.relpath(path, base)] = sha256(fh.read())
    return found


def snapshot_of(tree):
    return {rel: sha256(data) for rel, data in tree.items()}


def have_zstd():
    if not shutil.which("zstd"):
        return False
    probe = subprocess.run(["tar", "-I", "zstd", "-cf", os.devnull, "-T", os.devnull], check=False)
    return probe.returncode == 0


def make_assets(assets_dir, variant, files):
    os.makedirs(assets_dir)
    layouts = [
        (
            "common",
            {
                **{variant + "/" + rel: data for rel, data in files.items()},
                DECOY_VARIANT + "/" + MODEL: b"decoy model, must not be installed\n",
            },
        ),
        ("gf180mcu_fd_io", {variant + "/" + IP: b"* fixture ip\n"}),
    ]
    for name, tree in layouts:
        stage = tempfile.mkdtemp()
        try:
            write_files(stage, tree)
            members = sorted({rel.split("/", 1)[0] for rel in tree})
            subprocess.run(
                ["tar", "-I", "zstd", "-cf", os.path.join(assets_dir, name + ".tar.zst"), "-C", stage, *members],
                check=True,
            )
        finally:
            shutil.rmtree(stage, ignore_errors=True)


def writer_script(tree):
    lines = ["#!/usr/bin/env bash", "set -euo pipefail"]
    for rel, data in tree.items():
        lines.append(f'mkdir -p "$1/{os.path.dirname(rel)}"')
        lines.append(f'printf %s {shlex.quote(data.decode())} > "$1/{rel}"')
    return "\n".join(lines) + "\n"


class SetupPdkFixture(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home = os.path.join(self.root, "home")
        self.bin = os.path.join(self.root, "bin")
        os.makedirs(self.home)
        os.makedirs(self.bin)
        stub = os.path.join(self.bin, "gh")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write(GH_STUB)
        os.chmod(stub, 0o755)
        self.pin = os.path.join(self.root, "pdk.json")
        self.write_pin(self.pin)
        self.log = os.path.join(self.root, "gh-calls.log")
        self.assets = os.path.join(self.root, "assets")
        self.dest = os.path.join(self.root, "dest")

    def write_hook(self, name, tree):
        hook = os.path.join(self.root, name)
        with open(hook, "w", encoding="utf-8") as fh:
            fh.write(writer_script(tree))
        os.chmod(hook, 0o755)
        return hook

    def write_pin(self, path, revision=REV, variant=VARIANT, files=FILES):
        pin = {
            "pdk": "gf180mcu",
            "variant": variant,
            "revision": revision,
            "model_files": {rel: sha256(data) for rel, data in files.items()},
            "model_files_hash": "sha256",
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(pin, fh, indent=2)

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in SCRUB}
        env.update(
            HOME=self.home,
            PATH=self.bin + os.pathsep + os.environ.get("PATH", os.defpath),
            PDK_PIN_FILE=self.pin,
            GH_STUB_LOG=self.log,
            GH_STUB_ASSETS=self.assets,
        )
        env.update(extra)
        return env

    def run_setup(self, *args, **extra):
        proc = subprocess.run(
            [BASH, SCRIPT, *args], cwd=self.root, env=self.env(**extra), capture_output=True, text=True, check=False
        )
        return proc, self.gh_calls()

    def gh_calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [record.split("\n") for record in fh.read().split("\n\n") if record]

    def install(self, dest=None, revision=REV, variant=VARIANT, files=INSTALL_FILES):
        base = os.path.join(dest or self.dest, "versions", revision, variant)
        write_files(base, files)
        return base

    def assert_rejected(self, proc, token, *details):
        self.assertNotEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn(f"setup-pdk.sh: {token}:", proc.stderr)
        for detail in details:
            self.assertIn(detail, proc.stderr)


class EnvGateTests(SetupPdkFixture):
    """The repository's own gate, sim/env.sh, on a fixture tree."""

    def run_env(self, variant_dir):
        return subprocess.run(
            [BASH, "-c", 'source "$1"', "bash", os.path.join(SIM, "env.sh")],
            cwd=self.root,
            env=self.env(GF180_PDK_PATH=variant_dir),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_accepts_the_pinned_revision_and_model_bytes(self):
        proc = self.run_env(self.install())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertIn(f"variant={VARIANT} revision={REV}", proc.stdout)

    def test_rejects_a_wrong_revision_path(self):
        proc = self.run_env(self.install(revision=OTHER_REV))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(f"PDK_MISMATCH: installed revision '{OTHER_REV}'", proc.stderr)
        self.assertIn(f"!= pinned '{REV}'", proc.stderr)

    def test_rejects_tampered_model_bytes(self):
        proc = self.run_env(self.install(files=TAMPERED))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(
            f"PDK_MISMATCH: {MODEL} sha256 {sha256(TAMPERED[MODEL])} != pinned {sha256(FILES[MODEL])}",
            proc.stderr,
        )

    def test_rejects_a_partial_install(self):
        proc = self.run_env(self.install(files={MODEL: FILES[MODEL]}))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(DESIGN, proc.stderr)


class CheckTests(SetupPdkFixture):
    """--check verifies what is on disk and never downloads."""

    def test_prints_the_variant_dir_of_a_valid_install(self):
        final = self.install()
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(calls, [])

    def test_rejects_a_wrong_revision_install(self):
        self.install(revision=OTHER_REV)
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assert_rejected(proc, "PDK_MISMATCH", f"pinned revision {REV}", f"found: {OTHER_REV}")
        self.assertEqual(calls, [])

    def test_rejects_tampered_model_bytes(self):
        self.install(files=TAMPERED)
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assert_rejected(proc, "PDK_MISMATCH", MODEL, sha256(FILES[MODEL]))
        self.assertEqual(calls, [])

    def test_every_required_pdk_symbol_is_checked(self):
        # The PDK symbol inventory excludes xschem's stock device symbols
        # and the hierarchical symbols shipped in design/schematics.
        schematics = os.path.join(SIM, "..", "design", "schematics")
        stock = {"capa.sym", "res.sym", "ipin.sym", "opin.sym", "iopin.sym", "lab_pin.sym"}
        required = set()
        for name in os.listdir(schematics):
            if name.endswith(".sch"):
                with open(os.path.join(schematics, name), encoding="utf-8") as fh:
                    required.update(re.findall(r"^C \{([^}]+)\}", fh.read(), re.MULTILINE))
        self.assertEqual(required - stock - set(os.listdir(schematics)), set(SYMBOLS))

        final = self.install()
        for rel, data in SYMBOL_FILES.items():
            with self.subTest(symbol=rel):
                os.remove(os.path.join(final, rel))
                before = snapshot(final)
                for args in ((), ("--check",)):
                    proc, calls = self.run_setup("--dest", self.dest, *args)
                    self.assert_rejected(proc, "PDK_MISMATCH", rel)
                    self.assertEqual(calls, [])
                    self.assertEqual(snapshot(final), before)
                write_files(final, {rel: data})

    def test_an_empty_required_symbol_is_refused(self):
        rel = next(iter(SYMBOL_FILES))
        final = self.install(files={**INSTALL_FILES, rel: b""})
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assert_rejected(proc, "PDK_MISMATCH", rel)
        self.assertEqual(calls, [])
        self.assertEqual(os.path.getsize(os.path.join(final, rel)), 0)

    def test_reports_a_missing_install_without_creating_the_destination(self):
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assert_rejected(proc, "PDK_NOT_FOUND", REV, VARIANT, "holds nothing")
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(self.dest))


class RerunTests(SetupPdkFixture):
    """Rerunning on an install already at the destination."""

    def test_rerun_on_a_valid_install_is_a_no_op(self):
        final = self.install()
        before = snapshot(final)
        proc, calls = self.run_setup("--dest", self.dest)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(calls, [])
        self.assertEqual(snapshot(final), before)
        self.assertEqual(os.listdir(self.dest), ["versions"])
        self.assertEqual(os.listdir(os.path.join(self.dest, "versions")), [REV])

    def test_rerun_does_not_touch_a_tampered_install(self):
        final = self.install(files=TAMPERED)
        proc, calls = self.run_setup("--dest", self.dest)
        self.assert_rejected(proc, "PDK_MISMATCH", MODEL, "Remove it")
        self.assertEqual(calls, [])
        self.assertEqual(snapshot(final), snapshot_of(TAMPERED))
        self.assertEqual(os.listdir(self.dest), ["versions"])



@unittest.skipUnless(have_zstd(), "tar with zstd is needed to build the fixture release assets")
class InstallTests(SetupPdkFixture):
    """The download, extract, gate and publish path, through the gh stand-in."""

    def setUp(self):
        super().setUp()
        try:
            subprocess.run([os.path.join(self.bin, "gh"), "--fixture-probe"], env=self.env(), check=True)
        except PermissionError:
            self.skipTest("temporary filesystem does not allow execution of the gh fixture")
        make_assets(self.assets, VARIANT, INSTALL_FILES)

    def assert_download(self, calls):
        self.assertEqual(len(calls), 1, calls)
        argv = calls[0]
        self.assertEqual(argv[:-1], ["release", "download", f"gf180mcu-{REV}", "--repo", "efabless/volare", "--dir"])
        self.assertRegex(argv[-1], f"^{self.dest}/\\.stage\\.[^/]+/assets$")
        self.assertEqual(len(argv), 7)

    def test_installs_the_pinned_variant_under_versions_and_prints_its_path(self):
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        proc, calls = self.run_setup("--dest", self.dest)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assert_download(calls)
        self.assertEqual(snapshot(final), snapshot_of({**INSTALL_FILES, IP: b"* fixture ip\n"}))
        self.assertEqual(os.listdir(self.dest), ["versions"])
        self.assertEqual(os.listdir(os.path.join(self.dest, "versions")), [REV])
        self.assertEqual(os.listdir(os.path.join(self.dest, "versions", REV)), [VARIANT])
        os.remove(self.log)
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(calls, [])

    def test_installs_alongside_another_revision_without_touching_it(self):
        other = self.install(revision=OTHER_REV)
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        proc, _calls = self.run_setup("--dest", self.dest)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(snapshot(other), snapshot_of(INSTALL_FILES))
        self.assertCountEqual(os.listdir(os.path.join(self.dest, "versions")), [OTHER_REV, REV])

    def test_installs_alongside_another_variant_at_the_same_revision(self):
        other = self.install(variant=DECOY_VARIANT, files={MODEL: b"existing A model\n"})
        before = snapshot(other)
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        proc, calls = self.run_setup("--dest", self.dest)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assert_download(calls)
        self.assertEqual(snapshot(other), before)
        self.assertEqual(snapshot(final), snapshot_of({**INSTALL_FILES, IP: b"* fixture ip\n"}))
        self.assertCountEqual(os.listdir(os.path.dirname(final)), [DECOY_VARIANT, VARIANT])
        os.remove(self.log)
        proc, calls = self.run_setup("--dest", self.dest, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(calls, [])
        self.assertEqual(snapshot(other), before)

    def test_nothing_is_left_when_the_download_fails(self):
        proc, calls = self.run_setup("--dest", self.dest, GH_STUB_MODE="fail")
        self.assert_rejected(proc, "DOWNLOAD_FAILED", f"gf180mcu-{REV}")
        self.assert_download(calls)
        self.assertEqual(os.listdir(self.dest), [])

    def test_nothing_is_published_when_the_bytes_fail_the_gate(self):
        shutil.rmtree(self.assets)
        make_assets(self.assets, VARIANT, TAMPERED)
        proc, _calls = self.run_setup("--dest", self.dest)
        self.assert_rejected(proc, "PDK_MISMATCH", MODEL, "nothing was installed")
        self.assertIn(f"env.sh: PDK_MISMATCH: {MODEL}", proc.stderr)
        self.assertEqual(os.listdir(self.dest), [])

    def test_nothing_is_published_when_a_required_symbol_is_missing(self):
        shutil.rmtree(self.assets)
        make_assets(self.assets, VARIANT, FILES)
        proc, _calls = self.run_setup("--dest", self.dest)
        self.assert_rejected(proc, "PDK_MISMATCH", "libs.tech/xschem/symbols/", "nothing was installed")
        self.assertEqual(os.listdir(self.dest), [])

    def test_another_run_that_published_a_valid_install_first_is_kept(self):
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        hook = self.write_hook("publish-first.sh", {**INSTALL_FILES, IP: b"* fixture ip\n"})
        proc, _calls = self.run_setup("--dest", self.dest, GH_STUB_HOOK=f"{hook} {final}")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(snapshot(final), snapshot_of({**INSTALL_FILES, IP: b"* fixture ip\n"}))
        self.assertEqual(sorted(os.listdir(final)), ["libs.ref", "libs.tech"])
        self.assertEqual(os.listdir(self.dest), ["versions"])

    def test_another_run_that_published_a_corrupt_install_first_is_refused(self):
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        hook = self.write_hook("publish-corrupt.sh", TAMPERED)
        proc, _calls = self.run_setup("--dest", self.dest, GH_STUB_HOOK=f"{hook} {final}")
        self.assert_rejected(proc, "PDK_MISMATCH", MODEL, "another run")
        self.assertEqual(snapshot(final), snapshot_of(TAMPERED))
        self.assertEqual(os.listdir(self.dest), ["versions"])

    def test_another_run_that_published_without_symbols_is_refused(self):
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        hook = self.write_hook("publish-partial.sh", FILES)
        proc, _calls = self.run_setup("--dest", self.dest, GH_STUB_HOOK=f"{hook} {final}")
        self.assert_rejected(proc, "PDK_MISMATCH", "libs.tech/xschem/symbols/", "another run")
        self.assertEqual(snapshot(final), snapshot_of(FILES))
        self.assertEqual(os.listdir(self.dest), ["versions"])

    def test_an_empty_variant_created_during_download_is_left_alone(self):
        final = os.path.join(self.dest, "versions", REV, VARIANT)
        hook = shlex.join(["mkdir", "-p", final])
        proc, calls = self.run_setup("--dest", self.dest, GH_STUB_HOOK=hook)
        self.assert_rejected(proc, "PDK_MISMATCH", "another run")
        self.assert_download(calls)
        self.assertEqual(os.listdir(final), [])
        self.assertEqual(os.listdir(self.dest), ["versions"])

    def test_publication_parent_is_rechecked_after_download(self):
        managed = os.path.join(self.home, ".ciel")
        os.makedirs(managed)
        hook = shlex.join(["ln", "-s", managed, os.path.join(self.dest, "versions")])
        proc, calls = self.run_setup("--dest", self.dest, GH_STUB_HOOK=hook)
        self.assert_rejected(proc, "BAD_DEST", managed)
        self.assert_download(calls)
        self.assertEqual(os.listdir(managed), [])
        self.assertEqual(os.listdir(self.dest), ["versions"])


class DestinationTests(SetupPdkFixture):
    """Where <dest> comes from, and where it may never be."""

    unsupported_names = (
        "PDK Cache", "PDK\tCache", "PDK\n", "PDK&Cache", "PDK|Cache", "PDK\\Cache",
        "run-2026-12-18T23:54:00", "engineer's-cache", 'pdk"v1"', "pdk;v1",
    )

    def test_default_is_gf180_buck_under_xdg_cache_home(self):
        xdg = os.path.join(self.root, "xdg-cache")
        final = self.install(dest=os.path.join(xdg, "gf180-buck", "pdk"))
        proc, _calls = self.run_setup("--check", XDG_CACHE_HOME=xdg)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")

    def test_a_relative_xdg_cache_home_falls_back_to_the_home_cache(self):
        final = self.install(dest=os.path.join(self.home, ".cache", "gf180-buck", "pdk"))
        proc, _calls = self.run_setup("--check", XDG_CACHE_HOME="relative/cache")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")

    def test_an_unset_xdg_cache_home_falls_back_to_the_home_cache(self):
        final = self.install(dest=os.path.join(self.home, ".cache", "gf180-buck", "pdk"))
        proc, _calls = self.run_setup("--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")

    def test_gf180_pdk_dest_overrides_the_cache_default(self):
        final = self.install()
        proc, _calls = self.run_setup("--check", GF180_PDK_DEST=self.dest)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")

    def test_dest_option_overrides_gf180_pdk_dest(self):
        final = self.install()
        elsewhere = os.path.join(self.root, "elsewhere")
        proc, _calls = self.run_setup("--dest", self.dest, "--check", GF180_PDK_DEST=elsewhere)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertFalse(os.path.exists(elsewhere))

    def test_a_relative_dest_is_printed_resolved(self):
        final = self.install(dest=os.path.join(self.root, "rel-dest"))
        proc, _calls = self.run_setup("--dest", "rel-dest", "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")

    def test_a_symlink_to_a_safe_destination_is_printed_resolved(self):
        final = self.install()
        alias = os.path.join(self.root, "alias:latest")
        os.symlink(self.dest, alias)
        proc, calls = self.run_setup("--dest", alias, "--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, final + "\n")
        self.assertEqual(calls, [])

    def test_unsupported_destinations_are_refused_before_installation(self):
        for name in self.unsupported_names:
            with self.subTest(name=name):
                dest = os.path.join(self.root, name)
                proc, calls = self.run_setup("--dest", dest)
                self.assert_rejected(proc, "BAD_DEST", "choose another --dest")
                self.assertEqual(calls, [])
                self.assertFalse(os.path.exists(dest))

    def test_installed_trees_at_unsupported_resolved_paths_are_refused(self):
        for index, name in enumerate(self.unsupported_names):
            dest = os.path.join(self.root, name)
            final = self.install(dest=dest)
            alias = os.path.join(self.root, f"alias-{index}")
            os.symlink(dest, alias)
            for args in ((), ("--check",)):
                with self.subTest(name=name, args=args):
                    proc, calls = self.run_setup("--dest", alias, *args)
                    self.assert_rejected(proc, "BAD_DEST", dest, "choose another --dest")
                    self.assertEqual(calls, [])
                    self.assertEqual(snapshot(final), snapshot_of(INSTALL_FILES))

    def test_a_managed_pdk_tree_is_refused_before_anything_is_created(self):
        for managed in (".ciel", ".volare", ".local/share/pdk"):
            with self.subTest(managed=managed):
                proc, calls = self.run_setup("--dest", os.path.join(self.home, managed, "pdk"))
                self.assert_rejected(proc, "BAD_DEST", f"{self.home}/{managed}")
                self.assertEqual(calls, [])
        self.assertEqual(os.listdir(self.home), [])

    def test_nonexistent_dest_under_a_symlink_into_a_managed_tree_is_refused(self):
        managed = os.path.join(self.home, ".ciel")
        os.makedirs(managed)
        alias = os.path.join(self.root, "alias")
        os.symlink(managed, alias)
        proc, calls = self.run_setup("--dest", os.path.join(alias, "new", "pdk"))
        self.assert_rejected(proc, "BAD_DEST", managed)
        self.assertEqual(calls, [])
        self.assertEqual(os.listdir(managed), [])

    def test_a_managed_root_that_is_itself_a_symlink_is_protected(self):
        managed = os.path.join(self.root, "managed")
        os.makedirs(managed)
        os.symlink(managed, os.path.join(self.home, ".volare"))
        proc, calls = self.run_setup("--dest", os.path.join(managed, "new", "pdk"))
        self.assert_rejected(proc, "BAD_DEST", managed)
        self.assertEqual(calls, [])
        self.assertEqual(os.listdir(managed), [])

    def test_a_symlinked_versions_parent_is_refused_before_writing(self):
        managed = os.path.join(self.home, ".local")
        os.makedirs(managed)
        os.makedirs(self.dest)
        os.symlink(managed, os.path.join(self.dest, "versions"))
        proc, calls = self.run_setup("--dest", self.dest)
        self.assert_rejected(proc, "BAD_DEST", managed)
        self.assertEqual(calls, [])
        self.assertEqual(os.listdir(managed), [])
        self.assertEqual(os.listdir(self.dest), ["versions"])

    def test_a_normalized_path_into_a_managed_tree_is_refused(self):
        managed = os.path.join(self.home, ".ciel")
        proc, calls = self.run_setup("--dest", os.path.join(self.home, "unused", "..", ".ciel", "pdk"))
        self.assert_rejected(proc, "BAD_DEST", managed)
        self.assertEqual(calls, [])
        self.assertEqual(os.listdir(self.home), [])

    def test_a_dest_inside_a_versions_directory_is_refused(self):
        proc, calls = self.run_setup("--dest", os.path.join(self.root, "versions", "pdk"))
        self.assert_rejected(proc, "BAD_DEST", "/versions/")
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "versions")))

    def test_a_dest_that_is_a_file_is_refused(self):
        path = os.path.join(self.root, "not-a-dir")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("")
        proc, _calls = self.run_setup("--dest", path, "--check")
        self.assert_rejected(proc, "BAD_DEST", path)


class UsageTests(SetupPdkFixture):
    def test_help_exits_zero(self):
        proc, calls = self.run_setup("--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn("sim/setup-pdk.sh [--dest DIR] [--check]", proc.stderr)
        self.assertEqual(calls, [])

    def test_an_unknown_option_exits_two_without_touching_the_destination(self):
        proc, calls = self.run_setup("--dest", self.dest, "--force")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("setup-pdk.sh: USAGE: unknown argument '--force'", proc.stderr)
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(self.dest))

    def test_an_empty_dest_exits_two(self):
        proc, _calls = self.run_setup("--dest", "")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("setup-pdk.sh: USAGE:", proc.stderr)

    def test_a_missing_pin_file_is_reported(self):
        proc, _calls = self.run_setup("--dest", self.dest, PDK_PIN_FILE=os.path.join(self.root, "absent.json"))
        self.assert_rejected(proc, "NO_PIN_FILE", "absent.json")

    def test_a_missing_tool_is_reported_before_anything_is_downloaded(self):
        empty_bin = os.path.join(self.root, "no-tools")
        os.makedirs(empty_bin)
        proc = subprocess.run(
            [BASH, SCRIPT, "--dest", self.dest],
            cwd=self.root,
            env=self.env(PATH=empty_bin),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assert_rejected(proc, "MISSING_TOOL", "jq")
        self.assertEqual(proc.stderr, "setup-pdk.sh: MISSING_TOOL: jq not found on PATH\n")
        self.assertFalse(os.path.exists(self.dest))


if __name__ == "__main__":
    unittest.main()
