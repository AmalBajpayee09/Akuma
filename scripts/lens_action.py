"""Read GitHub patches from the event repository without checking out the subject."""

import json
import os
import re
import runpy
import subprocess
from pathlib import Path

lens = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "src/akuma/lab/lens.py")
)


def get(path):
    return json.loads(
        subprocess.check_output(["gh", "api", "--method", "GET", path], timeout=30)
    )


def report(event, data, repo, read=get):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo) or repo.split("/")[
        1
    ] in (".", ".."):
        raise ValueError("Invalid repository")
    if event == "pull_request":
        pr = data["pull_request"]
        number = data["number"]
        if type(number) is not int or number < 1:
            raise ValueError("Invalid pull request")
        target = f"repos/{repo}/pulls/{number}"
        files = read(target + "/files?per_page=100")
        current = read(target)
        if any(current[key]["sha"] != pr[key]["sha"] for key in ("head", "base")):
            raise ValueError("Revision changed. Re-run on the latest PR event.")
        limited = current["changed_files"] > len(files)
        source = f"PR #{number}"
        sha = pr["head"]["sha"]
    elif event == "push" and not data.get("deleted"):
        sha = data["after"]
        if not re.fullmatch("[a-f0-9]{40}", sha):
            raise ValueError("Invalid push revision")
        commit = read(f"repos/{repo}/commits/{sha}?per_page=100")
        if commit["sha"] != sha:
            raise ValueError("Commit mismatch")
        files = commit["files"]
        limited = len(files) >= 100
        source = "Tip commit only"
    else:
        raise ValueError("Expected pull_request or non-deletion push")
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid revision")
    result = lens["analyze"](files[:100])
    result["limited"] |= limited
    summary = (
        lens["markdown"](result) + f"\n\n{source} · `{sha[:12]}` · up to 100 files\n"
    )
    return summary, len(result["findings"]), result["limited"]


def main():
    env = os.environ
    data = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    summary, count, limited = report(
        env["GITHUB_EVENT_NAME"], data, env["GITHUB_REPOSITORY"]
    )
    with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as file:
        file.write(summary)
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf8") as file:
        file.write(f"findings={count}\nlimited={str(limited).lower()}\n")
    print(f"Diff Lens reported {count} comparison changes. See the job summary.")


if __name__ == "__main__":
    main()
