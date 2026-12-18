#!/usr/bin/env python3
"""Build repro/data/reference.csv: the per-design values every score is normalised by.

    python3 repro/make_reference.py <path/to/cal_total_score.py> [-o repro/data/reference.csv]

Sources, recorded per row in the `source` column:
  contest   the `baseline` dict of solution/test/cal_total_score.py in
            https://github.com/ISPD26/ISPD26-Contest: pre_opt metrics, the
            organizers' RSZ tool/flow runtimes, and the reference displacement.
            The main branch covers the 8 public designs; the
            development branch adds the 4 hidden h1/h2 designs (under
            the contest's names, see score.CONTEST_TO_BENCH) but with
            tool_runtime 0. For aes_cipher_top_v2 and jpeg_encoder_v2 the values
            differ from our own pre_opt measurement.
  +runtime_fit  the 4 hidden designs: tool runtime 0 and flow runtimes that
            do not fit the leaderboard in that script, so both RSZ runtimes come
            from RUNTIME_FIT: least squares on the three teams' published scores
            (python3 repro/calibrate.py --fit-runtime). The same fit recovers the
            script's runtimes of the 8 public designs to within 0.5 s/4%.
  +tool_est any other contest row without a tool runtime: the RSZ tool runtime
            from repro/data/baseline.csv scaled by TOOL_SCALE.
  measured  designs the script does not cover: repro/data/preopt.csv metrics,
            RSZ runtimes from repro/data/baseline.csv scaled by TOOL_SCALE /
            FLOW_SCALE, displacement 0.
Every contest row's TNS is checked against our own pre_opt measurement of the
same Benchmarks/ folder, to catch a wrong name mapping.
The script is parsed, not executed.
"""
import argparse
import ast
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import CONTEST_TO_BENCH  # noqa: E402
COLS = ["design", "source", "tns", "dyn_power_mw", "leak_power_mw",
        "cap_over_sum", "slew_over_sum", "fanout_over_sum",
        "max_gr_overflow", "total_gr_overflow", "tool_runtime", "flow_runtime", "avg_disp"]
# TOOL_SCALE: organizers' RSZ tool runtime / ours, median over the 8 public designs.
# FLOW_SCALE: fitted to the leaderboard before the contest flow runtimes were known.
TOOL_SCALE, FLOW_SCALE = 1.42, 1.25
# Benchmarks/ folder name -> (tool, flow) RSZ runtime in s, fitted to the
# leaderboard with displacement penalised as in score.py (fit residuals <= 0.08).
RUNTIME_FIT = {"ariane_h1": (1171.5, 63.7), "ariane_h2": (909.0, 60.0),
               "bsg_chip_h1": (3182.0, 1057.2), "bsg_chip_h2": (1789.9, 509.8)}


def contest_values(path):
    tree = ast.parse(Path(path).read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "baseline" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit(f"{path}: no top-level `baseline = {{...}}`")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("contest_script")
    ap.add_argument("-o", "--out", default=str(HERE / "data/reference.csv"))
    a = ap.parse_args()

    contest = {CONTEST_TO_BENCH.get(k, k): v for k, v in contest_values(a.contest_script).items()}
    pre = {r["design"]: r for r in csv.DictReader(open(HERE / "data/preopt.csv"))}
    base = {r["design"]: r for r in csv.DictReader(open(HERE / "data/baseline.csv"))}
    designs = [r["design"] for r in csv.DictReader(open(HERE / "designs.tsv"), delimiter="\t")]

    rows = []
    for d in designs:
        if d in contest:
            c = contest[d]
            if d in pre and pre[d]["legal"] == "1":
                ours = float(pre[d]["tns"])
                if abs(c["tns"] - ours) > 0.01 * abs(ours):
                    raise SystemExit(f"{d}: contest TNS0 {c['tns']} != our pre_opt {ours}: wrong name mapping?")
            row = {"design": d, "source": "contest", "tns": c["tns"],
                   "dyn_power_mw": c["dpower"] / 1e9, "leak_power_mw": c["lpower"] / 1e9,  # pW -> mW
                   **{k: c[k] for k in ("cap_over_sum", "slew_over_sum", "fanout_over_sum",
                                        "max_gr_overflow", "total_gr_overflow",
                                        "tool_runtime", "flow_runtime")},
                   "avg_disp": c["displacement"]}
            if d in RUNTIME_FIT:
                row["tool_runtime"], row["flow_runtime"] = RUNTIME_FIT[d]
                row["source"] = "contest+runtime_fit"
            elif not row["tool_runtime"]:
                row["tool_runtime"] = round(float(base[d]["tool_runtime"]) * TOOL_SCALE, 1)
                row["source"] = "contest+tool_est"
            rows.append(row)
        elif d in pre and d in base:
            p = pre[d]
            rows.append({"design": d, "source": "measured",
                         **{k: p[k] for k in COLS[2:10]},
                         "tool_runtime": round(float(base[d]["tool_runtime"]) * TOOL_SCALE, 1),
                         "flow_runtime": round(float(base[d]["flow_runtime"]) * FLOW_SCALE, 1),
                         "avg_disp": 0})
        else:
            print(f"make_reference: {d}: no data, skipped")
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v) for k, v in r.items()})
    print(f"wrote {a.out}: {len(rows)} designs")


if __name__ == "__main__":
    main()
