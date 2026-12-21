"""Read-only review coordinator. No user-supplied commands, no analysis and no upload."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys

LIB = Path(__file__).resolve().parents[2]
TITLE = {
    "plan": "方案与交付物",
    "revision": "批注及修订",
    "report": "报告叙事和引文",
    "figures": "图件与嵌图",
    "design": "独立单位与数据划分",
    "counts": "去重和分母",
    "claims": "正文与底表",
    "methods": "方法与参数",
    "code": "代码静态检查",
    "writes": "写入冲突",
}
FIX = {
    "plan": "逐项核对最新方案、交付文件和版本。",
    "revision": "对照原稿逐条核实回复和截图，清洁版另查批注与修订。",
    "report": "按段落核对命名顺序、图号和引文。",
    "figures": "比对原图和报告嵌图，目检分图字迹和裁切。",
    "design": "核对受试者映射、重复测量和数据划分。",
    "counts": "核对唯一键、分母和缺失行。",
    "claims": "复查定位文字、行键、符号和舍入。",
    "methods": "比对实际执行代码与文稿，结果相同也需核对规则。",
    "code": "回到对应行核查，并查实际运行回执。",
    "writes": "检查写入顺序和最终文件归属。",
}
ORDER = ("clear", "review", "unknown", "block")
MANUAL = [
    "逐项对照已确认的方案与变更，包括被遗漏的分析点",
    "核实分组来源、统计前提、验证独立性和结论边界",
    "逐页目检图表、排版与参考文献原始出处",
    "核实实际运行版本、权限、脱敏及返修截图真实性",
]


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def local(root, value, directory=False):
    require(isinstance(value, str) and value.strip() and not Path(value).is_absolute())
    p = root / value
    require(p.resolve().is_relative_to(root) and not p.is_symlink())
    require(p.is_dir() if directory else p.is_file())
    return p.resolve()


def finding(code, detail, location="input"):
    return dict(code=code, detail=detail, location=location)


def result(status, issues=None, coverage=None):
    require(status in ORDER)
    return dict(status=status, findings=issues or [], coverage=coverage or {})


def run(tool, *args):
    file = LIB / tool / "scripts/check.py"
    require(file.is_file() and file.resolve().is_relative_to(LIB))
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(file), *map(str, args)],
        text=True,
        capture_output=True,
        timeout=150,
    )
    require(proc.returncode in (0, 1, 2))
    data = json.loads(proc.stdout)
    require(isinstance(data, dict))
    if (
        proc.returncode
        and data.get("status") not in ("unknown", "error", "block")
        and not data.get("errors")
    ):
        raise ValueError("unexpected exit")
    return data


def plan(root, items):
    require(isinstance(items, list) and items)
    issues = []
    seen = set()
    fingerprints = 0
    for num, item in enumerate(items, 1):
        require(isinstance(item, dict) and set(item) <= {"file", "sha256"})
        pos = f"清单 #{num}"
        try:
            p = local(root, item["file"])
        except (KeyError, OSError, ValueError):
            issues.append(finding("missing", "清单文件缺失或路径不在允许范围内", pos))
            continue
        if p in seen:
            issues.append(
                finding("duplicate_item", "多项使用同一文件，请核对是否允许复用", pos)
            )
        seen.add(p)
        if not p.stat().st_size:
            issues.append(finding("empty", "文件为空", pos))
        if "sha256" in item:
            require(
                isinstance(item["sha256"], str)
                and re.fullmatch("[a-fA-F0-9]{64}", item["sha256"])
            )
            h = hashlib.sha256()
            with p.open("rb") as f:
                for part in iter(lambda: f.read(1 << 20), b""):
                    h.update(part)
            fingerprints += 1
            if item["sha256"].lower() != h.hexdigest():
                issues.append(finding("version", "内容与指定版本不一致", pos))
    codes = {i["code"] for i in issues}
    status = (
        "block"
        if codes & {"empty", "version"}
        else "unknown"
        if "missing" in codes
        else "review"
        if issues
        else "clear"
    )
    return result(
        status,
        issues,
        {"listed": len(items), "found": len(seen), "hashes_checked": fingerprints},
    )


def check(name, root, cfg, stage):
    if name == "plan":
        return plan(root, cfg[name])
    if name in ("report", "revision", "claims"):
        doc = local(root, cfg["report"])
        if name == "revision":
            require(doc.suffix.lower() == ".docx")
            opts = ["--stage", stage]
            if stage == "revision" and "original" in cfg:
                orig = local(root, cfg["original"])
                require(not doc.samefile(orig))
                opts.extend(["--original", orig])
            return run("bio-revision-review", doc, *opts)
        if name == "claims":
            return run("bio-claim-review", doc, local(root, cfg["claims"]))
        opts = ["--rules", local(root, cfg["rules"])] if "rules" in cfg else []
        data = run("bio-report-review", doc, *opts)
        entries = [
            x
            for x in data["findings"]
            if x.get("type") not in ("comments", "revisions")
        ]
        coverage = data["coverage"]
        status = (
            "unknown"
            if not coverage or data["status"] == "error"
            else "review"
            if entries
            else "unknown"
            if "unknown" in coverage.values()
            else "clear"
        )
        return result(status, entries, coverage)
    if name == "figures":
        opts = []
        if "report" in cfg:
            doc = local(root, cfg["report"])
            if doc.suffix.lower() == ".docx":
                opts.extend(["--report", doc])
        if "min_dpi" in cfg:
            dpi = cfg["min_dpi"]
            require(type(dpi) in (int, float) and math.isfinite(dpi) and dpi > 0)
            opts.extend(["--min-dpi", dpi])
        data = run("bio-figure-review", local(root, cfg[name], True), *opts)
        if "--report" not in opts and data["status"] == "clear":
            data["status"] = "unknown"
            data["findings"].append(finding("embedding_unknown", "未比对 Word 内嵌图"))
        return data
    if name == "design":
        opts = ["--design", cfg["design_type"]]
        for flag in ["cohort", "fold"]:
            val = cfg.get("require_" + flag, False)
            require(type(val) is bool)
            if val:
                opts.append("--require-" + flag)
        return run("bio-design-review", local(root, cfg[name]), *opts)
    if name == "methods":
        obj = run("method-alignment", local(root, cfg[name]))
        status = {"different": "block", "unknown": "unknown", "aligned": "clear"}[
            obj["status"]
        ]
        return result(
            status,
            []
            if status == "clear"
            else [finding("method_" + obj["status"], "核对两侧方法、参数和缺项")],
            {
                "differing_fields": len(obj.get("differences", [])),
                "missing_fields": len(obj.get("missing", [])),
            },
        )
    if name == "writes":
        p = local(root, cfg[name])
        require(json.loads(p.read_text())["writes"])
        obj = run("output-conflicts", p)
        status = (
            "unknown" if obj["errors"] else "review" if obj["conflicts"] else "clear"
        )
        return result(
            status,
            []
            if status == "clear"
            else [finding("check_targets", "对照写入清单核实多写入者与无效路径")],
            {"conflicts": len(obj["conflicts"]), "errors": len(obj["errors"])},
        )
    if name == "code":
        obj = run("bio-code-review", local(root, cfg[name], True))
        status = {"findings": "review", "ok": "clear"}.get(obj["status"], "unknown")
        if status == "clear" and obj["coverage"].get("skipped_symlinks"):
            status = "unknown"
        return result(status, obj["findings"], obj["coverage"])
    if name == "counts":
        require(isinstance(cfg[name], list) and cfg[name])
        rows = []
        issues = []
        states = []
        for i, table in enumerate(cfg[name], 1):
            try:
                require(
                    isinstance(table, dict)
                    and set(table)
                    <= {
                        "file",
                        "key",
                        "unit",
                        "expect_rows",
                        "expect_unique",
                        "expect_units",
                    }
                )
                keys = table["key"]
                require(
                    isinstance(keys, list)
                    and keys
                    and all(isinstance(k, str) and k for k in keys)
                )
                args = [local(root, table["file"])]
                for key in keys:
                    args.append("--key=" + key)
                if "unit" in table:
                    args.append("--unit=" + table["unit"])
                for field in ("expect_rows", "expect_unique", "expect_units"):
                    if field in table:
                        require(type(table[field]) is int and table[field] >= 0)
                        args.extend(["--" + field.replace("_", "-"), table[field]])
                obj = run("bio-count-audit", *args)
                rows.append(obj["coverage"])
                issues.extend(dict(x, table=i) for x in obj["findings"])
                mismatch = any(x["code"].endswith("_mismatch") for x in obj["findings"])
                states.append(
                    "block"
                    if mismatch
                    else {"warning": "review", "ok": "clear"}.get(
                        obj["status"], "unknown"
                    )
                )
            except (
                KeyError,
                ValueError,
                TypeError,
                OSError,
                subprocess.SubprocessError,
            ):
                rows.append({})
                issues.append(finding("input_error", "清单项无效或缺材料", f"表 #{i}"))
                states.append("unknown")
        return result(max(states, key=ORDER.index), issues, {"tables": rows})
    raise ValueError


def review(root, config, stage):
    cfg = json.loads(config.read_text(encoding="utf-8-sig")) if config else {}
    require(isinstance(cfg, dict))
    unexpected = set(cfg) - {
        "report",
        "original",
        "plan",
        "rules",
        "figures",
        "min_dpi",
        "code",
        "design",
        "design_type",
        "require_cohort",
        "require_fold",
        "counts",
        "claims",
        "methods",
        "writes",
    }
    # Without a manifest, only infer unambiguous files within this review copy.
    if "report" not in cfg:
        docs = [p for p in root.glob("*.docx") if not p.name.startswith(("~", "."))]
        if len(docs) == 1:
            cfg["report"] = docs[0].name
    if "figures" not in cfg and (root / "figures").is_dir():
        cfg["figures"] = "figures"
    if "code" not in cfg:
        if any(p.suffix.lower() in (".r", ".py") for p in root.iterdir()):
            cfg["code"] = "."
        elif (root / "scripts").is_dir():
            cfg["code"] = "scripts"
    checks = []
    for name, title in TITLE.items():
        try:
            out = check(name, root, cfg, stage)
            require(out["status"] in ORDER)
        except (
            OSError,
            KeyError,
            TypeError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
        ):
            out = result(
                "unknown",
                [
                    finding(
                        "input_unavailable", "未提供对应材料、配置无效或工具未能完成"
                    )
                ],
            )
        if unexpected and name == "plan":
            out["findings"].append(
                finding("unknown_field", "存在未识别的配置项，请核对清单字段")
            )
            if out["status"] != "block":
                out["status"] = "unknown"
        out.update(check=name, title=title, action=FIX[name])
        checks.append(out)
    counts = dict(Counter(x["status"] for x in checks))
    return dict(
        stage=stage,
        status=max(counts, key=ORDER.index),
        auto_approval=False,
        summary=counts,
        checks=checks,
        manual=MANUAL,
    )


def render(data):
    labels = {
        "block": "阻断",
        "review": "待核",
        "unknown": "缺证据",
        "clear": "指定项未见异常",
    }
    lines = [
        "# 交付前复核",
        "",
        "返修稿" if data["stage"] == "revision" else "最终稿",
        "",
        "本清单仅作初筛，不能代替独立验收。",
        "",
    ]
    lines.extend(
        ["，".join(f"{labels[k]} {data['summary'].get(k, 0)} 项" for k in labels), ""]
    )
    for check in sorted(data["checks"], key=lambda c: -ORDER.index(c["status"])):
        lines.append("## " + check["title"] + " · " + labels[check["status"]])
        if check["status"] != "clear":
            lines.append(check["action"])
        issues = check["findings"]
        # Show one example of each finding before repeated formatting warnings.
        first = {}
        for i, issue in enumerate(issues):
            first.setdefault(
                issue.get("code") or issue.get("type") or issue.get("kind"), i
            )
        indices = set(first.values())
        for i in (
            list(first.values()) + [i for i in range(len(issues)) if i not in indices]
        )[:12]:
            issue = issues[i]
            location = (
                issue.get("location") or issue.get("file") or issue.get("table") or ""
            )
            code = issue.get("code") or issue.get("type") or issue.get("kind")
            detail = (
                issue.get("detail")
                or issue.get("message")
                or {
                    "long_line": "代码行过长",
                    "duplicate_output_basename": "存在同名输出，核实是否写入同一目录",
                    "hardcoded_plot_statistic": "检查图中统计量是否写死",
                }.get(code, "")
            )
            if isinstance(location, dict):
                location = " / ".join(f"{k} {v}" for k, v in location.items())
            if "line" in issue:
                location = str(location) + " L" + str(issue["line"])
            value = " ".join(str(v) for v in [location, code, detail] if v)
            lines.append(
                "- " + value.replace("\n", " ").replace("<", "&lt;").replace("[", "\\[")
            )
        if len(check["findings"]) > 12:
            lines.append("更多条目见 JSON 输出。")
        lines.append("")
    lines.extend(["## 需人工核对", *["- " + x for x in data["manual"]]])
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--stage", required=True, choices=["revision", "final"])
    ap.add_argument("--config", type=Path)
    ap.add_argument("--format", choices=["json", "markdown"], default="json")
    args = ap.parse_args()
    try:
        require(args.root.is_dir() and not args.root.is_symlink())
        root = args.root.resolve()
        config = local(root, str(args.config)) if args.config else None
        data = review(root, config, args.stage)
    except (OSError, TypeError, ValueError, RuntimeError):
        data = dict(
            status="unknown",
            stage=args.stage,
            summary={"unknown": 1},
            auto_approval=False,
            checks=[
                dict(
                    title="复核范围",
                    status="unknown",
                    action="检查目录与配置文件",
                    findings=[],
                )
            ],
            manual=MANUAL,
        )
    print(
        render(data)
        if args.format == "markdown"
        else json.dumps(data, ensure_ascii=False, indent=2)
    )
    sys.exit({"clear": 0, "review": 1, "block": 2, "unknown": 3}[data["status"]])
