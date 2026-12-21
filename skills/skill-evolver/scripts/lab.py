"""Private, non-executing skill discovery and round-robin queue."""

import argparse
import fcntl
import hashlib
import json
import os
from datetime import date
from pathlib import Path

import library

ALLOWED = {".md", ".txt", ".py", ".json", ".yaml", ".yml", ".sh", ".toml", ".r"}
STATUSES = {"evaluated", "needs_evidence", "rejected", "promoted"}


def _home():
    root = library.ROOT.resolve()
    home = (library.STATE / "lab").resolve()
    if home.is_relative_to(root.parent) or home != library.STATE.resolve() / "lab":
        raise ValueError("Lab state must be outside the library")
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    return home


def _load(home):
    path = home / "index.json"
    if not path.exists():
        return {"items": {}, "clock": 0}
    data = json.loads(path.read_text())
    if not isinstance(data.get("items"), dict) or not isinstance(
        data.get("clock"), int
    ):
        raise ValueError("Invalid lab index")
    return data


def _save(home, data):
    library.atomic(
        home / "index.json", json.dumps(data, ensure_ascii=False, indent=2).encode()
    )


def _files(folder):
    result = []
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            continue
        if not path.is_file() or not path.resolve().is_relative_to(folder.resolve()):
            continue
        rel = path.relative_to(folder)
        if rel.as_posix() in ("SKILL.md", "evals.json") or (
            rel.parts[0] in ("scripts", "tests", "references", "evals", "examples")
            and path.suffix.lower() in ALLOWED
        ):
            if path.stat().st_size > 2_000_000:
                raise ValueError("Oversized text file")
            raw = path.read_bytes()
            if len(raw) > 2_000_000 or b"\0" in raw:
                raise ValueError("Invalid text file")
            raw.decode("utf-8")
            result.append((rel.as_posix(), raw))
    return result


def version_id(files):
    h = hashlib.sha256()
    for name, raw in files:
        h.update(len(name.encode()).to_bytes(8, "big"))
        h.update(name.encode())
        h.update(len(raw).to_bytes(8, "big"))
        h.update(raw)
    return h.hexdigest()


def scan():
    home = _home()
    with (home / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _load(home)
        added, changed, active, skipped = [], [], {}, []
        for folder in sorted(library.ROOT.iterdir()):
            try:
                if (
                    folder.is_symlink()
                    or not folder.is_dir()
                    or not library.NAME.fullmatch(folder.name)
                    or len(folder.name) > 64
                ):
                    continue
                skill = folder / "SKILL.md"
                if (
                    skill.is_symlink()
                    or not skill.is_file()
                    or library.metadata(skill)["name"] != folder.name
                ):
                    raise ValueError("Missing or invalid skill")
                files = _files(folder)
                version = version_id(files)
                cases = json.loads(dict(files).get("evals.json", b"[]"))
                if not isinstance(cases, list):
                    raise ValueError("Invalid evals.json")
                name = folder.name
                target = home / "versions" / name / version
                if target.resolve() != target or any(
                    (target / n).is_symlink()
                    for n in ["baseline.md", "draft.md", "events.jsonl"]
                ):
                    raise ValueError("Unsafe lab path")
                old = data["items"].get(name)
                if old is not None and not isinstance(old, dict):
                    continue
                if old is None or old.get("version") != version:
                    (added if old is None else changed).append(name)
                    target = home / "versions" / name / version
                    target.mkdir(parents=True, exist_ok=True, mode=0o700)
                    raw = dict(files)["SKILL.md"]
                    for filename in (
                        ("baseline.md",)
                        if name == "skill-evolver"
                        else ("baseline.md", "draft.md")
                    ):
                        if not (target / filename).exists():
                            library.atomic(target / filename, raw)
                    data["clock"] += 1
                    old = {
                        "version": version,
                        "state": "pending",
                        "order": data["clock"],
                    }
                    data["items"][name] = old
                old["draft"] = (
                    str((home / "versions" / name / version / "draft.md").resolve())
                    if name != "skill-evolver"
                    else None
                )
                old["tests"] = sum(1 for p, _ in files if p.startswith("tests/test_"))
                old["cases"] = len(cases)
                if name == "skill-evolver":
                    old["state"] = "protected"
                active[name] = old
            except (OSError, ValueError, UnicodeError, KeyError, TypeError):
                skipped.append(folder.name)
                continue
        queue = sorted(
            (
                n
                for n, item in active.items()
                if item.get("state") == "pending" and n != "skill-evolver"
            ),
            key=lambda n: (active[n].get("order", 0), n),
        )
        _save(home, data)
        rotation = sorted(
            (
                n
                for n in active
                if n != "skill-evolver"
                and active[n].get("last_review") != date.today().isoformat()
            ),
            key=lambda n: (active[n]["state"] != "pending", active[n]["order"], n),
        )
        return {
            "total": len(active),
            "added": added,
            "changed": changed,
            "queue": queue,
            "rotation": rotation,
            "skipped": skipped,
            "items": active,
        }


def finish(name, version, status):
    if status not in STATUSES or not library.NAME.fullmatch(name):
        raise ValueError("Invalid name or status")
    # Re-scan before taking the write lock, so a changed source cannot be accepted.
    current = scan()
    if (
        name not in current["items"]
        or current["items"][name]["version"] != version
        or name == "skill-evolver"
    ):
        raise ValueError("Stale or protected version")
    home = _home()
    with (home / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _load(home)
        item = data["items"].get(name, {})
        if (
            item.get("version") != version
            or (library.ROOT / name).is_symlink()
            or version_id(_files(library.ROOT / name)) != version
        ):
            raise ValueError("Stale version")
        data["clock"] += 1
        item.update(
            state=status, order=data["clock"], last_review=date.today().isoformat()
        )
        history = home / "versions" / name / version / "events.jsonl"
        if history.is_symlink() or history.resolve() != history:
            raise ValueError("Unsafe lab history")
        with history.open("a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    {
                        "date": item["last_review"],
                        "status": status,
                        "order": data["clock"],
                    }
                )
                + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())
        _save(home, data)
        return item


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("scan")
    p = sub.add_parser("finish")
    p.add_argument("name")
    p.add_argument("version")
    p.add_argument("status", choices=sorted(STATUSES))
    args = parser.parse_args()
    print(
        json.dumps(
            scan()
            if args.command == "scan"
            else finish(args.name, args.version, args.status),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
