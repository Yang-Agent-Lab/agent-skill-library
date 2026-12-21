import json
import math
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("input must be an object")
    report, executed = data.get("report"), data.get("executed")
    if not isinstance(report, dict) or not isinstance(executed, dict):
        raise ValueError("report and executed must be objects")
    missing = []
    for label, side in (("report", report), ("executed", executed)):
        method = side.get("method")
        if not isinstance(method, str) or not method.strip():
            missing.append(label + ".method")
        required = (
            {"top-k": "k", "relative-max": "threshold"}.get(method)
            if isinstance(method, str)
            else None
        )
        if required:
            value = side.get(required)
            valid = (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
            )
            valid = valid and (
                isinstance(value, int) and value > 0
                if required == "k"
                else 0 <= value <= 1
            )
            if not valid:
                missing.append(label + "." + required)
    keys = set(report) | set(executed)
    for key in keys:
        if (
            key not in report
            or key not in executed
            or report.get(key) is None
            or executed.get(key) is None
        ):
            missing.append(key)
    differences = sorted(
        key
        for key in keys
        if key in report
        and key in executed
        and report[key] is not None
        and executed[key] is not None
        and report[key] != executed[key]
    )
    result = {
        "status": "different" if differences else "unknown" if missing else "aligned",
        "differences": differences,
        "missing": sorted(set(missing)),
    }
except (OSError, ValueError, IndexError, TypeError) as exc:
    result = {"status": "unknown", "differences": [], "missing": [str(exc)]}
print(json.dumps(result, ensure_ascii=False))
