#!/bin/bash
# Run one of the contest OpenROAD flows on any of the 12 benchmarks, using the
# upstream Tcl scripts unchanged. Must run inside the udxs/ispd26:v4 container
# (see repro/docker.sh).
#
#   run_flow.sh baseline <design> <out_dir>
#       OpenROAD RSZ baseline (scripts/evaluation_baseline.tcl).
#       Writes <out_dir>/out/<design>_baseline.{def,v}.
#   run_flow.sh eval <design> <def> <v> <out_dir>
#       Contest evaluation (scripts/evaluation.tcl) of an optimized solution.
#   run_flow.sh preopt <design> <out_dir>
#       Evaluation of the unmodified input (contest.def / contest.v). Same as
#       eval, except an illegal placement only warns: the aes/jpeg _v2 inputs
#       already have logic cells inside soft blockages and would otherwise abort.
#   run_flow.sh extract <design> <def> <out_dir>
#       Export node.csv / nets.csv for the equivalence checker
#       (scripts/run_equiv_check.tcl). Writes <out_dir>/out/{node,nets}.csv.
#
# Every mode leaves <out_dir>/run.log; baseline and eval also <out_dir>/metrics.csv.
set -euo pipefail

usage() { sed -n '2,19p' "$0" >&2; exit 2; }
[ $# -ge 3 ] || usage

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OPENROAD="${OPENROAD_EXE:-/OpenROAD/build/bin/openroad}"
mode=$1; design=$2; shift 2

row=$(awk -F'\t' -v d="$design" 'NR>1 && $1==d' "$REPO/repro/designs.tsv")
[ -n "$row" ] || { echo "unknown design: $design" >&2; exit 2; }
family=$(cut -f2 <<<"$row"); folder=$(cut -f3 <<<"$row")
bench="$REPO/Benchmarks/$design/$folder"

case $mode in
  baseline) [ $# -eq 1 ] || usage; def="$bench/contest.def"; v="$bench/contest.v"; out=$1
            tcl="$REPO/scripts/evaluation_baseline.tcl" ;;
  eval)     [ $# -eq 3 ] || usage; def=$(realpath "$1"); v=$(realpath "$2"); out=$3
            tcl="$REPO/scripts/evaluation.tcl" ;;
  preopt)   [ $# -eq 1 ] || usage; def="$bench/contest.def"; v="$bench/contest.v"; out=$1
            tcl="$REPO/scripts/evaluation.tcl" ;;
  extract)  [ $# -eq 2 ] || usage; def=$(realpath "$1"); v=""; out=$2
            tcl="$REPO/scripts/run_equiv_check.tcl" ;;
  *) usage ;;
esac

mkdir -p "$out/out"
out=$(realpath "$out")
cp "$REPO/scripts/$family/lib_setup.tcl" "$out/lib_setup.tcl"
cp "$REPO/scripts/$family/or_utils.tcl"  "$out/or_utils.tcl"
cat > "$out/design_setup.tcl" <<EOF
set sdc_file        {$bench/contest.sdc}
set def_file        {$def}
set verilog_netlist {$v}
EOF

export TOP_PROJ_DIR="$REPO" PROJ_DIR="$REPO/scripts" DESIGN_NAME="$design"
export FOLDER_NAME=out CONGESTION_REPORT=out/congestion_report.rpt

if [ "$mode" = preopt ]; then
  # Copy of evaluation.tcl whose only change is: illegal placement -> warning.
  sed '/ERROR: Placement is NOT legal/{n;s/^\( *\)exit 1$/\1puts "WARN: continuing (preopt mode)"/}' \
    "$tcl" > "$out/evaluation_preopt.tcl"
  grep -q 'continuing (preopt mode)' "$out/evaluation_preopt.tcl" || { echo "preopt patch failed" >&2; exit 1; }
  tcl="$out/evaluation_preopt.tcl"
fi

cd "$out"
rm -f metrics.csv
echo "[run_flow] $mode $design  def=$def  out=$out  start=$(date -Is)"
status=0
/usr/bin/time -v -o time.txt "$OPENROAD" -exit "$tcl" > run.log 2>&1 || status=$?
echo "[run_flow] openroad exit=$status  end=$(date -Is)  $(grep -h 'Maximum resident' time.txt || true)"

if [ "$mode" != extract ]; then
  python3 "$REPO/scripts/parse_log.py" run.log --csv metrics.csv | tail -n +2
fi
exit $status
