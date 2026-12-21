import csv
import json
import math
import sys
from pathlib import Path

# Read and validate inputs.
if len(sys.argv) != 4:
    sys.exit("usage: run.py matrix.csv metadata.csv new_output_dir")
with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
    rows = list(csv.reader(f))
if not rows or len(rows[0]) < 2 or rows[0][0] != "gene":
    sys.exit("invalid matrix header")
samples = rows[0][1:]
if any(
    not x or x != x.strip() or x.upper() in {"NA", "NAN", "NULL", "N/A"} or x == "gene"
    for x in samples
) or len(set(samples)) != len(samples):
    sys.exit("invalid or duplicate sample")
genes = set()
for row in rows[1:]:
    if (
        len(row) != len(samples) + 1
        or not row[0]
        or row[0] != row[0].strip()
        or row[0].upper() in {"NA", "NAN", "NULL", "N/A"}
        or row[0] in genes
    ):
        sys.exit("invalid or duplicate gene")
    genes.add(row[0])
    try:
        values = [float(x) for x in row[1:]]
    except ValueError:
        sys.exit("invalid expression value")
    if not all(math.isfinite(x) for x in values):
        sys.exit("nonfinite expression value")
if not genes:
    sys.exit("empty matrix")
with open(sys.argv[2], newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not {"sample", "group"} <= set(fields):
        sys.exit("invalid metadata header")
    metadata = list(reader)
required = ["sample", "group"]
if "donor" in fields:
    required.append("donor")
if any(
    None in r
    or any(
        r[k] is None
        or not r[k]
        or r[k] != r[k].strip()
        or r[k].upper() in {"NA", "NAN", "NULL", "N/A"}
        for k in required
    )
    for r in metadata
):
    sys.exit("invalid required metadata value")
ids = [r["sample"] for r in metadata]
if len(ids) != len(set(ids)) or set(ids) != set(samples):
    sys.exit("sample identifiers do not match uniquely")
if "donor" in fields and len({r["donor"] for r in metadata}) != len(metadata):
    sys.exit("duplicate statistical unit")
# Write aligned outputs without overwriting.
out = Path(sys.argv[3])
out.mkdir()
with (out / "matrix.csv").open("w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(rows)
by_sample = {r["sample"]: r for r in metadata}
with (out / "metadata.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(by_sample[x] for x in samples)
with (out / "groups.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["sample", "group"])
    writer.writeheader()
    for sample in samples:
        writer.writerow({"sample": sample, "group": by_sample[sample]["group"]})
(out / "summary.json").write_text(
    json.dumps(
        {
            "samples": len(samples),
            "genes": len(genes),
            "groups": len({r["group"] for r in metadata}),
        },
        indent=2,
    )
    + "\n"
)
