"""Measure the public review path on simulated pages and live historical PRs."""

from lens_action import report, get
from time import perf_counter
import sys

sha = "a" * 40
pr = {"head": {"sha": sha}, "base": {"sha": "b" * 40}}
for n in (1, 3000):

    def read(path):
        if "files?" not in path:
            return dict(pr, changed_files=n)
        page = int(path.split("&page=")[1]) if "&page=" in path else 1
        return [
            {
                "filename": f"pkg{i}/file.py",
                "patch": "@@ -1 +1 @@\n-return x > 1\n+return x >= 1"
                if i == n
                else "@@ -1 +1 @@\n-x\n+y",
            }
            for i in range(page * 100 - 99, min(n, page * 100) + 1)
        ]

    start = perf_counter()
    msg, count, limited = report(
        "pull_request", {"number": 1, "pull_request": pr}, "sample/repo", read
    )
    assert count == 1 and not limited and f"pkg{n}/file.py" in msg
    print(
        n,
        "synthetic files, final witness found in",
        round((perf_counter() - start) * 1000, 2),
        "ms",
    )

if "--live" in sys.argv:
    for repo, number, x in [
        ("microsoft/vscode", 246604, 0),
        ("kubernetes/kubernetes", 35274, 2),
    ]:
        data = get(f"repos/{repo}/pulls/{number}")
        summary, count, limited = report(
            "pull_request", {"number": number, "pull_request": data}, repo
        )
        print(repo, summary)
        assert count and f"`i = {x}`" in summary
