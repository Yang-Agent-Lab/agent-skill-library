"""Check a single assignment of samples to independent units and optional partitions."""

import argparse
import csv
import json
from pathlib import Path


def inspect(path, design, require_cohort=False, require_fold=False):
    findings = []
    coverage = dict(
        design=design, samples=0, units=0, groups=0, cohorts=None, folds=None
    )

    def issue(level, code, line, detail):
        findings.append(
            dict(
                status=level,
                code=code,
                location=f"row {line}" if line else "table",
                detail=detail,
            )
        )

    seen = {}
    groups = set()
    partitions = {"cohort": {}, "fold": {}}
    samples = set()
    rows = 0
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(
                stream,
                delimiter="\t" if path.suffix.lower() == ".tsv" else ",",
                strict=True,
            )
            cols = reader.fieldnames or []
            if len(cols) != len(set(cols)) or not {"sample", "unit", "group"}.issubset(
                cols
            ):
                raise ValueError
            used = ["sample", "unit", "group"] + [k for k in partitions if k in cols]
            for row in reader:
                rows += 1
                num = reader.line_num
                if None in row or any(
                    row[k] is None
                    or row[k].strip() != row[k]
                    or row[k].casefold() in {"", "na", "n/a", "null", "nan"}
                    for k in used
                ):
                    issue(
                        "unknown",
                        "missing_mapping",
                        num,
                        "标识、组别或划分字段不完整，不能确定独立性",
                    )
                    continue
                unit = row["unit"]
                if row["sample"] in samples:
                    issue(
                        "block",
                        "duplicate_sample",
                        num,
                        "一份样本出现多行，需核实样本标识",
                    )
                samples.add(row["sample"])
                groups.add(row["group"])
                if unit in seen and design == "independent":
                    issue(
                        "block", "repeated_unit", num, "独立样本设计中一个单位重复计入"
                    )
                seen.setdefault(unit, num)
                for field, bucket in partitions.items():
                    if (
                        field in cols
                        and bucket.setdefault(unit, row[field]) != row[field]
                    ):
                        issue(
                            "block",
                            "overlap_" + field,
                            num,
                            "同一独立单位跨队列或验证折，需核实数据泄漏",
                        )
            coverage.update(
                rows=rows, samples=len(samples), units=len(seen), groups=len(groups)
            )
            for field, required in [("cohort", require_cohort), ("fold", require_fold)]:
                if field in cols:
                    coverage[field + "s"] = len(set(partitions[field].values()))
                if required and (coverage[field + "s"] or 0) < 2:
                    issue(
                        "unknown",
                        "insufficient_" + field,
                        0,
                        "未提供至少两个可核对的划分",
                    )
            if not seen:
                issue("unknown", "empty", 0, "没有可核对的样本")
            if len(seen) < len(samples) and design == "repeated":
                issue(
                    "review",
                    "paired_model",
                    0,
                    "存在重复测量，请核对配对或重复测量方法",
                )
    except (OSError, ValueError, csv.Error, UnicodeError):
        issue("unknown", "invalid_mapping", 0, "核对文件、编码和映射列")
    state = max(
        ["clear"] + [f["status"] for f in findings],
        key=["clear", "review", "unknown", "block"].index,
    )
    return dict(
        status=state,
        findings=findings[:100],
        coverage=coverage,
        findings_count=len(findings),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("table", type=Path)
    cli.add_argument("--design", required=True, choices=["independent", "repeated"])
    cli.add_argument("--require-cohort", action="store_true")
    cli.add_argument("--require-fold", action="store_true")
    a = cli.parse_args()
    print(
        json.dumps(
            inspect(a.table, a.design, a.require_cohort, a.require_fold),
            ensure_ascii=False,
        )
    )
