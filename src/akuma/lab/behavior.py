"""Describe observed test transitions without inferring untested behavior."""

TRANSITIONS = {
    ("pass", "fail"): "regressed",
    ("fail", "pass"): "fixed",
    ("fail", "fail"): "still_failing",
    ("pass", "pass"): "still_passing",
}
STATES = (*TRANSITIONS.values(), "unverified")


def build(before, candidates, points=None):
    """Each row represents one observed case, each column one candidate."""
    points = points or {}
    ids = set(points) | set(before.get("cases", {}))
    for run in candidates.values():
        ids.update(run.get("cases", {}))

    def observed(run, case):
        status = run.get("cases", {}).get(case)
        if run.get("verdict") in {"PASS", "FAIL", "REGRESSION"} and status in {
            "pass",
            "fail",
        }:
            return status
        return "unknown"

    rows = []
    counts = {label: dict.fromkeys(STATES, 0) for label in candidates}
    for case in sorted(ids):
        initial = observed(before, case)
        changes = {}
        for label, run in candidates.items():
            after = observed(run, case)
            state = TRANSITIONS.get((initial, after), "unverified")
            counts[label][state] += 1
            changes[label] = {"after": after, "state": state}
        rows.append(
            {
                "case": case,
                "before": initial,
                "changes": changes,
                "probe": points.get(case),
            }
        )

    def priority(row):
        return min(STATES.index(cell["state"]) for cell in row["changes"].values())

    rows.sort(key=priority)
    return {"counts": counts, "rows": rows, "total": len(rows)}
