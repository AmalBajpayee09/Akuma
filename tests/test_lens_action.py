import runpy
from pathlib import Path

import pytest

report = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "lens_action.py"))[
    "report"
]
REPO = "owner/sample"
SHA = "f" * 40
PR = {"head": {"sha": SHA}, "base": {"sha": "a" * 40}}
FILES = [
    {
        "filename": "app.go",
        "patch": "@@ -2 +2 @@\n-for i := 0; i < 2; i++ {\n+for i := 0; i < 3; i++ {",
    }
]


def test_pr_summary():
    calls = []

    def read(path):
        calls.append(path)
        return FILES if "files?" in path else dict(PR, changed_files=101)

    data = {"number": 12, "pull_request": PR}
    msg, count, partial = report("pull_request", data, REPO, read)
    assert partial and count == 1 and "i = 2" in msg and "PR #12" in msg
    assert calls == [
        "repos/owner/sample/pulls/12/files?per_page=100",
        "repos/owner/sample/pulls/12",
    ]
    for side in ("head", "base"):
        changed = {**PR, side: {"sha": "1" * 40}}
        with pytest.raises(ValueError, match="Revision changed"):
            report("pull_request", dict(data, pull_request=changed), REPO, read)


def test_push_summary():
    def read(path):
        assert path == f"repos/{REPO}/commits/{SHA}?per_page=100"
        return {"sha": SHA, "files": FILES}

    msg, count, partial = report("push", {"after": SHA}, REPO, read)
    assert not partial and count == 1 and "Tip commit only" in msg
    for event, data in [
        ("push", {"deleted": True}),
        ("pull_request_target", {}),
        ("push", {"after": "bad"}),
    ]:
        with pytest.raises(ValueError):
            report(event, data, REPO, read)


def test_large_pr_and_stale_pages():
    calls = []

    def read(path):
        calls.append(path)
        if "page=2" in path:
            return FILES + [{"filename": "src/test_api.py"}]
        if "files?" in path:
            return [
                {"filename": f"pkg{i}/app.py", "patch": " " * 6000} for i in range(100)
            ]
        return dict(PR, changed_files=102)

    event = {"number": 1, "pull_request": PR}
    msg, count, partial = report("pull_request", event, REPO, read)
    assert partial and count == 1 and "101/102" in msg and "paths changed 1" in msg
    assert len(calls) == 4
    calls.clear()
    with pytest.raises(ValueError, match="Revision changed"):
        report(
            "pull_request",
            event,
            REPO,
            lambda path: read(path) if len(calls) < 3 else {"head": {"sha": "bad"}},
        )
