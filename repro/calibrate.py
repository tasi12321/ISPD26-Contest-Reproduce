#!/usr/bin/env python3
"""Check repro/score.py against the published final leaderboard (README.md).

    python3 repro/calibrate.py [--profile pdf|leaderboard] [--params p.json] [--fit-runtime]

For every published team row, recompute the design score from the row's own
metrics with our pre_opt / RSZ-baseline tables and print the residual
(published - ours). Also prints the RSZ baseline's own total, which the README
gives as 1107.55.

--fit-runtime: per design, solve for the baseline tool/flow runtimes (tB, fB)
that best explain the three teams' scores (least squares). Our runtimes come
from a different machine than the organizers', so the runtime term is the
least portable part of the score.

Label mapping: the README rows named ariane_h1 / ariane_h2 match
Benchmarks/ariane_h2 / ariane_h1 (swapped), and likewise for bsg_chip_h1 / h2. LABEL_MAP translates README
names to benchmark folder names.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score as S  # noqa: E402

LABEL_MAP = {"ariane_h1": "ariane_h2", "ariane_h2": "ariane_h1",
             "bsg_chip_h1": "bsg_chip_h2", "bsg_chip_h2": "bsg_chip_h1"}
RSZ_PUBLISHED_TOTAL = 1107.55


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", choices=sorted(S.PROFILES), default="leaderboard")
    ap.add_argument("--params")
    ap.add_argument("--preopt", default=str(HERE / "data/preopt.csv"))
    ap.add_argument("--baseline", default=str(HERE / "data/baseline.csv"))
    ap.add_argument("--label-map", help='JSON object overriding LABEL_MAP, e.g. \'{"bsg_chip_h1":"bsg_chip_h2"}\'')
    ap.add_argument("--fit-runtime", action="store_true")
    a = ap.parse_args()

    p = S.get_params(a.profile, a.params)
    lmap = dict(LABEL_MAP)
    if a.label_map:
        lmap.update(json.loads(a.label_map))
    designs = S.load_designs()
    pre, base = S.read_table(a.preopt), S.read_table(a.baseline)

    # RSZ baseline itself: R = 0 and P_dis = 0 by construction.
    tot, n = 0.0, 0
    print("RSZ baseline per design:")
    for d, info in designs.items():
        if d in pre and d in base:
            # R = 0 by definition: RSZ is its own runtime baseline.
            p_rsz = {**p, "baseline_tool_runtime_scale": 1.0, "baseline_flow_runtime_scale": 1.0}
            sc, t = S.design_score(base[d], pre[d], base[d], p_rsz)
            tot += float(info["multiplier"]) * sc
            n += 1
            print(f"  {d:18s} {sc:8.2f}")
    print(f"RSZ total over {n} designs: {tot:.2f}   (published, 12 designs: {RSZ_PUBLISHED_TOTAL})\n")

    rows = list(csv.DictReader(open(HERE / "data/leaderboard_final.csv")))
    by_design = {}
    print(f"{'team':7}{'README name':18}{'bench':18}{'pub':>8}{'ours':>9}{'resid':>8}"
          f"{'S_PPA':>8}{'P_ERC':>8}{'R':>8}{'P_dis':>7}")
    for r in rows:
        d = lmap.get(r["design"], r["design"])
        if d not in pre or d not in base:
            continue
        s = {k: float(v) for k, v in r.items() if k not in ("team", "design")}
        s["legal"] = 1
        sc, t = S.design_score(s, pre[d], base[d], p)
        res = s["design_score"] - sc
        by_design.setdefault(d, []).append((s, t, sc))
        print(f"{r['team']:7}{r['design']:18}{d:18}{s['design_score']:8.2f}{sc:9.2f}{res:8.2f}"
              f"{t['S_PPA']:8.2f}{t['P_ERC']:8.2f}{t['R']:8.2f}{t['P_dis']:7.2f}")

    if a.fit_runtime:
        print("\nPer-design runtime fit (published = S_PPA - P_ERC - P_dis - P_ov - R(tB, fB)):")
        wt, wf = p["w_tool_runtime"], p["w_flow_runtime"]
        for d, items in by_design.items():
            # target R_k = S_PPA - P_ERC - P_dis - P_ov - published
            #           = wt*t_k/tB + wf*f_k/fB - (wt + wf)    -> linear in 1/tB, 1/fB
            # (tB, fB printed are the organizers' values, before any scale.)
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
            print(f"  {d:18s} tB={tB:9.1f}s (ours {base[d]['tool_runtime']:7.0f})  "
                  f"fB={fB:7.1f}s (ours {base[d]['flow_runtime']:5.0f})  "
                  f"resid={', '.join(f'{r:+.2f}' for r in resid)}")


if __name__ == "__main__":
    main()
