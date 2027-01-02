"""Read-only project discovery and local tool diagnostics."""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

import typer

from akuma.intelligence.check import build_plan


def suggestions(plan):
    for p in plan["python"]:
        for cmd in p["commands"]:
            yield p["root"], cmd, ["Python", *p["frameworks"], *p["managers"]]
    for p in plan["javascript"]:
        signals = ["JS/TS", *p["frameworks"], *p["managers"], *p["runners"]]
        if p["test_script"] and len(p["managers"]) == 1:
            yield p["package"], p["managers"][0] + " run test", signals
        else:
            for runner in p["runners"]:
                yield (
                    p["package"],
                    {
                        "node:test": "node --test",
                        "jest": "jest",
                        "vitest": "vitest run",
                    }[runner],
                    signals,
                )
            if p["test_script"] and not p["runners"]:
                yield p["package"], None, signals
    for p in plan["projects"]:
        for cmd in p["commands"]:
            yield p["root"], cmd, p["languages"] + p["build"] + p["signals"]


def node_version(root):
    binary = shutil.which("node")
    if not binary or not Path(binary).is_absolute():
        return None
    path = Path(binary).resolve()
    if (
        path.is_relative_to(root)
        or path.parent == Path.cwd()
        or (os.name == "nt" and path.suffix.lower() != ".exe")
    ):
        return None
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in ("SYSTEMROOT", "WINDIR", "PATH")
    }
    try:
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [str(path), "--version"],
                cwd=work,
                env=env,
                timeout=3,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        value = result.stdout.decode("ascii").strip()
        return value if re.fullmatch(r"v\d+\.\d+\.\d+", value) else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def missing(root, folder, cmd, signals):
    if not cmd:
        return ["choose a package manager"]
    tool = cmd.split()[0]
    issues = []
    if tool == "python":
        for dep in ("pytest", "django", "fastapi", "flask"):
            if (
                dep in [s.lower() for s in signals]
                or dep in cmd
                or (dep == "django" and "manage.py" in cmd)
            ):
                try:
                    metadata.version(dep)
                except metadata.PackageNotFoundError:
                    issues.append(dep + " missing from AKUMA Python")
    elif tool in ("jest", "vitest"):
        if not shutil.which(tool):
            path = (root / folder).resolve()
            if not path.is_relative_to(root) or not any(
                (p / "node_modules" / tool / "package.json").is_file()
                for p in (path, *path.parents)
                if p.is_relative_to(root)
            ):
                issues.append(tool + " not found locally or on PATH")
            else:
                issues.append("use local runner via your package manager")
    elif not shutil.which(tool):
        issues.append(tool + " missing from PATH")
    if tool in ("npm", "pnpm", "yarn", "jest", "vitest") and not shutil.which("node"):
        issues.append("node missing from PATH")
    return issues


def show(repo, as_json, diagnose=False, versions=False):
    try:
        root = repo.resolve(strict=True)
        plan = build_plan(root, [], [])
        rows = []
        for folder, cmd, signals in suggestions(plan):
            row = {"root": folder, "command": cmd, "signals": signals}
            if diagnose:
                row["issues"] = missing(root, folder, cmd, signals)
            rows.append(row)
        result = {
            "executed": False,
            "suggestions": rows,
            **{
                k: plan[k]
                for k in ("python", "javascript", "projects", "project_warnings")
            },
        }
        if diagnose:
            result["python_version"] = platform.python_version()
            result["active_venv"] = sys.prefix != sys.base_prefix
            result["project_venv"] = any(
                (root / name / "pyvenv.cfg").is_file() for name in (".venv", "venv")
            )
            result["status"] = (
                "review"
                if not rows
                or any(r["issues"] for r in rows)
                or plan["project_warnings"]
                else "tools_found"
            )
            if versions:
                result["node_version"] = node_version(root)
    except (OSError, ValueError, RuntimeError, KeyError, OverflowError):
        typer.echo(
            '{"status":"blocked","executed":false}'
            if as_json
            else "Cannot scan project. Check path and scan limits."
        )
        raise typer.Exit(2)
    if as_json:
        typer.echo(json.dumps(result, sort_keys=True))
        return
    typer.echo("AKUMA | No tests executed")
    if diagnose:
        typer.echo(
            f"Python {result['python_version']} | active venv {result['active_venv']} | project venv {result['project_venv']} | {result['status']}"
        )
        if versions:
            typer.echo("Node " + (result["node_version"] or "version unavailable"))
    for warning in plan["project_warnings"]:
        typer.echo(warning)
    if not rows:
        typer.echo("No test command detected. Inspect --json for project signals.")
    for row in rows:
        typer.echo(
            f"{row['root']} | {', '.join(row['signals'])} | {row['command'] or 'manager unresolved'}"
        )
        for issue in row.get("issues", []):
            typer.echo("  Review: " + issue)


def detect(repo: Path = Path("."), json_output: bool = typer.Option(False, "--json")):
    """Suggest test commands without running project code."""
    show(repo, json_output)
