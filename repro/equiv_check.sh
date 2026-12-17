#!/bin/bash
# Equivalence check of a solution DEF against the pre-opt benchmark.
#   repro/equiv_check.sh <design> <post_opt.def> <out_dir>
# Exports node.csv/nets.csv of the solution with OpenROAD (in the container),
# then runs equiv_check/netlist_equiv_check.py. Exit code 0 = EQUIVALENT.
#
# Pre-opt reference: Benchmarks/<design>/<folder>/{node,nets}.csv when shipped,
# otherwise (hidden h1/h2 testcases) generated once from contest.def into
# results/equiv_ref/<design>/.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -eq 3 ] || { sed -n '2,9p' "$0" >&2; exit 2; }
design=$1; def=$(realpath "$2"); out=$3
folder=$(awk -F'\t' -v d="$design" 'NR>1 && $1==d{print $3}' "$REPO/repro/designs.tsv")
[ -n "$folder" ] || { echo "unknown design: $design" >&2; exit 2; }
bench="$REPO/Benchmarks/$design/$folder"

ref="$bench"
if [ ! -f "$bench/node.csv" ]; then
  ref="$REPO/results/equiv_ref/$design/out"
  if [ ! -f "$ref/nets.csv" ]; then
    echo "[equiv] generating pre-opt reference for $design"
    "$REPO/repro/docker.sh" "$REPO/repro/run_flow.sh" extract "$design" "$bench/contest.def" "$REPO/results/equiv_ref/$design"
  fi
fi

"$REPO/repro/docker.sh" "$REPO/repro/run_flow.sh" extract "$design" "$def" "$out"
python3 "$REPO/equiv_check/netlist_equiv_check.py" \
  --pre_opt "$ref" --post_opt "$(realpath "$out")/out" \
  --equiv_cells "$REPO/equiv_check/asap7_equivalent_cell_list.csv" | tee "$out/equiv.log"
