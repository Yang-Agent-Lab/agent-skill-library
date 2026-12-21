"""Deterministic, inspectable routing. The supplied text is never logged."""

import json
from pathlib import Path
import re
import sys

ENTRY = Path(__file__).resolve().parents[1] / "SKILL.md"
SECTION = re.compile(
    r"(?<=<!-- routing:start -->\n\x60\x60\x60json\n).*?(?=\n\x60\x60\x60\n<!-- routing:end -->)",
    re.S,
)
STAGES = set("plan sample count method figure report code delivery".split())


def parse(text):
    matches = SECTION.findall(text)
    if len(matches) != 1:
        raise ValueError("Expect exactly one routing section")
    data = json.loads(matches[0])
    if set(data) != STAGES:
        raise ValueError("Unknown stages")
    for terms in data.values():
        if not isinstance(terms, list) or not terms or len(terms) > 80:
            raise ValueError("Invalid term count")
        if any(
            not isinstance(t, str)
            or not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9-]{2,16}", t)
            for t in terms
        ):
            raise ValueError("Unsafe term")
    return data


def route(text, rules):
    # Omit explicit exclusions, including "只改批注，别动脚本".
    text = re.sub(
        r"(?:不要|别动|别改|不用|不需要|无需|跳过|不运行|不执行|禁止)[^，,。；;\n]*",
        "",
        text,
    )
    return sorted(
        stage
        for stage, terms in rules.items()
        if any(
            re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", text, re.I)
            if term.isascii()
            else term.casefold() in text.casefold()
            for term in terms
        )
    )


def execution_tools(text):
    """Suggest compatible tools only. Never initiate an analysis."""
    rules = {
        "bio-sample-align": r"样本对齐|分组表|样本顺序|列错位|样本映射",
        "bio-bulk-de": r"差异表达|差异分析|limma|deseq2",
        "bio-expression-roc": r"表达验证|单基因验证|(?<![a-z])(?:roc|auc)(?![a-z])",
        "bio-cell-composition": r"细胞比例|亚群比例|细胞组成|细胞占比|供体比例",
        "bio-survival-cox": r"(?<![a-z])cox(?![a-z])|生存回归|比例风险|预后回归",
    }
    if re.search(
        r"不(?:要|用|必|运行|执行)|禁止|仅检查|只读|只检查|只改|别动|只看|不要跑|只讨论|先讨论|只核对",
        text,
    ):
        return []
    result = [name for name, pattern in rules.items() if re.search(pattern, text, re.I)]
    if re.search(
        r"配对|重复测量|纵向|校正批次|调整批次|多因素|单细胞|单核|空间转录", text
    ):
        result = [n for n in result if n not in {"bio-bulk-de", "bio-expression-roc"}]
    if re.search(r"配对|重复测量|纵向|时间依赖|时变|竞争风险", text):
        result = [
            n for n in result if n not in {"bio-sample-align", "bio-survival-cox"}
        ]
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: route.py TASK")
    result = route(sys.argv[1], parse(ENTRY.read_text(encoding="utf-8")))
    tools = execution_tools(sys.argv[1])
    print(
        json.dumps(
            {
                "steps": result,
                "suggestions": tools,
                "needs_review": not (result or tools),
            }
        )
    )
