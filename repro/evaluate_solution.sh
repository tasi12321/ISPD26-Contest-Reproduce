#!/bin/bash
# Evaluate one contest solution the way the organizers do: legality + global
# route + metrics (scripts/evaluation.tcl), then the equivalence check.
#   repro/evaluate_solution.sh <design> <solution.def> <solution.v> <out_dir> [tool_runtime_sec]
# Afterwards:  python3 repro/score.py collect <parent of out_dir> -o table.csv
#              python3 repro/score.py score table.csv
# (out_dir should be <something>/<design> so collect can find it.)
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -ge 4 ] || { sed -n '2,7p' "$0" >&2; exit 2; }
design=$1; def=$2; v=$3; out=$4
mkdir -p "$out"
[ $# -ge 5 ] && echo "$5" > "$out/tool_runtime.txt"
rc=0
"$REPO/repro/docker.sh" "$REPO/repro/run_flow.sh" eval "$design" "$def" "$v" "$out" || rc=$?
"$REPO/repro/equiv_check.sh" "$design" "$def" "$out/equiv" > /dev/null || rc=$?
echo "[evaluate_solution] $design: $(grep -h '^RESULT' "$out/equiv/equiv.log" 2>/dev/null)  exit=$rc"
exit $rc
