#!/usr/bin/env python3
"""Average displacement of the original movable cells between two DEFs.

    python3 displacement.py <pre_opt.def> <post_opt.def> [--json]

A cell counts as movable if it is PLACED (not FIXED / COVER) in the pre-opt DEF.
Displacement is the Manhattan distance of its lower-left corner, in microns
(DEF units / UNITS DISTANCE MICRONS). Inserted cells (absent pre-opt) are not
counted; pre-opt cells missing post-opt are reported separately.

The contest PDF does not define the exact averaging set, so several variants
are printed; repro/score.py uses `avg_um_all` unless told otherwise.
"""
import argparse
import json
import re
import sys

COMP_RE = re.compile(
    r"^\s*-\s+(\S+)\s+(\S+).*?\+\s+(PLACED|FIXED|COVER)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)")


def read_components(path):
    """Return ({name: (master, status, x, y)}, dbu_per_micron)."""
    comps, dbu, inside, buf = {}, None, False, ""
    with open(path, "r", errors="ignore") as f:
        for line in f:
            if not inside:
                if dbu is None and line.startswith("UNITS DISTANCE MICRONS"):
                    dbu = int(line.split()[3])
                elif line.startswith("COMPONENTS"):
                    inside = True
                continue
            if line.startswith("END COMPONENTS"):
                break
            buf += line.rstrip("\n") + " "
            if not line.rstrip().endswith(";"):
                continue  # component statement spans multiple lines
            m = COMP_RE.match(buf)
            if m:
                name, master, status, x, y = m.groups()
                comps[name] = (master, status, int(x), int(y))
            buf = ""
    if dbu is None:
        sys.exit(f"{path}: no UNITS DISTANCE MICRONS")
    return comps, dbu


def displacement(pre_def, post_def):
    pre, dbu = read_components(pre_def)
    post, dbu2 = read_components(post_def)
    if dbu != dbu2:
        sys.exit(f"DBU mismatch: {dbu} vs {dbu2}")
    total = moved = n = missing = fixed_moved = 0
    max_d = 0
    for name, (_, status, x, y) in pre.items():
        q = post.get(name)
        if q is None:
            missing += 1
            continue
        d = abs(q[2] - x) + abs(q[3] - y)
        if status != "PLACED":
            fixed_moved += d > 0
            continue
        n += 1
        total += d
        if d:
            moved += 1
            max_d = max(max_d, d)
    return {
        "movable_cells": n,
        "moved_cells": moved,
        "inserted_cells": len(set(post) - set(pre)),
        "missing_cells": missing,
        "fixed_cells_moved": fixed_moved,
        "avg_um_all": total / dbu / n if n else 0.0,
        "avg_um_moved": total / dbu / moved if moved else 0.0,
        "avg_dbu_all": total / n if n else 0.0,
        "max_um": max_d / dbu,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pre_def")
    ap.add_argument("post_def")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = displacement(a.pre_def, a.post_def)
    if a.json:
        print(json.dumps(r))
    else:
        for k, v in r.items():
            print(f"{k:18s} {v:.4f}" if isinstance(v, float) else f"{k:18s} {v}")


if __name__ == "__main__":
    main()
