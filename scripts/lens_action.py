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


def collect(page, files, budget):
    for item in page:
        name = item["filename"]
        entry = {"filename": name}
        patch = item.get("patch")
        if Path(name).suffix in lens["SOURCE"] and isinstance(patch, str):
            cost = len(patch.encode())
            if cost <= min(budget, lens["LIMIT"]):
                entry["patch"] = patch
                budget -= cost
        files.append(entry)
    return budget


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
        files = []
        budget = collect(read(target + "/files?per_page=100"), files, 20_000_000)
        current = read(target)
        if any(current[key]["sha"] != pr[key]["sha"] for key in ("head", "base")):
            raise ValueError("Revision changed. Re-run on the latest PR event.")
        total = current["changed_files"]
        for page in range(2, 31):
            if len(files) >= total or len(files) != (page - 1) * 100:
                break
            budget = collect(
                read(target + f"/files?per_page=100&page={page}"), files, budget
            )
        if len(files) > 100:
            latest = read(target)
            if any(latest[k]["sha"] != pr[k]["sha"] for k in ("head", "base")):
                raise ValueError("Revision changed. Re-run on the latest PR event.")
        limited = total != len(files) or len({f["filename"] for f in files}) != len(
            files
        )
        source = f"PR #{number}"
        sha = pr["head"]["sha"]
    elif event == "push" and not data.get("deleted"):
        sha = data["after"]
        if not re.fullmatch("[a-f0-9]{40}", sha):
            raise ValueError("Invalid push revision")
        commit = read(f"repos/{repo}/commits/{sha}?per_page=100")
        if commit["sha"] != sha:
            raise ValueError("Commit mismatch")
        files = []
        collect(commit["files"], files, 20_000_000)
        limited = len(files) >= 100
        source = "Tip commit only"
    else:
        raise ValueError("Expected pull_request or non-deletion push")
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid revision")
    # Budget per file so generated lockfiles cannot starve later modules.
    result = {"findings": [], "limited": False}
    tests = sources = scanned = 0
    modules = set()
    for item in files:
        name = item["filename"]
        modules.add(name.split("/")[0] if "/" in name else ".")
        if re.search(r"(^|[./_-])(tests?|specs?|__tests__)([./_-]|$)", name, re.I):
            tests += 1
        if Path(name).suffix not in lens["SOURCE"]:
            continue
        sources += 1
        patch = item.get("patch")
        if not patch:
            limited = True
            continue
        batch = lens["analyze"]([item])
        scanned += 1
        result["findings"].extend(batch["findings"])
        limited |= batch["limited"]
        if len(result["findings"]) > 50:
            limited = True
            del result["findings"][50:]
    result["limited"] |= limited
    summary = (
        lens["markdown"](result)
        + f"\n\n{source} · `{sha[:12]}` · {len(files)} files across {len(modules)} top-level groups\n"
        f"Supported source patches scanned {scanned}/{sources} · Test-like paths changed {tests}\n"
        + (
            "No test-like path changed. Check existing coverage for the inputs above.\n"
            if sources and not tests
            else ""
        )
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
