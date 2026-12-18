"""Tests for design/netlist.sh against a counting stand-in for klt: no PDK, no xschem.

Each test copies netlist.sh into a temporary tree with a stub sim/env.sh and a
stub `klt` first on PATH. The stub appends its argv to $KLT_STUB_LOG (one
argument per line, a blank line after each call) and acts per block as named by
$KLT_STUB_BEHAVIOR ("block=kind", default match): match, drift, error (stderr
line, exit 1), silent-fail (exit 1, no output) or silent-ok (exit 0, no output).

Run: python3 -I -m unittest discover -s design -p 'test_netlist.py'
"""

import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "netlist.sh")
BLOCKS = (
    "power_stage",
    "gate_drive",
    "osc_ramp",
    "pwm_comp",
    "soft_start",
    "ocp_sense",
    "compensator",
    "buck_top",
)

KLT_STUB = r"""#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$@" >> "$KLT_STUB_LOG"
echo >> "$KLT_STUB_LOG"
out="${@: -2:1}"
sch="${!#}"
block="$(basename "$sch" .sch)"
spec=" ${KLT_STUB_BEHAVIOR:-} "
kind=match
case "$spec" in
  *" $block="*) kind="${spec##* $block=}"; kind="${kind%% *}" ;;
esac
if [[ " $* " != *" --check "* ]]; then
  printf '** sch_path: %s\nX1 n1 n2\n' "$sch" > "$out"
  exit 0
fi
case "$kind" in
  match) echo "schematic: $sch"; echo "status: match" ;;
  drift) echo "schematic: $sch"; echo "status: drifted"; exit 3 ;;
  error) echo "klt netlist: error: cannot read $sch" >&2; exit 1 ;;
  silent-fail) exit 1 ;;
  silent-ok) ;;
  *) echo "klt stub: unknown kind $kind" >&2; exit 99 ;;
esac
"""


def klt_call(root, block, *options):
    return [
        "netlist",
        "--rcfile",
        f"{root}/design/schematics/xschemrc",
        "--block",
        "--pdk-root",
        root,
        "--format",
        "text",
        *options,
        "-o",
        f"{root}/design/netlists/{block}.spice",
        f"{root}/design/schematics/{block}.sch",
    ]


def check_call(root, block):
    return klt_call(root, block, "--ignore-comments", "--check")


def write_call(root, block):
    return klt_call(root, block)


def status_line(status):
    return f"status: {status}\n"


class NetlistFixture(unittest.TestCase):
    def run_script(self, *args, behavior=""):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        for sub in ("design/schematics", "sim", "bin"):
            os.makedirs(os.path.join(root, sub))
        shutil.copy2(SCRIPT, os.path.join(root, "design", "netlist.sh"))
        files = {
            "sim/env.sh": 'export GF180_VARIANT_DIR="$FIXTURE/gf180mcuD"\n',
            "design/schematics/xschemrc": "",
            "bin/klt": KLT_STUB,
        }
        for block in BLOCKS:
            files[f"design/schematics/{block}.sch"] = ""
        for rel, text in files.items():
            with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        os.chmod(os.path.join(root, "bin", "klt"), 0o755)
        log = os.path.join(root, "klt-calls.log")
        env = dict(
            os.environ,
            PATH=os.pathsep.join((os.path.join(root, "bin"), os.environ["PATH"])),
            FIXTURE=root,
            KLT_STUB_LOG=log,
            KLT_STUB_BEHAVIOR=behavior,
        )
        proc = subprocess.run(
            ["bash", os.path.join(root, "design", "netlist.sh"), *args],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        with open(log, encoding="utf-8") as fh:
            calls = [record.split("\n") for record in fh.read().split("\n\n") if record]
        return root, proc, calls


class NamedBlockCheckTests(NetlistFixture):
    def test_match_prints_only_the_status_line_and_exits_zero(self):
        root, proc, calls = self.run_script("--check", "gate_drive")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], check_call(root, "gate_drive"))
        self.assertEqual(proc.stdout, status_line("match"))
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 0)

    def test_drift_prints_tool_status_then_the_fallback_line(self):
        _root, proc, calls = self.run_script("--check", "gate_drive", behavior="gate_drive=drift")
        self.assertEqual(len(calls), 1)
        self.assertEqual(proc.stdout, status_line("drifted") + "gate_drive: DRIFTED\n")
        self.assertEqual(proc.returncode, 1)

    def test_tool_error_line_is_shown_and_the_block_fails(self):
        root, proc, calls = self.run_script("--check", "gate_drive", behavior="gate_drive=error")
        self.assertEqual(len(calls), 1)
        sch = f"{root}/design/schematics/gate_drive.sch"
        self.assertEqual(proc.stdout, f"klt netlist: error: cannot read {sch}\ngate_drive: DRIFTED\n")
        self.assertEqual(proc.returncode, 1)

    def test_failure_without_diagnostic_lines_still_fails_the_block(self):
        _root, proc, calls = self.run_script("--check", "gate_drive", behavior="gate_drive=silent-fail")
        self.assertEqual(len(calls), 1)
        self.assertEqual(proc.stdout, "gate_drive: DRIFTED\n")
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 1)

    def test_success_without_diagnostic_lines_passes(self):
        _root, proc, calls = self.run_script("--check", "gate_drive", behavior="gate_drive=silent-ok")
        self.assertEqual(len(calls), 1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.returncode, 0)


class DefaultSetCheckTests(NetlistFixture):
    def test_every_block_is_checked_once_and_all_match(self):
        root, proc, calls = self.run_script("--check")
        self.assertEqual(calls, [check_call(root, block) for block in BLOCKS])
        self.assertEqual(proc.stdout, "status: match\n" * len(BLOCKS))
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 0)

    def test_later_blocks_are_still_checked_after_a_drift(self):
        root, proc, calls = self.run_script("--check", behavior="osc_ramp=drift")
        self.assertEqual(calls, [check_call(root, block) for block in BLOCKS])
        expected = ""
        for block in BLOCKS:
            expected += status_line("drifted" if block == "osc_ramp" else "match")
            if block == "osc_ramp":
                expected += "osc_ramp: DRIFTED\n"
        self.assertEqual(proc.stdout, expected)
        self.assertEqual(proc.returncode, 1)

    def test_mixed_outcomes_come_from_one_call_each(self):
        behavior = "gate_drive=error soft_start=silent-fail pwm_comp=silent-ok compensator=drift"
        root, proc, calls = self.run_script("--check", behavior=behavior)
        self.assertEqual(calls, [check_call(root, block) for block in BLOCKS])
        expected = (
            "status: match\n"
            f"klt netlist: error: cannot read {root}/design/schematics/gate_drive.sch\n"
            "gate_drive: DRIFTED\n"
            "status: match\n"
            "soft_start: DRIFTED\n"
            "status: match\n"
            "status: drifted\n"
            "compensator: DRIFTED\n"
            "status: match\n"
        )
        self.assertEqual(proc.stdout, expected)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, 1)


class WriteTests(NetlistFixture):
    def test_only_the_named_netlist_is_regenerated_with_a_relative_sch_path(self):
        root, proc, calls = self.run_script("gate_drive")
        self.assertEqual(calls, [write_call(root, "gate_drive")])
        self.assertEqual(proc.stdout, "wrote design/netlists/gate_drive.spice\n")
        with open(os.path.join(root, "design", "netlists", "gate_drive.spice"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "** sch_path: design/schematics/gate_drive.sch\nX1 n1 n2\n")
        self.assertFalse(os.path.exists(os.path.join(root, "design", "netlists", "power_stage.spice")))
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
