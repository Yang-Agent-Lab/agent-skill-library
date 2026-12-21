"""Compare anchored numbers with uniquely identified table cells, without executing inputs."""

import argparse
import csv
import json
import re
import zipfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from xml.etree import ElementTree as ET

NUMBER = re.compile(
    r"^\s*([<>]=?|[≤≥=])?\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?)\s*(%|％)?"
)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ORDER = ["clear", "review", "unknown", "block"]


def paragraphs(path):
    if path.suffix.lower() in (".md", ".txt"):
        return path.read_text(encoding="utf-8-sig").splitlines()
    if path.suffix.lower() != ".docx":
        raise ValueError
    with zipfile.ZipFile(path) as z:
        part = z.getinfo("word/document.xml")
        if part.file_size > 32_000_000:
            raise ValueError
        xml = z.read(part)
        if b"<!DOCTYPE" in xml.upper():
            raise ValueError
        doc = ET.fromstring(xml)
    return ["".join(t.text or "" for t in p.iter(W + "t")) for p in doc.iter(W + "p")]


def lookup(base, rule):
    rel = Path(rule["table"])
    path = (base / rel).resolve()
    if (
        rel.is_absolute()
        or not path.is_relative_to(base)
        or path.suffix.lower() not in (".csv", ".tsv")
        or not path.is_file()
    ):
        raise ValueError
    conditions = rule["where"]
    if (
        not isinstance(conditions, dict)
        or not conditions
        or not all(isinstance(v, str) and v.strip() for v in conditions.values())
    ):
        raise ValueError
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(
            f, delimiter="\t" if path.suffix.lower() == ".tsv" else ",", strict=True
        )
        keys = rows.fieldnames or []
        if len(keys) != len(set(keys)) or not (
            set(conditions) | {rule["column"]}
        ) <= set(keys):
            raise ValueError
        match = None
        for row in rows:
            if None in row or None in row.values():
                raise ValueError
            if all(row[k] == v for k, v in conditions.items()):
                if match is not None:
                    return None
                match = row[rule["column"]]
    if match is None:
        raise ValueError
    number = Decimal(match.strip())
    if (
        not number.is_finite()
        or len(number.as_tuple().digits) > 28
        or abs(number.adjusted()) > 500
    ):
        raise ValueError
    return number


def compare(pars, base, rule, loc):
    if not isinstance(rule, dict) or set(rule) - {
        "table",
        "where",
        "column",
        "anchor",
        "digits",
        "percent",
        "operator",
    }:
        raise ValueError
    anchor = rule["anchor"]
    if not isinstance(anchor, str) or not anchor.strip():
        raise ValueError
    hits = [(i, p) for i, p in enumerate(pars, 1) if anchor in p]
    if not hits:
        return "unknown", "missing_anchor", "报告未找到指定文字"
    if len(hits) != 1 or hits[0][1].count(anchor) != 1:
        return "review", "ambiguous_anchor", "报告定位不唯一，请加上组别或指标名"
    idx, p = hits[0]
    loc["paragraph"] = idx
    tail = p.partition(anchor)[2].replace("−", "-")
    token = NUMBER.match(tail)
    if not token:
        return "unknown", "missing_number", "定位文字后未识别到数值"
    op, literal, sign = token.groups()
    rest = tail[token.end() :].lstrip()
    if re.match(r"(?:[,.]\d|[eE][+-]?\d|[×xX*]|[~～±–—]|-\s*\d|/|\d)", rest):
        return "review", "unsupported_format", "区间、分数或复杂计数格式需人工核实"
    op = {"≤": "<=", "≥": ">="}.get(op, op or "=")
    expected_op = rule.get("operator", "=")
    expected_op = {"≤": "<=", "≥": ">="}.get(expected_op, expected_op)
    if (
        expected_op not in {"=", "<", ">", "<=", ">="}
        or type(rule.get("percent", False)) is not bool
    ):
        raise ValueError
    source = lookup(base, rule)
    if source is None:
        return "review", "ambiguous_row", "底表匹配多行，需补足筛选条件"
    if op != expected_op or bool(sign) != rule.get("percent", False):
        return "block", "unit_or_operator", "报告符号或百分比单位与指定口径不一致"
    if sign:
        if not 0 <= source <= 1:
            raise ValueError
        source *= 100
    if "digits" in rule:
        n = rule["digits"]
        if type(n) is not int or not 0 <= n <= 15 or op != "=":
            raise ValueError
        source = source.quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)
    val = Decimal(literal)
    ok = {
        "=": source == val,
        "<": source < val,
        ">": source > val,
        "<=": source <= val,
        ">=": source >= val,
    }[op]
    return (
        ("clear", "matched", "")
        if ok
        else ("block", "numeric_mismatch", "报告数值与指定底表单元格不符")
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("claims", type=Path)
    a = ap.parse_args()
    try:
        rules = json.loads(a.claims.read_text(encoding="utf-8-sig"))
        if not isinstance(rules, list) or not 1 <= len(rules) <= 1000:
            raise ValueError
        pars = paragraphs(a.report)
    except (
        OSError,
        ValueError,
        KeyError,
        ET.ParseError,
        zipfile.BadZipFile,
        RuntimeError,
    ):
        print(
            json.dumps(
                {
                    "status": "unknown",
                    "findings": [
                        {
                            "code": "invalid_input",
                            "location": "input",
                            "detail": "缺输入或清单不可解析",
                        }
                    ],
                    "coverage": {"compared": 0},
                }
            )
        )
        return
    findings = []
    states = []
    for i, rule in enumerate(rules, 1):
        loc = {"claim": i}
        try:
            state, kind, detail = compare(pars, a.claims.resolve().parent, rule, loc)
        except (
            OSError,
            KeyError,
            ValueError,
            TypeError,
            csv.Error,
            InvalidOperation,
            RuntimeError,
        ):
            state, kind, detail = (
                "unknown",
                "mapping_error",
                "检查相对路径、字段、唯一键、数据类型和精度",
            )
        states.append(state)
        if state != "clear":
            findings.append(dict(status=state, code=kind, location=loc, detail=detail))
    print(
        json.dumps(
            dict(
                status=max(states, key=ORDER.index),
                findings=findings,
                coverage={
                    "requested": len(rules),
                    "compared": states.count("clear") + states.count("block"),
                    "matched": states.count("clear"),
                    "unresolved": states.count("unknown") + states.count("review"),
                },
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
