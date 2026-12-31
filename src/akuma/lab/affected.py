"""Run a quick module check and optionally audit it against a full snapshot."""

from pathlib import Path

from akuma.intelligence import native
from akuma.intelligence.graph import analyze
from akuma.lab import engine, languages, poly


def trial(files, language, image, targets):
    if language == "python":
        return engine.trial(files, image, targets=targets)
    result = languages.check(files, language, image, targets=targets)
    first = result["runs"][0]
    result.update(
        cases=first.get("cases", {}),
        passed=first.get("passed", 0),
        reason=first.get("reason"),
    )
    if not result["cases"] or result["verdict"] == "INCONCLUSIVE":
        result["reason"] = (
            result["reason"] or "Unstable runs or incomplete case identities"
        )
        if result["verdict"] != "FAIL":
            result["verdict"] = "INCONCLUSIVE"
    return result


def outcome(result):
    return {
        "verdict": result["verdict"],
        "passed": result.get("passed", 0),
        "failures": sorted(k for k, v in result["cases"].items() if v == "fail"),
        "runs": result["runs"],
        "reason": result.get("reason"),
    }


def review(
    root: Path,
    changed,
    run=False,
    compare=False,
    expected=None,
    *,
    files=None,
    package_scope=False,
    language="python",
):
    if files is None:
        files = poly.read(root, language)
    snapshot = engine.fingerprint(files)
    if expected and expected != snapshot:
        raise ValueError("snapshot changed")
    report = {
        "feature": "affected",
        "snapshot": snapshot,
        "verdict": "PLAN",
        "language": language,
        **(
            analyze(files, changed, package_scope=package_scope)
            if language == "python"
            else native.analyze(files, changed, language, package_scope=package_scope)
        ),
    }
    if not (run or compare):
        return report
    image = poly.image_for(language)
    targets = report["selection"]
    quick = trial(files, language, image, targets)
    report.update(image=image, quick=outcome(quick), verdict=quick["verdict"])
    if compare:
        full = trial(files, language, image, []) if targets else quick
        if language != "python" and any(
            not r["cases"] or r["verdict"] == "INCONCLUSIVE" for r in (quick, full)
        ):
            report.update(
                full=outcome(full),
                missed=None,
                drift=None,
                verdict="FAIL"
                if "FAIL" in (quick["verdict"], full["verdict"])
                else "INCONCLUSIVE",
            )
            return report
        missed = sorted(
            set(outcome(full)["failures"]) - set(report["quick"]["failures"])
        )
        drift = sorted(
            k for k, v in quick["cases"].items() if full["cases"].get(k) != v
        )
        report.update(full=outcome(full), missed=missed, drift=drift)
        if "FAIL" in (quick["verdict"], full["verdict"]):
            report["verdict"] = "FAIL"
        elif drift or "INCONCLUSIVE" in (full["verdict"], quick["verdict"]):
            report["verdict"] = "INCONCLUSIVE"
    return report
