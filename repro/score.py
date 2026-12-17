#!/usr/bin/env python3
"""ISPD26 contest score (Section 3.3 of ISPD26_contest_description.pdf).

Two steps, both working on a *metric table*: one CSV row per design with the
columns of the README leaderboard tables (see TABLE_COLS).

  collect  results/<run>/  ->  table.csv
      Turn run directories made by repro/run_flow.sh (metrics.csv, plus the
      output DEF for displacement) into a metric table. For `eval` runs, put
      the tool's own runtime in seconds in <run_dir>/tool_runtime.txt.
  score    table.csv --preopt pre.csv --baseline base.csv
      Per-design score and the weighted total.

Formula (per design):
  S_PPA = w_tns*(TNS-TNS0)/|TNS0+e| + w_dp*(DP0-DP)/DP0 + w_lp*(LP0-LP)/LP0
  P_ERC = sum_k w_k*(V_k-V_k0)/(V_k0+e)          k = slew, cap, fanout
  R     = w_tool*(t-tB)/tB + w_flow*(f-fB)/fB
  P_dis = w_dis*(D-DB)/(DB+e)
  P_ov  = w_max*(Omax-Tmax)/(Tmax+e) + w_tot*(Otot-Ttot)/(Ttot+e)
  score = S_PPA - P_ERC - R - P_dis - P_ov
  total = sum(multiplier * score)     multiplier: 1.2 ariane*, 1.5 bsg_chip*
Index 0 = pre_opt (the input contest.def); B = OpenROAD RSZ baseline flow.

Profiles (--profile):
  pdf          the formula exactly as written in the PDF.
  leaderboard  (default) calibrated against the published final leaderboard
               with repro/calibrate.py: no displacement penalty (all published
               teams have D <= 0.66 um and show none; the PDF says only movement
               beyond a threshold is penalised), and baseline runtimes scaled by
               1.30 (tool) / 1.25 (flow) to the organizers' machine. Reproduces
               21 of 24 published non-bsg rows within 0.35 rms (aes_cipher_top_v2
               is the unexplained outlier). The runtime scales are relative to
               repro/data/baseline.csv, which was measured with 6 jobs in parallel.
Individual constants can be overridden with --params JSON.
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from displacement import displacement  # noqa: E402

TABLE_COLS = ["design", "legal", "tns", "dyn_power_mw", "leak_power_mw",
              "cap_over_sum", "slew_over_sum", "fanout_over_sum",
              "max_gr_overflow", "total_gr_overflow",
              "tool_runtime", "flow_runtime", "avg_disp"]

PARAMS_PDF = {
    "w_tns": 80, "w_dpower": 40, "w_lpower": 40,
    "w_slew": 0.001, "w_cap": 10, "w_fanout": 1,
    "w_flow_runtime": 1, "w_tool_runtime": 0.5,
    "w_max_overflow": 1, "w_total_overflow": 1, "w_dis": 0.5,
    "eps": 1e-9,
    # Overflow thresholds; the PDF does not give values.
    "max_overflow_thr": 0.0, "total_overflow_thr": 0.0,
    # Multipliers applied to the baseline tool / flow runtimes.
    "baseline_tool_runtime_scale": 1.0, "baseline_flow_runtime_scale": 1.0,
    # Illegal / non-equivalent solutions score 0 here (CHC = 0). The contest
    # instead used 1.01 * the worst score among all teams, which needs the
    # other teams' results.
}
PARAMS_LEADERBOARD = {**PARAMS_PDF, "w_dis": 0.0,
                      "baseline_tool_runtime_scale": 1.30, "baseline_flow_runtime_scale": 1.25}
PROFILES = {"pdf": PARAMS_PDF, "leaderboard": PARAMS_LEADERBOARD}
PARAMS = PARAMS_LEADERBOARD


def get_params(profile="leaderboard", params_file=None):
    p = dict(PROFILES[profile])
    if params_file:
        p.update(json.loads(Path(params_file).read_text()))
    return p


def load_designs():
    with open(HERE / "designs.tsv") as f:
        return {r["design"]: r for r in csv.DictReader(f, delimiter="\t")}


# ---------------------------------------------------------------- collect
def collect_one(run_dir: Path, design: str, folder: str):
    mfile = run_dir / "metrics.csv"
    if not mfile.exists():
        return None
    with open(mfile) as f:
        m = list(csv.DictReader(f))[-1]
    if not (m["tns"] and m["total_power"] and m["leakage_power"]):
        print(f"collect: {run_dir}: incomplete metrics (run failed or killed?)", file=sys.stderr)
        return None
    to_mw = {"w": 1e3, "mw": 1, "uw": 1e-3, "nw": 1e-6, "pw": 1e-9}[(m["power_unit"] or "w").lower()]
    total = float(m["total_power"]) * to_mw
    leak = float(m["leakage_power"]) * to_mw
    row = {
        "design": design,
        "legal": 1,
        "tns": float(m["tns"]),
        "dyn_power_mw": total - leak,
        "leak_power_mw": leak,
        "cap_over_sum": float(m["cap_over_sum"]),
        "slew_over_sum": float(m["slew_over_sum"]),
        "fanout_over_sum": float(m["fanout_over_sum"]),
        "max_gr_overflow": float(m["max_gr_overflow"] or 0),
        "total_gr_overflow": float(m["total_gr_overflow"] or 0),
        "tool_runtime": float(m["tool_runtime"]) if m["tool_runtime"] else "",
        "flow_runtime": float(m["flow_runtime"]) if m["flow_runtime"] else "",
        "avg_disp": 0.0,
    }
    # The evaluator cannot time the contestant's tool: take it from
    # <run_dir>/tool_runtime.txt (seconds) when present.
    trt = run_dir / "tool_runtime.txt"
    if trt.exists():
        row["tool_runtime"] = float(trt.read_text().split()[0])
    # Which DEF was evaluated / produced?
    pre_def = REPO / "Benchmarks" / design / folder / "contest.def"
    out_defs = sorted((run_dir / "out").glob("*_baseline.def"))
    if out_defs:
        post_def = out_defs[0]
    else:
        ds = (run_dir / "design_setup.tcl").read_text()
        post_def = Path(re.search(r"set def_file\s+\{(.*)\}", ds).group(1))
    if post_def.resolve() != pre_def.resolve():
        cache = run_dir / "displacement.json"
        if cache.exists() and cache.stat().st_mtime > post_def.stat().st_mtime:
            d = json.loads(cache.read_text())
        else:
            d = displacement(str(pre_def), str(post_def))
            cache.write_text(json.dumps(d, indent=1))
        row["avg_disp"] = d["avg_um_all"]
    # Legality as seen by the evaluator. (Equivalence is checked separately.)
    log = (run_dir / "run.log").read_text(errors="ignore") if (run_dir / "run.log").exists() else ""
    if "ERROR: Placement is NOT legal" in log or m["placement_legal"] == "0":
        row["legal"] = 0
    # Equivalence, if repro/evaluate_solution.sh ran the check into <run_dir>/equiv.
    eq = run_dir / "equiv" / "equiv.log"
    if eq.exists() and "RESULT: EQUIVALENT" not in eq.read_text(errors="ignore"):
        print(f"collect: {design}: equivalence check FAILED -> legal=0", file=sys.stderr)
        row["legal"] = 0
    return row


def cmd_collect(a):
    designs = load_designs()
    rows = []
    for d, info in designs.items():
        r = collect_one(Path(a.run_root) / d, d, info["folder"])
        if r:
            rows.append(r)
        else:
            print(f"collect: no metrics for {d}", file=sys.stderr)
    out = open(a.out, "w", newline="") if a.out else sys.stdout
    w = csv.DictWriter(out, fieldnames=TABLE_COLS)
    w.writeheader()
    for r in rows:
        w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v) for k, v in r.items()})


# ---------------------------------------------------------------- score
def read_table(path):
    with open(path) as f:
        rows = {}
        for r in csv.DictReader(f):
            rows[r["design"]] = {k: (float(v) if k != "design" and v not in ("", None) else v)
                                 for k, v in r.items()}
        return rows


def design_score(s, pre, base, p):
    """Return (score, terms dict). s, pre, base: metric rows."""
    e = p["eps"]

    def rel(v, v0):  # (v - v0) / (v0 + eps)
        return (v - v0) / (v0 + e)

    t = {}
    t["d_tns"] = (s["tns"] - pre["tns"]) / abs(pre["tns"] + e)
    t["d_dpower"] = (pre["dyn_power_mw"] - s["dyn_power_mw"]) / pre["dyn_power_mw"]
    t["d_lpower"] = (pre["leak_power_mw"] - s["leak_power_mw"]) / pre["leak_power_mw"]
    t["S_PPA"] = p["w_tns"] * t["d_tns"] + p["w_dpower"] * t["d_dpower"] + p["w_lpower"] * t["d_lpower"]
    t["P_ERC"] = (p["w_slew"] * rel(s["slew_over_sum"], pre["slew_over_sum"])
                  + p["w_cap"] * rel(s["cap_over_sum"], pre["cap_over_sum"])
                  + p["w_fanout"] * rel(s["fanout_over_sum"], pre["fanout_over_sum"]))
    tB = base["tool_runtime"] * p["baseline_tool_runtime_scale"]
    if s.get("tool_runtime") in ("", None):
        print(f"score: no tool_runtime for {base.get('design')}: tool runtime term set to 0",
              file=sys.stderr)
        s = {**s, "tool_runtime": tB}
    fB = base["flow_runtime"] * p["baseline_flow_runtime_scale"]
    t["R"] = (p["w_tool_runtime"] * (s["tool_runtime"] - tB) / tB
              + p["w_flow_runtime"] * (s["flow_runtime"] - fB) / fB)
    t["P_dis"] = p["w_dis"] * rel(s["avg_disp"], base["avg_disp"])
    t["P_overflow"] = (p["w_max_overflow"] * rel(s["max_gr_overflow"], p["max_overflow_thr"])
                       + p["w_total_overflow"] * rel(s["total_gr_overflow"], p["total_overflow_thr"]))
    score = t["S_PPA"] - t["P_ERC"] - t["R"] - t["P_dis"] - t["P_overflow"]
    if not s.get("legal", 1):
        score = 0.0
    return score, t


def cmd_score(a):
    p = get_params(a.profile, a.params)
    designs = load_designs()
    sol, pre, base = read_table(a.table), read_table(a.preopt), read_table(a.baseline)
    total = 0.0
    out_rows = []
    for d, info in designs.items():
        if d not in sol:
            continue
        missing = [n for n, tb in (("preopt", pre), ("baseline", base)) if d not in tb]
        if missing:
            print(f"score: {d}: no {'/'.join(missing)} row, skipped", file=sys.stderr)
            continue
        sc, t = design_score(sol[d], pre[d], base[d], p)
        mult = float(info["multiplier"])
        total += mult * sc
        out_rows.append({"design": d, "multiplier": mult, "score": round(sc, 2),
                         **{k: round(v, 4) for k, v in t.items()}})
    w = csv.DictWriter(sys.stdout, fieldnames=list(out_rows[0].keys()))
    w.writeheader()
    w.writerows(out_rows)
    print(f"TOTAL,{total:.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="run dirs -> metric table")
    c.add_argument("run_root", help="e.g. results/baseline")
    c.add_argument("-o", "--out")
    c.set_defaults(func=cmd_collect)
    s = sub.add_parser("score", help="metric table -> scores")
    s.add_argument("table")
    s.add_argument("--preopt", default=str(REPO / "repro/data/preopt.csv"))
    s.add_argument("--baseline", default=str(REPO / "repro/data/baseline.csv"))
    s.add_argument("--profile", choices=sorted(PROFILES), default="leaderboard")
    s.add_argument("--params", help="JSON file overriding individual constants")
    s.set_defaults(func=cmd_score)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
