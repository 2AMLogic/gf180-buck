#!/usr/bin/env bash
# Push the shard map of the device-stress grid run to the durable state branch
# (origin/grid-state/issue-69 = origin/main + grid-state/<map, receipts, HANDOFF.md>).
# Plumbing only: feature/issue-69's index and HEAD are never touched.
set -euo pipefail
WT=/home/ubuntu/GitHub/gf180-buck/.loom/worktrees/issue-69
OUT="$WT/sim/build/issue-69-grid"
BR=grid-state/issue-69
cd "$WT"
git fetch -q origin main
BASE=$(git rev-parse origin/main)
rm -f "$OUT/state.index"
export GIT_INDEX_FILE="$OUT/state.index"
git read-tree "$BASE"
add() {
  local blob
  blob=$(git hash-object -w "$2")
  git update-index --add --cacheinfo 100644,"$blob","grid-state/$1"
}
add batch-shards.json "$OUT/batch-shards.json"
[ -f "$OUT/batch-run-history.json" ] && add batch-run-history.json "$OUT/batch-run-history.json"
add HANDOFF.md "$OUT/HANDOFF.md"
for r in "$OUT"/klt-sim-*/batch-receipt-*.json; do
  [ -f "$r" ] && add "receipts/$(basename "$r")" "$r"
done
for t in push-state.sh status.sh render-note.py grade-summary.py finalize-handoff.py poll.py cached_collect.py; do
  [ -f "$OUT/$t" ] && add "tools/$t" "$OUT/$t"
done
TREE=$(git write-tree)
unset GIT_INDEX_FILE
PARENT=$(git rev-parse -q --verify "refs/remotes/origin/$BR" 2>/dev/null || true)
MSG="sim: device-stress grid shard map (durable run state)"
if [ -n "$PARENT" ]; then
  C=$(git commit-tree "$TREE" -p "$BASE" -p "$PARENT" -m "$MSG")
else
  C=$(git commit-tree "$TREE" -p "$BASE" -m "$MSG")
fi
git push -q origin "$C:refs/heads/$BR"
git fetch -q origin "$BR" 2>/dev/null || true
echo "state pushed: $(git rev-parse --short "$C") on $BR (map $(sha256sum "$OUT/batch-shards.json" | cut -c1-12))"
