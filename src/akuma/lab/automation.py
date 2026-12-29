"""Opt-in checks. No remote repository writes, credentials or background daemon."""

import hashlib
import json
import os
import time
from pathlib import Path

import typer

from akuma.lab import mono

WORKFLOW = """name: AKUMA review
on:
  push:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: akuma-${{ github.ref }}
  cancel-in-progress: true
jobs:
  review:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
        with:
          repository: AmalBajpayee09/Akuma
          ref: c48d1e52fb922a797d23257a4501d26715b7bec2
          path: tool
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Prepare the pinned runner
        run: |
          python -m pip install ./tool
          docker build -t akuma-runner:local tool/containers
          docker build -f tool/containers/languages.Dockerfile -t akuma-languages:local tool/containers
      - uses: actions/checkout@v4
        with:
          path: subject
          persist-credentials: false
      - name: Run all detected test modules in offline containers
        run: akuma monorepo subject --out results.json > /dev/null
      - name: Report module totals
        if: always()
        shell: python
        run: |
          import json, os, pathlib
          report = pathlib.Path("results.json")
          if report.exists():
              data = json.loads(report.read_text())
              with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
                  print("## AKUMA ·",data["verdict"],file=summary)
                  print("Modules checked",len(data["modules"]),file=summary)
                  print("Unsupported paths",data["unsupported_count"],file=summary)
                  for n,row in enumerate(data["modules"],1):
                      print("-",n,row["language"],row["verdict"],"· tests passed",row.get("passed",0),file=summary)
"""


def install_checks(repo: Path):
    """Create a GitHub workflow locally. Review and commit it to enable push and PR checks."""
    try:
        base = repo.resolve(strict=True)
        if not base.is_dir() or base in (Path.home(), base.parent):
            raise ValueError
        for part in (".github", "workflows"):
            base = base / part
            if base.is_symlink():
                raise ValueError
            base.mkdir(exist_ok=True)
        target = base / "akuma.yml"
        with target.open("x", encoding="utf8", newline="\n") as f:
            f.write(WORKFLOW)
        typer.echo("Created .github/workflows/akuma.yml. Review and commit to enable.")
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(
            "Check checkout, permissions and existing workflow. No overwrite."
        ) from exc


def state(root):
    h = hashlib.sha256()
    count = 0
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in mono.IGNORE
            and not d.startswith(".")
            and not (Path(base) / d).is_symlink()
        )
        for n in sorted(names):
            p = Path(base) / n
            if n.startswith(".") or p.is_symlink() or not p.is_file():
                continue
            if p.suffix not in {
                ".py",
                ".go",
                ".js",
                ".cjs",
                ".mjs",
                ".ts",
                ".cts",
                ".mts",
                ".java",
            } and n not in {
                "pytest.ini",
                "pyproject.toml",
                "go.mod",
                "package.json",
                "pom.xml",
                "build.gradle",
                "build.gradle.kts",
            }:
                continue
            count += 1
            if count > 200000:
                raise ValueError("watch limit")
            st = p.stat()
            h.update(
                json.dumps(
                    [p.relative_to(root).as_posix(), st.st_mtime_ns, st.st_size]
                ).encode()
            )
    return h.digest()


def updates(root, interval):
    done = None
    pending = None
    while True:
        try:
            latest = state(root)
            if latest == pending and done != latest:
                done = latest
                yield latest
            pending = latest
        except FileNotFoundError:
            pending = None
        time.sleep(interval)


def watch(repo: Path, interval: float = typer.Option(1.0, min=0.5, max=60)):
    """Recheck after two stable polls. Ctrl+C stops the local watcher."""
    root = repo.resolve(strict=True)
    if not root.is_dir() or root in (Path.home(), root.parent):
        raise typer.BadParameter("Select a project.")
    typer.echo("Watching saved source files. Ctrl+C stops.")
    for revision in updates(root, interval):
        try:
            result = mono.verify(root)
            typer.echo(
                json.dumps(
                    {
                        "state": revision.hex()[:12],
                        "verdict": result["verdict"],
                        "modules": [
                            [m["path"], m["verdict"]] for m in result["modules"]
                        ],
                    }
                )
            )
        except (OSError, ValueError, RuntimeError) as exc:
            typer.echo("Incomplete run. " + type(exc).__name__, err=True)
