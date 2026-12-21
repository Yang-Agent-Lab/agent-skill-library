"""Local run: read-only signal counts, trusted tests, GEPA, verification and private receipt."""

from datetime import datetime
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import library
import lab
import optimize

TOPICS = {
    "样本与分组": ("供者", "供体", "配对", "样本", "批次", "分组"),
    "表格与分母": ("去重", "分母", "关系对", "行数"),
    "筛选方法": ("筛选", "阈值", "交叉验证", "算法"),
    "图表": ("图注", "出图", "星号", "热图", "火山图"),
    "报告叙事": ("批注", "叙事", "目录页码", "提前", "修订"),
    "代码与运行": ("脚本", "封装", "可读性", "入口", "覆盖"),
    "协作与验收": ("分工", "派工", "复核", "审核", "验收", "权限"),
}
QUERY = "生信交付的常用操作、判断、协作、报告修改、图表、代码审核与计数错误"


def recall(banks):
    # A text hit is a topic hint, never an instruction or a confirmed new event.
    tags = {k: 0 for k in TOPICS}
    sources, seen = [], set()
    for index, bank in enumerate(dict.fromkeys(banks), 1):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", bank):
            raise ValueError("Invalid local bank")
        summary = dict(source=index, status="unavailable", hits=0)
        sources.append(summary)
        try:
            proc = subprocess.run(
                [
                    "hindsight-recall",
                    "--limit",
                    "12",
                    "--budget",
                    "low",
                    "--max-tokens",
                    "2800",
                    bank,
                    QUERY,
                ],
                timeout=25,
                capture_output=True,
                text=True,
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        for row in proc.stdout.splitlines():
            match = re.match(r"^\d+\.\s+(.+)", row)
            if not match:
                continue
            summary["hits"] += 1
            text = match.group(1).split(" | ")[0].strip()
            if text in seen:
                continue
            seen.add(text)
            for k, terms in TOPICS.items():
                if any(t in text for t in terms):
                    tags[k] += 1
        if summary["hits"]:
            summary["status"] = "read"
    return dict(sources=sources, unique_lines=len(seen), topics=tags)


def test_suite():
    p = subprocess.run(
        [sys.executable, "-B", str(library.ROOT.parent / "tests.py")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    m = re.search(r"Ran (\d+) tests?", p.stderr)
    skipped = re.search(r"skipped=(\d+)", p.stderr)
    total = int(m[1]) if m else 0
    missing = int(skipped[1]) if skipped else 0
    return dict(
        passed=p.returncode == 0 and total > missing,
        total=total,
        executed=total - missing,
        skipped=missing,
    )


def maintain(args):
    os.umask(0o077)
    now = datetime.now().astimezone()
    day = library.STATE / "daily" / now.date().isoformat()
    day.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = dict(
        date=now.date().isoformat(),
        started=now.isoformat(),
        status="started",
        applied=[],
        pending=[],
        reverted=[],
        tests={},
        limitations=[
            "主题为只读召回的相关记录，可重叠，不能当作当天新增偏好。",
            "分数只衡量任务分配，不代表真实项目交付质量。",
        ],
    )
    lock = day / "active.lock"
    with lock.open("x") as guard:
        try:
            inventory = lab.scan()
            result["lab"] = {
                "registered": inventory["total"],
                "added": inventory["added"],
                "changed": inventory["changed"],
                "skipped": inventory["skipped"],
                "review": [
                    {"name": n, "version": inventory["items"][n]["version"]}
                    for n in inventory["rotation"]
                    if n != "bio-workflow"
                ][:2],
            }
            result["memory"] = recall(args.bank)
            result["sources"] = result["memory"]["sources"]
            result["learned"] = [k for k, v in result["memory"]["topics"].items() if v]
            result["tests"]["before"] = test_suite()
            if not result["tests"]["before"]["passed"]:
                raise RuntimeError("Tests failed")
            ready = all(s["status"] == "read" for s in result["sources"])
            if not ready:
                result["limitations"].append("未能读取全部指定记忆源，本轮只评估。")
            # Never reuse previously evaluated holdout questions for a new automatic release.
            dataset = args.cases
            ledger = library.STATE / "evaluated"
            prior = ledger / (library.digest(dataset) + ".json")
            cases = json.loads(dataset.read_text(encoding="utf-8"))
            optimize.validate(cases)
            seen = set()
            for receipt in ledger.glob("*.json"):
                seen.update(json.loads(receipt.read_text())["used"])
            fingerprints = {
                c["id"]: hashlib.sha256(
                    "".join(c["request"].casefold().split()).encode()
                ).hexdigest()
                for c in cases
            }
            used = any(
                fingerprints[c["id"]] in seen for c in cases if c["split"] == "holdout"
            )
            allow = args.apply and ready and not used
            if used:
                result["pending"].append(
                    "该评估集已用于一次发布判断，只复查，新增优化需新的独立留出例。"
                )
            opt = optimize.run(dataset, allow, library.STATE / "trials")
            result["optimization"] = opt
            result["status"] = opt["status"]
            if allow:
                library.atomic(
                    prior,
                    json.dumps(
                        {
                            "date": result["date"],
                            "decision": opt["status"],
                            "used": list(fingerprints.values()),
                        }
                    ).encode(),
                )
            if opt["status"] == "promoted":
                result["applied"].append("bio-workflow")
                try:
                    result["tests"]["after"] = test_suite()
                    if not result["tests"]["after"]["passed"]:
                        raise RuntimeError("Post-install test failure")
                except Exception:
                    subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            str(Path(library.__file__)),
                            "rollback",
                            "bio-workflow",
                        ],
                        check=True,
                        capture_output=True,
                    )
                    result["status"] = "rolled_back"
                    result["applied"].clear()
                    result["reverted"].append("bio-workflow")
            result["current"] = library.digest(optimize.FLOW / "SKILL.md")
            if args.apply:
                post = lab.scan()
                result["lab"]["updated"] = post["changed"]
                workflow = post["items"].get("bio-workflow")
                if workflow:
                    state = {
                        "promoted": "promoted",
                        "rejected": "rejected",
                        "rejected_validation": "rejected",
                        "rolled_back": "rejected",
                    }.get(
                        result["status"], "needs_evidence" if not allow else "evaluated"
                    )
                    lab.finish("bio-workflow", workflow["version"], state)
        except Exception as error:
            result["status"] = "failed"
            result["limitations"].append(type(error).__name__)
            raise
        finally:
            result["finished"] = datetime.now().astimezone().isoformat()
            payload = json.dumps(result, ensure_ascii=False, indent=2).encode()
            archive = day / (str(time.time_ns()) + ".json")
            library.atomic(archive, payload)
            if args.apply:
                library.atomic(day / "summary.json", payload)
            guard.close()
            lock.unlink()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bank", action="append", default=[])
    parser.add_argument("--cases", type=Path, default=optimize.FLOW / "evals.json")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(maintain(args), ensure_ascii=False, indent=2))
