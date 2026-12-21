import csv
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

# Validate cells and independent donors.
if len(sys.argv) != 3:
    sys.exit("usage: run.py cells.csv new_output_dir")
with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not {
        "cell",
        "donor",
        "group",
        "cell_type",
    } <= set(fields):
        sys.exit("invalid header")
    rows = list(reader)
if not rows or any(
    None in r
    or any(
        r[k] is None
        or not r[k]
        or r[k] != r[k].strip()
        or r[k].upper() in {"NA", "NAN", "NULL", "N/A"}
        for k in ("cell", "donor", "group", "cell_type")
    )
    for r in rows
):
    sys.exit("missing value or empty input")
if len({r["cell"] for r in rows}) != len(rows):
    sys.exit("duplicate cell")
groups = {}
counts = Counter()
for r in rows:
    donor, group, kind = r["donor"], r["group"], r["cell_type"]
    if donor in groups and groups[donor] != group:
        sys.exit("donor assigned to multiple groups")
    groups[donor] = group
    counts[donor, kind] += 1
kinds = sorted({r["cell_type"] for r in rows})
# Complete zero proportions and summarize donors equally.
donor_rows = []
for donor in sorted(groups):
    total = sum(counts[donor, k] for k in kinds)
    for kind in kinds:
        donor_rows.append(
            {
                "donor": donor,
                "group": groups[donor],
                "cell_type": kind,
                "cell_count": counts[donor, kind],
                "total_cells": total,
                "proportion": counts[donor, kind] / total,
            }
        )
summary = []
for group in sorted(set(groups.values())):
    for kind in kinds:
        values = [
            r["proportion"]
            for r in donor_rows
            if r["group"] == group and r["cell_type"] == kind
        ]
        summary.append(
            {
                "group": group,
                "cell_type": kind,
                "donors": len(values),
                "mean_proportion": statistics.mean(values),
                "median_proportion": statistics.median(values),
            }
        )
out = Path(sys.argv[2])
out.mkdir()
for name, data in [
    ("donor_proportions.csv", donor_rows),
    ("group_summary.csv", summary),
]:
    with (out / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
(out / "summary.json").write_text(
    json.dumps(
        {
            "donors": len(groups),
            "groups": len(set(groups.values())),
            "cell_types": len(kinds),
            "comparison": "descriptive only; no statistical test",
        },
        indent=2,
    )
    + "\n"
)
