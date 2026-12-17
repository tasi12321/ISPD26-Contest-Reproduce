#!/bin/bash
# Run the RSZ baseline (and the pre_opt evaluation) for many designs in parallel.
#   repro/run_all.sh baseline [-j N] [design ...]   -> results/baseline/<design>/
#   repro/run_all.sh preopt   [-j N] [design ...]   -> results/preopt/<design>/  (pre_opt metrics)
# With no designs, runs all 12, largest first. Progress goes to results/<kind>/_progress.log.
# Note: runtimes measured with -j > 1 are perturbed by the other jobs.
# Memory: bsg_chip* runs peak at 27-36 GB each (global route); on a 64 GB host run
# them strictly one at a time (-j 1).
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
kind=$1; shift
jobs=4
if [ "${1:-}" = -j ]; then jobs=$2; shift 2; fi
if [ $# -eq 0 ]; then
  # Largest DEF first, to shorten the overall makespan.
  set -- $(awk -F'\t' 'NR>1{print $1"/"$3}' "$REPO/repro/designs.tsv" | while read p; do
             echo "$(stat -c %s "$REPO/Benchmarks/$p/contest.def") ${p%%/*}"; done | sort -rn | cut -d' ' -f2)
fi
mkdir -p "$REPO/results/$kind"
log="$REPO/results/$kind/_progress.log"

one() {
  local kind=$1 d=$2 out="$REPO/results/$1/$2"
  local rc=0
  "$REPO/repro/docker.sh" "$REPO/repro/run_flow.sh" "$kind" "$d" "$out" > "$out.stdout" 2>&1 || rc=$?
  echo "$(date -Is) $d exit=$rc" >> "$REPO/results/$kind/_progress.log"
}
export -f one; export REPO
echo "$(date -Is) start $kind -j $jobs: $*" >> "$log"
printf '%s\n' "$@" | xargs -P "$jobs" -I{} bash -c 'one "$0" "$1"' "$kind" {}
echo "$(date -Is) all done" >> "$log"
