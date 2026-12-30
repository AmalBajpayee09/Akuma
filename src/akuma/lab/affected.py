"""Run a quick Python check and optionally audit it against a full snapshot."""

from pathlib import Path

from akuma.intelligence.graph import analyze
from akuma.lab import engine


def outcome(result):
    return {
        "verdict": result["verdict"],
        "passed": result.get("passed", 0),
        "failures": sorted(k for k, v in result["cases"].items() if v == "fail"),
        "runs": result["runs"],
        "reason": result.get("reason"),
    }


def review(root: Path, changed, run=False, compare=False, expected=None, *, files=None):
    if files is None:
        files = engine.read(root)
    snapshot = engine.fingerprint(files)
    if expected and expected != snapshot:
        raise ValueError("snapshot changed")
    report = {
        "feature": "affected",
        "snapshot": snapshot,
        "verdict": "PLAN",
        **analyze(files, changed),
    }
    if not (run or compare):
        return report
    image = engine.image_id()
    targets = report["selection"]
    quick = engine.trial(files, image, targets=targets)
    report.update(image=image, quick=outcome(quick), verdict=quick["verdict"])
    if compare:
        full = engine.trial(files, image) if targets else quick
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
