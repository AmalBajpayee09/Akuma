"""CLI contract for the offline quality gate."""

import json
from pathlib import Path
from typing import Annotated
from xml.etree.ElementTree import ParseError

import typer

from akuma.intelligence.gate import evaluate, markdown


def gate(
    repo: Path = Path("."),
    report: Annotated[
        list[str] | None,
        typer.Option("--report", help="Repeat TOOL:FILE as for akuma check."),
    ] = None,
    changed: Annotated[
        list[str] | None,
        typer.Option("--changed", help="Changed Python file. Repeatable."),
    ] = None,
    coverage: str | None = typer.Option(
        None, help="Repository-relative coverage.py JSON."
    ),
    min_coverage: int | None = typer.Option(None, min=0, max=100),
    max_warnings: int | None = typer.Option(None, min=0),
    diff: str | None = typer.Option(
        None, help="Repository-relative unified diff for Diff Lens."
    ),
    fail_on_change: bool = typer.Option(
        False, "--fail-on-change", help="Fail on detected integer comparison flips."
    ),
    json_output: bool = typer.Option(False, "--json"),
    out: Annotated[
        Path | None,
        typer.Option(help="Create a new report. Existing files are preserved."),
    ] = None,
):
    """Evaluate imported test evidence and optional local policy. No project execution."""
    try:
        result = evaluate(
            repo,
            report or [],
            changed or [],
            coverage,
            min_coverage,
            max_warnings,
            diff,
            fail_on_change,
        )
    except (ValueError, KeyError, OSError, RuntimeError, OverflowError, ParseError):
        result = {
            "schema_version": 1,
            "status": "blocked",
            "executed": False,
            "blocked": ["Check report paths, formats, counts and size limits"],
            "failed": [],
        }
    text = json.dumps(result, sort_keys=True) if json_output else markdown(result)
    if out is not None:
        try:
            with out.open("x", encoding="utf-8") as stream:
                stream.write(text + "\n")
        except OSError:
            typer.echo("Cannot create report. Choose a new writable file.", err=True)
            raise typer.Exit(2) from None
    typer.echo(text)
    raise typer.Exit({"met": 0, "failed": 1, "blocked": 2}[result["status"]])
