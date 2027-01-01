"""Present a local, static repository map."""

import json
from pathlib import Path
from typing import Annotated

import typer

from akuma.intelligence.understand import understand as inspect_repo


def markdown(report):
    lines = [
        "# AKUMA repository map",
        "",
        f"{report['indexed']} indexed files · {len(report['test_files'])} test files · static analysis only",
        "",
    ]

    def section(title, values):
        lines.extend([f"## {title}", ""])
        lines.extend(f"    {v}" for v in values or ["None detected"])
        lines.append("")

    section("Source files", [f"{k}  {v}" for k, v in report["languages"].items()])
    section("Framework and test signals", report["frameworks"])
    section("Package managers", report["package_managers"])
    section("Workspace members", report["workspace_members"])
    section("Manifest roots", report["manifest_roots"])
    section("Package boundaries", report["packages"])
    section(
        "Dependency → consumers",
        [f"{k} → {', '.join(v)}" for k, v in report["consumers"].items()],
    )
    if report["changed"]:
        section("Changed files", report["changed"])
        section("Affected packages", report["affected"])
        section("Linked tests", report["linked_tests"])
        lines.extend(["Recommended scope — " + report["recommendation"], ""])
    section(
        "Possible routes",
        [
            f"{r['method']} {r['path']}  {r['file']}:{r['line']}"
            for r in report["endpoints"]
        ],
    )
    section("Test files", report["test_files"])
    if report["warnings"]:
        section("Limitations", report["warnings"])
    return "\n".join(lines).rstrip()


def understand(
    repo: Path = Path("."),
    changed: Annotated[
        list[str] | None,
        typer.Option(
            "--changed", "-c", help="Relative file, repeat for multiple edits."
        ),
    ] = None,
    json_output: bool = typer.Option(
        False, "--json", help="Use structured JSON instead of Markdown."
    ),
    out: Annotated[
        Path | None, typer.Option(help="Write to a new file without overwriting.")
    ] = None,
):
    """Map packages, tests and route candidates without running project code."""
    try:
        report = inspect_repo(repo, changed or [])
        text = (
            json.dumps(report, indent=2, sort_keys=True)
            if json_output
            else markdown(report)
        )
        if out:
            with out.open("x", encoding="utf8") as stream:
                stream.write(text + "\n")
        else:
            typer.echo(text)
    except FileExistsError:
        typer.echo("Output exists. Choose a new filename.", err=True)
        raise typer.Exit(2) from None
    except (OSError, ValueError, RuntimeError, OverflowError):
        typer.echo(
            "Cannot build map. Check paths, permissions and scan limits.", err=True
        )
        raise typer.Exit(2) from None
