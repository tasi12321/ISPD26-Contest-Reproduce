#!/usr/bin/env python3
"""Build repro/data/reference.csv: the per-design values every score is normalised by.

    python3 repro/make_reference.py <path/to/cal_total_score.py> [-o repro/data/reference.csv]

Sources, recorded per row in the `source` column:
  contest   the `baseline` dict of solution/test/cal_total_score.py in
            https://github.com/ISPD26/ISPD26-Contest (8 public designs): pre_opt
            metrics, the organizers' RSZ tool/flow runtimes, and the reference
            displacement. With these the published leaderboard is reproduced to
            within ~0.3 points (repro/calibrate.py). For aes_cipher_top_v2 and
            jpeg_encoder_v2 they differ from our own pre_opt measurement.
  measured  designs the script does not cover (the hidden h1/h2 designs):
            repro/data/preopt.csv metrics, RSZ runtimes from
            repro/data/baseline.csv scaled by 1.30 (tool) / 1.25 (flow) to the
            organizers' machine, displacement 0.
The script is parsed, not executed.
"""
import argparse
import ast
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLS = ["design", "source", "tns", "dyn_power_mw", "leak_power_mw",
        "cap_over_sum", "slew_over_sum", "fanout_over_sum",
        "max_gr_overflow", "total_gr_overflow", "tool_runtime", "flow_runtime", "avg_disp"]
TOOL_SCALE, FLOW_SCALE = 1.30, 1.25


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

    contest = contest_values(a.contest_script)
    pre = {r["design"]: r for r in csv.DictReader(open(HERE / "data/preopt.csv"))}
    base = {r["design"]: r for r in csv.DictReader(open(HERE / "data/baseline.csv"))}
    designs = [r["design"] for r in csv.DictReader(open(HERE / "designs.tsv"), delimiter="\t")]

    rows = []
    for d in designs:
        if d in contest:
            c = contest[d]
            rows.append({"design": d, "source": "contest", "tns": c["tns"],
                         "dyn_power_mw": c["dpower"] / 1e9, "leak_power_mw": c["lpower"] / 1e9,  # pW -> mW
                         **{k: c[k] for k in ("cap_over_sum", "slew_over_sum", "fanout_over_sum",
                                              "max_gr_overflow", "total_gr_overflow",
                                              "tool_runtime", "flow_runtime")},
                         "avg_disp": c["displacement"]})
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
