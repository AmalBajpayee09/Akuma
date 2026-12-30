"""Compare submitted patches on identical tests, independent of agent identity."""

import re
from pathlib import Path

import typer

from akuma.core.models import digest
from akuma.lab import behavior, engine
from akuma.lab.patch import apply
from akuma.testing.adapters import clean


def score(run, tests, probes):
    cases = run.get("cases", {})
    if run["verdict"] == "INCONCLUSIVE" or cases.keys() != tests | probes:
        return None
    return {
        "tests": sum(cases[k] == "pass" for k in tests),
        "probes": sum(cases[k] == "pass" for k in probes),
    }


def card(report):
    lines = [
        "## AKUMA Agent Battle",
        "",
        f"**{report['outcome']}** · {report['repeats']} runs per tested snapshot",
        "",
        "| Entry | Existing tests | Rule checks | Result |",
        "| --- | ---: | ---: | --- |",
    ]
    for row in [report["baseline"], *report["candidates"]]:
        marks = row["score"]
        tests = f"{marks['tests']}/{report['tests']}" if marks else "—"
        checks = f"{marks['probes']}/{report['probes']}" if marks else "—"
        lines.append(f"| `{row['label']}` | {tests} | {checks} | {row['verdict']} |")
    lines.extend(
        [
            "",
            "Only passing patches qualify. Ties stand. Labels are supplied by the reviewer.",
            "Results cover one Python snapshot and one rule. No model was called.",
        ]
    )
    return "\n".join(lines) + "\n"


def compare(base, entries, rule, repeats=2):
    if not rule or not 2 <= len(entries) <= 8 or not 2 <= repeats <= 5:
        raise ValueError("Provide a rule and two to eight patches.")
    labels = [label.casefold() for label, _ in entries]
    if len(set(labels)) != len(labels) or "baseline" in labels:
        raise ValueError("Choose distinct labels other than Baseline.")
    _, points = rule.generate(base)
    patches = {}
    rows = []
    for label, raw in entries:
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}", label) or clean(label) != label:
            raise ValueError("Use short labels without spaces.")
        row = {"label": label, "score": None}
        rows.append(row)
        try:
            patches[label] = apply(base, raw)
            row["patch_digest"] = digest(raw)
        except ValueError:
            row.update(
                verdict="REJECTED",
                reason="Invalid diff, no change, protected file or context mismatch.",
            )
    return evaluate(base, patches, rows, rule, repeats, points)


def evaluate(base, patches, rows, rule, repeats, points):
    """Evaluate already scoped snapshots against a single frozen baseline."""
    probes = set(points)
    image = engine.image_id()
    before = engine.trial(base, image, rule, repeats)
    tests = set(before["cases"]) - probes
    before.update(label="Baseline", score=score(before, tests, probes))
    for row in rows:
        label = row["label"]
        if label not in patches:
            continue
        if before["score"] is None:
            row.update(
                verdict="INCONCLUSIVE", reason="Baseline did not complete consistently."
            )
            continue
        files = patches[label]
        run = engine.trial(files, image, rule, repeats)
        row.update(run)
        row.update(engine.compare(before, run))
        row["score"] = score(run, tests, probes)
        row["files_changed"] = sum(base[k] != v for k, v in files.items())
        if row["score"] is None:
            row["verdict"] = "INCONCLUSIVE"
            row.setdefault("reason", "The collected test IDs changed.")
    passed = [r["label"] for r in rows if r["verdict"] == "PASS"]
    complete = sum(r["score"] is not None for r in rows)
    outcome = (
        "INCONCLUSIVE"
        if complete < 2
        else "NO PASS"
        if not passed
        else "TIE"
        if len(passed) > 1
        else "WINNER"
    )
    report = {
        "feature": "battle",
        "behavior": behavior.build(before, {r["label"]: r for r in rows}, points),
        "outcome": outcome,
        "image": image,
        "repeats": repeats,
        "tests": len(tests),
        "probes": len(probes),
        "baseline": before,
        "rule_digest": digest(rule.model_dump_json().encode()),
        "candidates": rows,
        "winners": passed if complete >= 2 else [],
    }
    report["markdown"] = card(report)
    return report


def battle(
    base: Path,
    candidate: list[str] = typer.Option(..., "--candidate", "-c"),  # noqa: B008
    rules: Path = typer.Option(...),  # noqa: B008
    out: Path | None = None,
    repeats: int = typer.Option(2, min=2, max=5),
):
    """Compare 2–8 NAME=patch.diff submissions. Print Markdown and optionally save JSON."""
    import json

    try:
        if not 2 <= len(candidate) <= 8 or (out and out.exists()):
            raise ValueError
        entries = []
        for arg in candidate:
            label, sep, value = arg.partition("=")
            if not sep or not Path(value).is_file():
                raise ValueError
            with Path(value).open("rb") as source:
                raw = source.read(128001)
            if len(raw) > 128000:
                raise ValueError
            entries.append((label, raw.replace(b"\r\n", b"\n")))
        report = compare(engine.read(base), entries, engine.load_rule(rules), repeats)
        if out:
            with out.open("x", encoding="utf8") as f:
                json.dump(report, f, indent=2)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        typer.echo(
            "Check Docker, base, rule, distinct candidate labels and new output path. "
            + type(exc).__name__,
            err=True,
        )
        raise typer.Exit(2) from None
    typer.echo(report["markdown"])
    if not report["winners"]:
        raise typer.Exit(1)
