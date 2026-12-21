import json
import os
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not isinstance(data.get("writes"), list):
        raise ValueError("writes must be a list")
    seen = {}
    errors = []
    for index, item in enumerate(data["writes"]):
        if not isinstance(item, dict):
            errors.append({"index": index, "reason": "item must be an object"})
            continue
        writer, path, cwd = item.get("writer"), item.get("path"), item.get("cwd", ".")
        if any(not isinstance(x, str) or not x.strip() for x in (writer, path, cwd)):
            errors.append(
                {
                    "index": index,
                    "reason": "writer, path and cwd must be nonempty strings",
                }
            )
            continue
        if os.path.isabs(cwd) or os.path.isabs(path):
            errors.append({"index": index, "reason": "absolute path"})
            continue
        normalized_cwd = os.path.normpath(cwd)
        normalized = os.path.normpath(os.path.join(cwd, path))
        if (
            normalized_cwd == ".."
            or normalized_cwd.startswith("../")
            or normalized == ".."
            or normalized.startswith("../")
        ):
            errors.append({"index": index, "reason": "outside root"})
            continue
        seen.setdefault(normalized, set()).add(writer)
    conflicts = [
        {"path": p, "writers": sorted(w)} for p, w in sorted(seen.items()) if len(w) > 1
    ]
    result = {"conflicts": conflicts, "errors": errors}
except (OSError, ValueError, IndexError, TypeError) as exc:
    result = {"conflicts": [], "errors": [{"reason": str(exc)}]}
print(json.dumps(result, ensure_ascii=False))
sys.exit(1 if result["errors"] else 0)
