"""sim/smoke/run.sh keys duplicate records on the model files' bytes, not their path.

Runs the real script in a throwaway copy of sim/ with a fixture PDK and a
stand-in ngspice, so it needs neither.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
REVISION = "a" * 40

NGSPICE = """#!/usr/bin/env bash
if [[ "$1" == --version ]]; then echo ngspice-47; exit 0; fi
printf '%s\\n' 'RESULT op vin=0 v(out)= 5 idd= 1e-9' 'vout_hi = 5' \\
  'vout_lo = 0' 'tphl = 1e-10' 'tplh = 2e-10' > "$3"
"""


@unittest.skipUnless(shutil.which("jq") and shutil.which("git"), "needs jq and git")
class SmokeDedupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        for rel in ("env.sh", "lib/pdk_env.sh", "smoke/run.sh", "smoke/inverter.spice"):
            target = self.repo / "sim" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SIM / rel, target)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "ngspice").write_text(NGSPICE)
        (self.bin / "ngspice").chmod(0o755)
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "t"]):
            subprocess.run(git + args, check=True, capture_output=True)

    def run_smoke(self, dest, content="model\n"):
        variant = self.tmp / dest / "versions" / REVISION / "gf180mcuD"
        ngspice_dir = variant / "libs.tech" / "ngspice"
        ngspice_dir.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for name in ("sm141064.ngspice", "design.ngspice"):
            (ngspice_dir / name).write_text(content)
            hashes[f"libs.tech/ngspice/{name}"] = hashlib.sha256(content.encode()).hexdigest()
        pin = self.tmp / "pdk.json"
        pin.write_text(json.dumps({"variant": "gf180mcuD", "revision": REVISION, "model_files": hashes}))
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.tmp),
               "GF180_PDK_PATH": str(variant), "PDK_PIN_FILE": str(pin)}
        done = subprocess.run(["bash", str(self.repo / "sim/smoke/run.sh")], env=env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return sorted((self.repo / "sim/smoke/records").glob("*.md"))

    def test_same_model_bytes_at_another_path_add_no_record(self):
        first = self.run_smoke("one")
        self.assertEqual(len(first), 1)
        self.assertEqual(self.run_smoke("two"), first)

    def test_other_model_bytes_add_a_record(self):
        first = self.run_smoke("one")
        # Records are named to the second; move the first out of that second.
        first[0].rename(first[0].with_name("00000000T000000Z-old.md"))
        self.assertEqual(len(self.run_smoke("one", "other\n")), 2)


if __name__ == "__main__":
    unittest.main()
