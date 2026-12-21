"""Local GEPA feedback search over approved workflow keywords, with a separate release set."""

import argparse
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile

import library

FLOW = library.ROOT / "bio-workflow"
sys.path.insert(0, str(FLOW / "scripts"))
from route import parse, route, SECTION, STAGES


def validate(cases):
    seen = set()
    requests = set()
    for item in cases:
        q = "".join(item["request"].casefold().split())
        if (
            not q
            or q in requests
            or item["id"] in seen
            or not isinstance(item["id"], str)
        ):
            raise ValueError("Empty or overlapping cases")
        if (
            not isinstance(item["expected"], list)
            or not set(item["expected"]) <= STAGES
        ):
            raise ValueError("Invalid stage")
        if item["split"] not in ("dev", "val", "holdout"):
            raise ValueError("Invalid split")
        seen.add(item["id"])
        requests.add(q)
    if any(not any(c["split"] == s for c in cases) for s in ("dev", "val", "holdout")):
        raise ValueError("Three disjoint splits required")


def score(rules, item):
    return route(item["request"], rules) == sorted(item["expected"])


def compare(old, new, cases):
    cases_out = []
    stats = {}
    for item in cases:
        split = item["split"]
        a, b = score(old, item), score(new, item)
        counts = stats.setdefault(split, dict(old=0, new=0, n=0))
        counts["old"] += int(a)
        counts["new"] += int(b)
        counts["n"] += 1
        cases_out.append(
            dict(
                id=item["id"],
                split="holdout" if split == "holdout" else "dev",
                old=a,
                new=b,
                evidence=json.dumps(
                    dict(
                        before=route(item["request"], old),
                        after=route(item["request"], new),
                        expected=item["expected"],
                    )
                ),
            )
        )
    return stats, cases_out


def refine(rules, terms, training):
    """Consider one phrase at a time. Reject cross-intent losses on training data."""
    correct = [score(rules, row) for row in training]
    for stage in sorted(terms):
        for term in sorted(terms[stage], key=lambda x: (-len(x), x)):
            if term in rules[stage]:
                continue
            evidence = [
                row
                for row in training
                if stage in row["expected"]
                and term.casefold() in row["request"].casefold()
            ]
            if not evidence or (len(term) < 3 and len(evidence) < 2):
                continue
            trial = dict(rules)
            trial[stage] = rules[stage] + [term]
            tested = [score(trial, row) for row in training]
            if sum(tested) > sum(correct) and all(
                not a or b for a, b in zip(correct, tested)
            ):
                rules, correct = trial, tested
    return rules


def run(cases_path, apply, state):
    from gepa.optimize_anything import (
        GEPAConfig,
        EngineConfig,
        ReflectionConfig,
        optimize_anything,
    )
    from importlib.metadata import version

    source = FLOW / "SKILL.md"
    baseline = library.digest(source)
    raw = source.read_text(encoding="utf-8")
    seed = parse(raw)
    terms = json.loads((FLOW / "references/terms.json").read_text(encoding="utf-8"))
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    validate(cases)
    train = [x for x in cases if x["split"] == "dev"]
    val = [x for x in cases if x["split"] == "val"]

    def evaluate(candidate, example):
        predicted = route(example["request"], json.loads(candidate["rules"]))
        missing = sorted(set(example["expected"]) - set(predicted))
        return float(predicted == sorted(example["expected"])), {
            "missing": missing,
            "query": example["request"],
        }

    def propose(candidate, reflective_dataset, components_to_update, **kwargs):
        rules = json.loads(candidate["rules"])
        if any(row["missing"] for row in reflective_dataset["rules"]):
            rules = refine(rules, terms, train)
        return {"rules": json.dumps(rules, ensure_ascii=False)}

    cfg = GEPAConfig(
        engine=EngineConfig(
            seed=42,
            max_candidate_proposals=3,
            max_metric_calls=10 * len(cases),
            parallel=False,
            use_cloudpickle=False,
            candidate_selection_strategy="current_best",
        ),
        reflection=ReflectionConfig(
            reflection_lm=None,
            custom_candidate_proposer=propose,
            reflection_minibatch_size=len(train),
        ),
    )
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        result = optimize_anything(
            seed_candidate={"rules": json.dumps(seed, ensure_ascii=False)},
            dataset=train,
            valset=val,
            evaluator=evaluate,
            config=cfg,
        )
    rules = json.loads(result.best_candidate["rules"])
    text = SECTION.sub(lambda _: json.dumps(rules, indent=2, ensure_ascii=False), raw)
    if parse(text) != rules:
        raise ValueError("Invalid candidate")
    stats, rows = compare(seed, rules, cases)
    record = dict(
        engine="gepa",
        version=version("gepa"),
        proposer="local-allowed-terms",
        metric_calls=result.total_metric_calls,
        scores=stats,
        status="no_change",
        baseline=baseline,
        case_digest=library.digest(cases_path),
        added={s: sorted(set(rules[s]) - set(seed[s])) for s in sorted(STAGES)},
        remaining=[c["id"] for c in rows if not c["new"]],
    )
    if rules == seed:
        return record
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="trial-", dir=state))
    candidate = run_dir / "candidate.md"
    candidate.write_text(text, encoding="utf-8")
    report = dict(
        skill="bio-workflow",
        before=baseline,
        after=library.digest(candidate),
        cases=rows,
    )
    path = run_dir / "comparison.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    record["trial"] = run_dir.name
    if stats["val"]["new"] <= stats["val"]["old"]:
        record["status"] = "rejected_validation"
        return record
    try:
        library.evaluate(report, baseline, report["after"])
    except ValueError as exc:
        record.update(status="rejected", reason=str(exc))
        return record
    record["status"] = "candidate"
    if apply:
        import subprocess

        check = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(library.__file__)),
                "promote",
                str(candidate),
                str(path),
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        record["status"] = json.loads(check.stdout)["status"]
        record["current"] = library.digest(source)
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    p.add_argument("--cases", type=Path, default=FLOW / "evals.json")
    args = p.parse_args()
    print(
        json.dumps(
            run(args.cases, args.apply, library.STATE / "trials"),
            ensure_ascii=False,
            indent=2,
        )
    )
