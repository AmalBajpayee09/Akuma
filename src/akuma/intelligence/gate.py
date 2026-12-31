"""Evaluate a local policy against imported observations without executing a project."""

import json
from collections import Counter
from pathlib import Path

from akuma.core.models import digest
from akuma.intelligence.check import build_plan, local, read, require
from akuma.lab import lens
from akuma.testing.adapters import clean


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def coverage(root, name):
    raw = read(local(root, name), 2_000_000)
    obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(obj, dict) and isinstance(obj.get("totals"), dict))
    totals = obj["totals"]
    covered, missing, total = (
        totals[key] for key in ("covered_lines", "missing_lines", "num_statements")
    )
    if (
        any(
            type(x) is not int or not 0 <= x <= 10**9 for x in (covered, missing, total)
        )
        or not total
        or covered + missing != total
    ):
        raise ValueError("inconsistent line counts")
    return {
        "covered": covered,
        "total": total,
        "missing": missing,
        "sha256": digest(raw),
        "provenance": "external",
        "freshness": "unknown",
    }


def boundaries(root, name):
    raw = read(local(root, name), lens.LIMIT)
    patch = raw.decode("utf-8-sig")
    hunks = sum(1 for _ in lens.hunks(patch))
    if not hunks or hunks != sum(line.startswith("@@") for line in patch.splitlines()):
        raise ValueError("no supported complete hunk")
    result = lens.analyze([{"patch": patch}])
    for row in result["findings"]:
        row["path"] = clean(row["path"])
        row["name"] = clean(row["name"])
        # Keep only the input and outcomes, without source expressions.
        del row["old"], row["new"]
    result["sha256"] = digest(raw)
    return result


def evaluate(
    repo: Path,
    reports,
    changed,
    coverage_file=None,
    min_coverage=None,
    max_warnings=None,
    diff=None,
    fail_on_change=False,
):
    root = repo.resolve(strict=True)
    plan = build_plan(root, changed, reports)
    counts = Counter()
    blocked, failed = [], []
    tests = 0
    lint = False
    for report in plan["reports"]:
        states = Counter(item["state"] for item in report["findings"])
        counts.update(states)
        if report["tool"] == "eslint":
            lint = True
        else:
            ran = states["passed"] + states["failure"] + states["error"]
            tests += ran
            if not ran:
                blocked.append(f"{report['tool']} has no executed cases")
    if not tests:
        blocked.append("Supply a test report containing at least one executed case")
    if counts["failure"] or counts["error"]:
        failed.append("Imported failures or errors")
    if max_warnings is not None:
        if not lint:
            blocked.append("Warning budget requires an ESLint report")
        elif counts["warning"] > max_warnings:
            failed.append("ESLint warning budget exceeded")
    lines = coverage(root, coverage_file) if coverage_file is not None else None
    if min_coverage is not None:
        if lines is None:
            blocked.append("Coverage threshold requires coverage.py JSON")
        elif 100 * lines["covered"] < min_coverage * lines["total"]:
            failed.append("Line coverage below threshold")
    changes = boundaries(root, diff) if diff is not None else None
    if fail_on_change:
        if not changes:
            blocked.append("Boundary policy requires a diff")
        elif changes["findings"]:
            failed.append("Changed integer comparison needs review")
    review = []
    if changes and changes["findings"]:
        review.append("Add regression tests at the changed comparison inputs")
    if plan["impact"] and plan["impact"]["scope"] == "full":
        review.append("Run the full Python suite before merging")
    if counts["skipped"]:
        review.append("Check skipped cases for missing regression coverage")
    if lines and lines["missing"]:
        review.append("Review uncovered lines in the coverage report")
    return {
        "review": review,
        "schema_version": 1,
        "executed": False,
        "status": "blocked" if blocked else "failed" if failed else "met",
        "blocked": blocked,
        "failed": failed,
        "counts": dict(counts),
        "policy": {
            "min_coverage": min_coverage,
            "max_warnings": max_warnings,
            "fail_on_change": fail_on_change,
        },
        "coverage": lines,
        "boundaries": changes,
        "check": plan,
    }


def markdown(result):
    lines = [
        f"# AKUMA quality gate — {result['status']}",
        "",
        "External evidence, freshness unknown. AKUMA ran no tests.",
        "",
    ]
    lines.extend(f"- Blocked — {x}" for x in result["blocked"])
    lines.extend(f"- Failed — {x}" for x in result["failed"])
    if "check" not in result:
        return "\n".join(lines)
    if result["review"]:
        lines.extend(["", "## Review before merging", ""])
        lines.extend(f"- {item}" for item in result["review"])
    plan = result["check"]
    lines.extend(["", "## Evidence", ""])
    for report in plan["reports"]:
        items = report["findings"]
        counts = Counter(item["state"] for item in items)
        summary = ", ".join(f"{n} {key}" for key, n in sorted(counts.items()))
        lines.append(f"- {report['tool']} — {summary or 'no findings'}")
    c = result["coverage"]
    if c:
        lines.append(
            f"- Line coverage — {c['covered']}/{c['total']} ({100 * c['covered'] / c['total']:.2f}%)"
        )
    else:
        lines.append("- Line coverage unavailable")

    # Render untrusted identifiers as indented code with escaped control characters.
    def literal(value):
        return json.dumps(value, ensure_ascii=True)[1:-1]

    policy = result["policy"]
    lines.extend(
        [
            "",
            "## Policy",
            "",
            "- Require executed cases and zero reported failures or errors.",
        ]
    )
    if policy["min_coverage"] is not None:
        lines.append(f"- Minimum line coverage — {policy['min_coverage']}%")
    if policy["max_warnings"] is not None:
        lines.append(f"- Maximum ESLint warnings — {policy['max_warnings']}")
    if policy["fail_on_change"]:
        lines.append("- Fail on detected integer comparison changes.")
    if impact := plan["impact"]:
        lines.extend(
            ["", "## Python impact", "", f"Recommended scope — {impact['scope']}", ""]
        )
        for key, label in (
            ("packages", "Affected packages"),
            ("selection", "Selected tests"),
            ("fallback", "Reason"),
        ):
            if impact[key]:
                lines.append(
                    "    " + label + " — " + ", ".join(map(literal, impact[key]))
                )
    if changes := result["boundaries"]:
        lines.extend(
            [
                "",
                "## Integer comparison changes",
                "",
                "Supported comparisons only. Review each input for intentional behavior changes.",
                "",
            ]
        )
        for row in changes["findings"]:
            lines.append(
                f"    {literal(row['path'])}:{row['line']}  {literal(row['name'])} = {row['input']}  {row['before']} -> {row['after']}"
            )
        if not changes["findings"]:
            lines.append("No supported boundary changes detected.")
        if changes["limited"]:
            lines.append("Partial results. Diff Lens reached its limit.")
    issues = [
        (r["tool"], item)
        for r in plan["reports"]
        for item in r["findings"]
        if item["state"] in ("warning", "failure", "error")
    ]
    if issues:
        lines.extend(["", "## Findings", ""])
        for tool, item in issues[:50]:
            location = (
                f"{literal(item['path'])}:{item['line'] or '?'} "
                if item["path"]
                else ""
            )
            lines.append(f"    {tool} {item['state']}  {location}{literal(item['id'])}")
        if len(issues) > 50:
            lines.extend(["", "Showing 50 findings. Use JSON for the full list."])
    return "\n".join(lines)
