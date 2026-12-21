"""Portable catalog, local promotion and version rollback for text skills."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(
    os.getenv("SKILL_EVOLVER_STATE", Path.home() / ".local/share/skill-evolver")
).expanduser()
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "absent"


def metadata(path):
    text = path.read_text(encoding="utf-8")
    blocks = text.split("\n---\n", 1)
    require(
        text.startswith("---\n") and len(blocks) == 2 and blocks[1].strip(),
        "Missing skill body",
    )
    meta = {}
    for line in blocks[0].splitlines()[1:]:
        key, sep, value = line.partition(":")
        require(sep and key not in meta, "Expected simple frontmatter")
        meta[key] = value.strip().strip("'\"")
    require(
        set(meta) == {"name", "description"} and meta["description"],
        "Expected name and description",
    )
    require(NAME.fullmatch(meta["name"]) and len(meta["name"]) <= 64, "Invalid name")
    return meta


def catalog(external):
    for base in [ROOT, *external]:
        for file in sorted(base.glob("*/SKILL.md")):
            if not file.is_file():
                continue
            if base == ROOT:
                info = metadata(file)
                require(info["name"] == file.parent.name, "Directory/name mismatch")
                yield dict(info, source="managed", digest=digest(file))
            else:
                # Untrusted external files are indexed by name only.
                yield dict(name=file.parent.name, source="external-read-only")


def location(name):
    require(
        NAME.fullmatch(name) and name != "skill-evolver" and len(name) <= 64,
        "Protected or invalid target",
    )
    folder = ROOT / name
    file = folder / "SKILL.md"
    require(
        not folder.is_symlink() and not file.is_symlink(), "Symlink target rejected"
    )
    require(
        not STATE.resolve().is_relative_to(ROOT.parent),
        "Keep private state outside library",
    )
    return file


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def evaluate(report, before, after):
    require(
        report["before"] == before and report["after"] == after and before != after,
        "Stale baseline or candidate",
    )
    cases = report["cases"]
    require(isinstance(cases, list) and len(cases) >= 2, "Missing cases")
    ids = set()
    for case in cases:
        key = case["id"]
        require(
            isinstance(key, str) and key.strip() and key not in ids,
            "Invalid or repeated case",
        )
        ids.add(key)
        require(
            type(case["old"]) is bool and type(case["new"]) is bool,
            "Need boolean observations",
        )
        require(
            case["split"] in ("dev", "holdout")
            and isinstance(case["evidence"], str)
            and case["evidence"].strip(),
            "Missing evidence",
        )
        require(not case["old"] or case["new"], "Regression detected")
    require(any(c["split"] == "dev" for c in cases), "No development case")
    require(
        any(c["split"] == "holdout" and c["new"] and not c["old"] for c in cases),
        "No holdout improvement",
    )
    return dict(
        total=len(cases),
        old=sum(c["old"] for c in cases),
        new=sum(c["new"] for c in cases),
    )


def promote(candidate, scores):
    report = json.loads(scores.read_text(encoding="utf-8"))
    name = report["skill"]
    file = location(name)
    require(metadata(candidate)["name"] == name, "Wrong skill")
    require(file.is_file() or not file.parent.exists(), "Refusing unmanaged folder")
    before = digest(file)
    raw = candidate.read_bytes()
    require(b"\x00" not in raw, "Invalid content")
    if name == "bio-workflow":
        pattern = re.compile(rb"<!-- routing:start -->.*?<!-- routing:end -->", re.S)
        old = file.read_bytes()
        require(
            len(pattern.findall(old)) == len(pattern.findall(raw)) == 1
            and pattern.sub(b"", old) == pattern.sub(b"", raw),
            "Workflow instructions protected",
        )
    after = hashlib.sha256(raw).hexdigest()
    require(len(raw) <= 24000, "Oversized entry")
    counts = evaluate(report, before, after)
    version = STATE / "history" / name / str(time.time_ns())
    version.mkdir(parents=True, mode=0o700, exist_ok=False)
    if before != "absent":
        atomic(version / "previous.md", file.read_bytes())
        require(digest(version / "previous.md") == before, "Concurrent edit")
    record = dict(skill=name, before=before, after=after, **counts)
    atomic(version / "change.json", json.dumps(record).encode())
    require(digest(file) == before, "Target changed")
    atomic(file, raw)
    require(digest(file) == after, "Failed to install")
    return dict(record, status="promoted")


def rollback(name):
    file = location(name)
    for version in sorted(
        (STATE / "history" / name).glob("*/change.json"), reverse=True
    ):
        prev = version.with_name("previous.md")
        marker = version.with_name("reverted")
        if marker.exists():
            continue
        report = json.loads(version.read_text(encoding="utf-8"))
        require(report["after"] == digest(file), "Unrecognized edit; refusing rollback")
        if report["before"] == "absent":
            require(
                list(file.parent.iterdir()) == [file],
                "New files in skill; refusing rollback",
            )
            file.parent.rename(
                ROOT.parent
                / ".local"
                / ("withdrawn-" + name + "-" + version.parent.name)
            )
        else:
            require(digest(prev) == report["before"], "Invalid backup")
            atomic(file, prev.read_bytes())
        atomic(marker, b"reverted\n")
        return dict(skill=name, status="reverted", digest=digest(file))
    raise ValueError("No previous release")


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="action", required=True)
    modes.add_parser("list").add_argument(
        "--external", type=Path, nargs="+", default=[]
    )
    modes.add_parser("digest").add_argument("file", type=Path)
    promote_cli = modes.add_parser("promote")
    promote_cli.add_argument("file", type=Path)
    promote_cli.add_argument("scores", type=Path)
    modes.add_parser("rollback").add_argument("name")
    args = parser.parse_args()
    if args.action == "list":
        result = list(catalog(args.external))
    elif args.action == "digest":
        result = digest(args.file)
    else:
        os.umask(0o077)
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (STATE / "writer.lock").open("x") as lock:
            try:
                if args.action == "promote":
                    result = promote(args.file, args.scores)
                else:
                    (ROOT.parent / ".local").mkdir(exist_ok=True)
                    result = rollback(args.name)
            finally:
                lock.close()
                (STATE / "writer.lock").unlink()
        if (Path(__file__).resolve().parent / "lab.py").is_file():
            import lab

            # Reload the inventory after promotion/rollback. Preserve the real
            # publication status if an unrelated lab entry is malformed.
            try:
                result["lab_registered"] = (
                    args.name in lab.scan()["items"]
                    if args.action == "rollback"
                    else result["skill"] in lab.scan()["items"]
                )
            except (ValueError, OSError, KeyError):
                result["lab_registered"] = False
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError) as error:
        raise SystemExit(str(error)) from None
