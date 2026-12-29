"""Run sim/device-stress/collect.py with its own unit_record() results cached on disk.

  python3 -I cached_collect.py warm REPORT              grade every unit with a waveform (2 processes)
  python3 -I cached_collect.py run REPORT [--dry]       collect.main() on the grid, reading the cache

No grading logic lives here. The cache key covers every input unit_record reads.
"""
import hashlib, json, os, sys
from concurrent.futures import ProcessPoolExecutor

WT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [os.path.join(WT, "sim", "device-stress"), os.path.join(WT, "sim", "lib")]
import collect, recordkit  # noqa: E402

CACHE = os.path.join(WT, "sim", "build", "issue-69-tools", "cache")
REAL = collect.unit_record
CODE = [os.path.join(WT, "sim", p) for p in ("device-stress/collect.py", "lib/stressmeas.py", "lib/rawgrade.py",
                                            "lib/buckmeas.py", "lib/recordkit.py")]


def key_path(corner):
    raw, reason = recordkit.waveform_or_reason(corner)
    if reason:
        return None
    st = os.stat(raw)
    code = [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in CODE]
    k = [code, raw, st.st_size, st.st_mtime_ns, corner["corner_id"], corner.get("status"),
         corner.get("measurements"), corner.get("diagnostics")]
    return os.path.join(CACHE, hashlib.sha256(json.dumps(k, sort_keys=True).encode()).hexdigest() + ".json")


def cached(corner):
    path = key_path(corner)
    if path is None:
        return REAL(corner)
    if os.path.exists(path):
        return json.load(open(path))
    u = REAL(corner)
    with open(path + ".tmp", "w") as f:
        json.dump(u, f)
    os.replace(path + ".tmp", path)
    return u


def warm_one(corner):
    cached(corner)
    return corner["corner_id"]


if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    mode, report = sys.argv[1], sys.argv[2]
    if mode == "warm":
        corners = [c for c in json.load(open(report))["corners"] if key_path(c)]
        todo = [c for c in corners if not os.path.exists(key_path(c))]
        print(len(corners), "with waveform,", len(todo), "to grade", flush=True)
        with ProcessPoolExecutor(2) as ex:
            for i, cid in enumerate(ex.map(warm_one, todo), 1):
                print(i, cid, flush=True)
    else:
        collect.unit_record = cached
        sys.exit(collect.main(["--report", report, "--set", "grid"] + sys.argv[3:]))
