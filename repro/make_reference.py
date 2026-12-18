#!/usr/bin/env python3
"""Build repro/data/reference.csv: the per-design values every score is normalised by.

    python3 repro/make_reference.py <Baseline.xlsx | cal_total_score.py> [-o repro/data/reference.csv]

Sources, recorded per row in the `source` column:
  beta_xlsx the organizers' "Beta submission evaluation results" workbook
            (sheet "Design Metrics", or "Design Scores" in the later Alpha+Beta
            workbook; the numbers are the same): pre_opt rows give the reference metrics
            and displacement, "OpenROAD RSZ" rows give the RSZ tool/flow
            runtimes and the organizers' per-design RSZ score (rsz_score). All
            12 designs, under the contest's names. Preferred: with it the
            leaderboard and the RSZ total 1107.55 are reproduced exactly.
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
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import CONTEST_TO_BENCH  # noqa: E402
COLS = ["design", "source", "tns", "dyn_power_mw", "leak_power_mw",
        "cap_over_sum", "slew_over_sum", "fanout_over_sum",
        "max_gr_overflow", "total_gr_overflow", "tool_runtime", "flow_runtime", "avg_disp",
        "rsz_score"]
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


def xlsx_rows(path, sheet):
    """Rows of one worksheet as lists of cell values (str), standard library only."""
    m = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(t.text or "" for t in si.iter(m + "t"))
                  for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(m + "si")]
    targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sh = next((s for s in ET.fromstring(z.read("xl/workbook.xml")).iter(m + "sheet")
               if s.get("name") in sheet), None)
    if sh is None:
        raise SystemExit(f"{path}: no sheet named any of {sheet}")
    target = targets[sh.get(rel)].lstrip("/")
    root = ET.fromstring(z.read(target if target.startswith("xl/") else "xl/" + target))
    rows = []
    for row in root.iter(m + "row"):
        vals = {}
        for c in row.iter(m + "c"):
            col = "".join(ch for ch in c.get("r") if ch.isalpha())
            v = c.find(m + "v")
            if v is not None:
                vals[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
            elif c.find(m + "is") is not None:
                vals[col] = "".join(t.text or "" for t in c.iter(m + "t"))
        rows.append(vals)
    return rows


def beta_xlsx_values(path):
    """{contest design name: {cal_total_score.py keys..., rsz_score}} from the workbook."""
    # Beta-only workbook: "Design Metrics"; Alpha+Beta workbook: "Design Scores".
    rows = xlsx_rows(path, ("Design Metrics", "Design Scores"))
    head = rows[0]
    col = {v: k for k, v in head.items()}
    out, team = {}, None
    for r in rows[1:]:
        team = " ".join((r.get("A") or "").split()) or team  # "OpenROAD \nResizer" -> "OpenROAD Resizer"
        d = r.get(col["design_name"])
        if not d:
            continue
        g = lambda name: float(r[col[name]])  # noqa: E731
        e = out.setdefault(d, {})
        if team == "pre_opt":
            e.update(tns=g("tns (ns)"), dpower=g("dynamic_power"), lpower=g("leakage_power"),
                     cap_over_sum=g("cap_over_sum"), slew_over_sum=g("slew_over_sum"),
                     fanout_over_sum=g("fanout_over_sum"), max_gr_overflow=g("max_gr_overflow"),
                     total_gr_overflow=g("total_gr_overflow"), displacement=g("avg_disp_dbu"))
        elif team in ("OpenROAD RSZ", "OpenROAD Resizer"):
            e.update(tool_runtime=g("tool_runtime"), flow_runtime=g("flow_runtime"),
                     rsz_score=g("design_score"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="Baseline.xlsx (organizers' workbook) or cal_total_score.py")
    ap.add_argument("-o", "--out", default=str(HERE / "data/reference.csv"))
    a = ap.parse_args()

    xlsx = a.source.endswith(".xlsx")
    raw = beta_xlsx_values(a.source) if xlsx else contest_values(a.source)
    contest = {CONTEST_TO_BENCH.get(k, k): v for k, v in raw.items()}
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
            row = {"design": d, "source": "beta_xlsx" if xlsx else "contest", "tns": c["tns"],
                   "dyn_power_mw": c["dpower"] / 1e9, "leak_power_mw": c["lpower"] / 1e9,  # pW -> mW
                   **{k: c[k] for k in ("cap_over_sum", "slew_over_sum", "fanout_over_sum",
                                        "max_gr_overflow", "total_gr_overflow",
                                        "tool_runtime", "flow_runtime")},
                   "avg_disp": c["displacement"], "rsz_score": c.get("rsz_score", "")}
            if xlsx:
                pass
            elif d in RUNTIME_FIT:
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
                         "avg_disp": 0, "rsz_score": ""})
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
