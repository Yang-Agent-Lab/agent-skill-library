#!/usr/bin/env python3
"""Read-only heuristic review; never execute inspected files."""

import ast
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else None
if root is None or not root.is_dir():
    print(
        json.dumps(
            {
                "status": "error",
                "findings": [],
                "coverage": {"error": "expected an existing directory"},
            }
        )
    )
    sys.exit(2)
findings, files, skipped, outputs = [], [], 0, {}
for base in (root, root / "scripts"):
    if base.is_symlink() or not base.is_dir():
        continue
    for p in base.iterdir() if base == root else base.rglob("*"):
        if p.is_symlink():
            skipped += 1
            continue
        if not p.is_file() or p.suffix.lower() not in (".r", ".py"):
            continue
        # Avoid traversing symbolic-link parents and inspecting unrelated root subtrees.
        if any(
            x.is_symlink()
            for x in p.relative_to(root).parents
            if str(x) != "."
            for x in [root / x]
        ):
            skipped += 1
            continue
        rel = p.relative_to(root)
        if base == root and len(rel.parts) > 1:
            continue
        files.append(p)
for index, p in enumerate(sorted(set(files)), 1):
    rel = f"script_{index}"
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        findings.append({"file": rel, "kind": "unreadable", "severity": "warning"})
        continue
    if len(p.relative_to(root).parts) > 2:
        findings.append({"file": rel, "kind": "nested_script", "severity": "warning"})
    variables = {}
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue

        def add(kind, severity="warning"):
            findings.append(
                {"file": rel, "line": n, "kind": kind, "severity": severity}
            )

        assignment = re.match(r"^([\w.]+)\s*(?:<-|=)\s*['\"]([^'\"]+)['\"]", s)
        if assignment:
            variables[assignment.group(1)] = assignment.group(2)
        masked = re.sub(
            r"(['\"])(?:\\.|(?!\1).)*?\1|#.*$", lambda m: " " * len(m.group()), s
        )
        if re.search(
            r"\bfunction\s*\(|\bdef\s+\w+\s*\(|(?<![\w.$])lambda\s*(?:[\w, *]+)?\s*:",
            masked,
        ):
            add("function_or_anonymous")
        if re.search(r"\b(source|exec|eval)\s*\(", s):
            add("dynamic_execution")
        if ";" in masked:
            add("multiple_statements")
        if len(line) > 120:
            add("long_line")
        if re.search(
            r"""['"][^'"]*\b(?:p(?:-?value)?|rho|auc)\s*[=:<>]\s*[+-]?(?:\d*\.)?\d+(?:e[+-]?\d+)?[^'"]*['"]""",
            s,
            re.I,
        ) and re.search(r"\b(?:annotate|geom_text|text|label)\s*\(", masked, re.I):
            add("hardcoded_plot_statistic")
        if re.search(
            r"\b(write\.csv|write\.table|ggsave|pdf|png|savefig|to_csv|saveRDS)\s*\(", s
        ):
            # Filename is a heuristic; report basename only, never source strings or absolute paths.
            candidates = re.findall(
                r"['\"]([^'\"]+\.(?:csv|tsv|pdf|png|rds))['\"]", s, re.I
            )
            for v in re.findall(r"\b[A-Za-z_][\w.]*\b", s):
                if v in variables and re.search(
                    r"\.(csv|tsv|pdf|png|rds)$", variables[v], re.I
                ):
                    candidates.append(variables[v])
            path_call = re.search(
                r"file\.path\(\s*([\w.]+|'[^']*'|\"[^\"]*\")\s*,\s*['\"]([^'\"]+)['\"]\s*\)",
                s,
            )
            resolved = {}
            if path_call:
                parent = path_call.group(1)
                parent = (
                    parent[1:-1]
                    if parent.startswith(('"', "'"))
                    else variables.get(parent)
                )
                if parent is not None:
                    resolved[path_call.group(2)] = str(
                        Path(parent) / path_call.group(2)
                    )
            for name in candidates:
                name = resolved.get(name, name)
                outputs.setdefault(Path(name).name, []).append(
                    (rel, name, Path(name).parent != Path("."))
                )
    if len(lines) > 500:
        findings.append({"file": rel, "kind": "long_script", "severity": "warning"})
for name, occurrences in outputs.items():
    owners = {x[0] for x in occurrences}
    known_paths = {x[1] for x in occurrences if x[2]}
    if len(owners) > 1 and not (
        all(x[2] for x in occurrences) and len(known_paths) == len(occurrences)
    ):
        findings.append(
            {
                "kind": "duplicate_output_basename",
                "severity": "warning",
                "files": sorted(owners),
                "certainty": "possible",
            }
        )
print(
    json.dumps(
        {
            "status": "findings" if findings else "ok" if files else "unknown",
            "findings": findings,
            "coverage": {
                "scripts": len(set(files)),
                "skipped_symlinks": skipped,
                "scope": "root and scripts recursively",
                "method": "static heuristics; dynamic paths unresolved",
            },
        },
        ensure_ascii=False,
    )
)
