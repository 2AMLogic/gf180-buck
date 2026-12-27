#!/usr/bin/env bash
# One compact status line for the device-stress grid run (read-only).
L=/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid
PID=$(cat "$L/client.pid" 2>/dev/null)
if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then A=alive; else A=DEAD; fi
printf '%s client=%s pid=%s | ' "$(date -u +%H:%M:%SZ)" "$A" "$PID"
python3 - <<'EOF'
import json, os, glob
from collections import Counter
L="/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69/sim/build/issue-69-grid"
try:
    d=json.load(open(L+"/batch-shards.json"))
    c=Counter(x.get("state") for x in d["shards"])
except Exception as e:
    c={"ERR":str(e)}
print(" ".join("%s=%s"%(k,v) for k,v in sorted(c.items())), end=" | ")
raws=glob.glob(L+"/**/*.raw", recursive=True)
sz=sum(os.path.getsize(p) for p in raws)
print("raws=%d rawMB=%d" % (len(raws), sz//1048576), end=" | ")
log=None
for cand in ("client.log","client.stderr"):
    if os.path.exists(L+"/"+cand): log=L+"/"+cand; break
lines=[l for l in open(log, errors="replace") if l.startswith("klt sim:")] if log else []
prog=[l for l in lines if "shards " in l and "launched" in l]
print((prog[-1].strip() if prog else (lines[-1].strip() if lines else "no client log"))[:230])
EOF
