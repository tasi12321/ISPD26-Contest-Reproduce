#!/usr/bin/env python3
"""Check repro/score.py against the published final leaderboard (README.md).

    python3 repro/calibrate.py [--ref repro/data/reference.csv] [--params p.json] [--fit-runtime]

For every published team row, recompute the design score from the row's own
metrics with the reference table and print the residual (published - ours).
Also prints the RSZ baseline's own total (our measured RSZ metrics from
repro/data/baseline.csv, runtime term 0), which the README gives as 1107.55.

--fit-runtime: per design, solve for the reference tool/flow runtimes (t0, f0)
that best explain the three teams' scores (least squares).

Label mapping: the README rows named ariane_h1 / ariane_h2 match
Benchmarks/ariane_h2 / ariane_h1 (swapped), and likewise for bsg_chip_h1 / h2.
LABEL_MAP translates README names to benchmark folder names.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

LABEL_MAP = S.CONTEST_TO_BENCH
RSZ_PUBLISHED_TOTAL = 1107.55


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--params")
    ap.add_argument("--ref", default=str(HERE / "data/reference.csv"))
    ap.add_argument("--baseline", default=str(HERE / "data/baseline.csv"),
                    help="our measured RSZ metrics, for the RSZ total")
    ap.add_argument("--label-map", help='JSON object overriding LABEL_MAP, e.g. \'{"bsg_chip_h1":"bsg_chip_h2"}\'')
    ap.add_argument("--fit-runtime", action="store_true")
    a = ap.parse_args()

    p = S.get_params(a.params)
    lmap = dict(LABEL_MAP)
    if a.label_map:
        lmap.update(json.loads(a.label_map))
    designs = S.load_designs()
    ref, base = S.read_table(a.ref), S.read_table(a.baseline)

    # RSZ baseline itself: R = 0 by definition (RSZ is the runtime reference),
    # and the organizers' workbook records its displacement as 0.
    tot, n = 0.0, 0
    print("RSZ baseline per design:        ours  organizers   diff")
    for d, info in designs.items():
        if d in ref and d in base:
            rsz = {**base[d], "tool_runtime": ref[d]["tool_runtime"],
                   "flow_runtime": ref[d]["flow_runtime"], "avg_disp": 0.0}
            sc, t = S.design_score(rsz, ref[d], p)
            tot += float(info["multiplier"]) * sc
            n += 1
            org = ref[d].get("rsz_score")
            cmp = f"{org:11.4f} {org - sc:+7.4f}" if isinstance(org, float) else ""
            print(f"  {d:26s} {sc:9.4f} {cmp}")
    print(f"RSZ total over {n} designs: {tot:.4f}   (published, 12 designs: {RSZ_PUBLISHED_TOTAL})\n")

    rows = list(csv.DictReader(open(HERE / "data/leaderboard_final.csv")))
    by_design = {}
    print(f"{'team':7}{'README name':18}{'bench':18}{'pub':>8}{'ours':>9}{'resid':>8}"
          f"{'S_PPA':>8}{'P_ERC':>8}{'R':>8}{'P_dis':>7}{'P_ov':>7}  ref")
    for r in rows:
        d = lmap.get(r["design"], r["design"])
        if d not in ref:
            continue
        s = {k: float(v) for k, v in r.items() if k not in ("team", "design")}
        s["legal"] = 1
        sc, t = S.design_score(s, ref[d], p)
        res = s["design_score"] - sc
        by_design.setdefault(d, []).append((s, t, sc))
        print(f"{r['team']:7}{r['design']:18}{d:18}{s['design_score']:8.2f}{sc:9.2f}{res:8.2f}"
              f"{t['S_PPA']:8.2f}{t['P_ERC']:8.2f}{t['R']:8.2f}{t['P_dis']:7.2f}{t['P_overflow']:7.2f}  {ref[d]['source']}")

    if a.fit_runtime:
        print("\nPer-design runtime fit (published = S_PPA - P_ERC - P_dis - P_ov - R(tB, fB)):")
        wt, wf = p["w_tool_runtime"], p["w_flow_runtime"]
        for d, items in by_design.items():
            # target R_k = S_PPA - P_ERC - P_dis - P_ov - published
            #           = wt*t_k/tB + wf*f_k/fB - (wt + wf)    -> linear in 1/tB, 1/fB
            A, y = [], []
            for s, t, _ in items:
                Rk = t["S_PPA"] - t["P_ERC"] - t["P_dis"] - t["P_overflow"] - s["design_score"]
                A.append((wt * s["tool_runtime"], wf * s["flow_runtime"]))
                y.append(Rk + wt + wf)
            # 2x2 normal equations
            a11 = sum(u * u for u, _ in A); a12 = sum(u * v for u, v in A); a22 = sum(v * v for _, v in A)
            b1 = sum(u * yy for (u, _), yy in zip(A, y)); b2 = sum(v * yy for (_, v), yy in zip(A, y))
            det = a11 * a22 - a12 * a12
            if abs(det) < 1e-12:
                print(f"  {d:18s} singular")
                continue
            x1 = (b1 * a22 - b2 * a12) / det
            x2 = (a11 * b2 - a12 * b1) / det
            resid = [yy - (u * x1 + v * x2) for (u, v), yy in zip(A, y)]
            tB = 1 / x1 if x1 > 0 else float("inf")
            fB = 1 / x2 if x2 > 0 else float("inf")
            print(f"  {d:18s} t0={tB:9.1f}s (ref {ref[d]['tool_runtime']:7.0f})  "
                  f"f0={fB:7.1f}s (ref {ref[d]['flow_runtime']:5.0f})  "
                  f"resid={', '.join(f'{r:+.2f}' for r in resid)}")


if __name__ == "__main__":
    main()
