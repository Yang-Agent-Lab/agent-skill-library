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
    return sorted(
        stage
        for stage, terms in rules.items()
        if any(term.casefold() in text.casefold() for term in terms)
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: route.py TASK")
    result = route(sys.argv[1], parse(ENTRY.read_text(encoding="utf-8")))
    print(json.dumps({"steps": result, "needs_review": not result}))
