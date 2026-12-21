#!/usr/bin/env python3
import argparse
import csv
import json
import sys

parser = argparse.ArgumentParser(
    description="Audit counts without exposing input values"
)
parser.add_argument("file")
parser.add_argument("--key", action="append", required=True)
parser.add_argument("--expect-rows", type=int)
parser.add_argument("--expect-unique", type=int)
parser.add_argument("--unit")
parser.add_argument("--expect-units", type=int)
args = parser.parse_args()
findings = []
coverage = {
    "raw_rows": None,
    "valid_key_rows": None,
    "unique_keys": None,
    "independent_units": None,
    "bad_rows": None,
    "missing_key_rows": None,
    "missing_unit_rows": None,
    "duplicate_key_rows": None,
}
if args.expect_units is not None and not args.unit:
    findings.append({"code": "unit_column_required", "severity": "error"})
try:
    with open(args.file, encoding="utf-8-sig", newline="") as f:
        sample = f.read(8192)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t")
        except csv.Error:
            dialect = csv.excel_tab if args.file.lower().endswith(".tsv") else csv.excel
        reader = csv.reader(f, dialect, strict=True)
        header = next(reader, None)
        if not header:
            findings.append({"code": "missing_header", "severity": "error"})
        elif len(header) != len(set(header)):
            findings.append({"code": "duplicate_header", "severity": "error"})
        elif any(k not in header for k in args.key) or (
            args.unit and args.unit not in header
        ):
            findings.append({"code": "missing_column", "severity": "error"})
        elif len(args.key) != len(set(args.key)):
            findings.append({"code": "duplicate_key_argument", "severity": "error"})
        else:
            key_indices = [header.index(k) for k in args.key]
            unit_index = header.index(args.unit) if args.unit else None
            rows = bad = missing_keys = missing_units = valid = 0
            keys, units = set(), set()
            for row in reader:
                rows += 1
                if len(row) != len(header):
                    bad += 1
                    continue
                key = tuple(row[i].strip() for i in key_indices)
                if any(not value for value in key):
                    missing_keys += 1
                else:
                    valid += 1
                    keys.add(key)
                if unit_index is not None:
                    unit = row[unit_index].strip()
                    if unit:
                        units.add(unit)
                    else:
                        missing_units += 1
            coverage.update(
                raw_rows=rows,
                valid_key_rows=valid,
                unique_keys=len(keys),
                independent_units=len(units) if unit_index is not None else None,
                bad_rows=bad,
                missing_key_rows=missing_keys,
                missing_unit_rows=missing_units if unit_index is not None else None,
                duplicate_key_rows=valid - len(keys),
            )
            for code, count in [
                ("bad_rows", bad),
                ("missing_keys", missing_keys),
                ("duplicate_keys", valid - len(keys)),
                ("missing_units", missing_units),
            ]:
                if count:
                    findings.append(
                        {"code": code, "severity": "warning", "count": count}
                    )
            for label, actual, expected in [
                ("rows", rows, args.expect_rows),
                ("unique", len(keys), args.expect_unique),
                (
                    "units",
                    len(units) if unit_index is not None else None,
                    args.expect_units,
                ),
            ]:
                if expected is not None and actual is not None and actual != expected:
                    findings.append(
                        {
                            "code": "expected_" + label + "_mismatch",
                            "severity": "error",
                            "expected": expected,
                            "actual": actual,
                        }
                    )
except (OSError, UnicodeError, csv.Error):
    findings.append({"code": "unreadable_or_invalid_csv", "severity": "error"})
    # A parse error makes partial counts unsafe to present as totals.
    coverage = {key: None for key in coverage}
status = (
    "error"
    if any(x["severity"] == "error" for x in findings)
    else ("warning" if findings else "ok")
)
print(
    json.dumps(
        {"status": status, "findings": findings, "coverage": coverage},
        ensure_ascii=False,
    )
)
sys.exit(2 if status == "error" else 0)
