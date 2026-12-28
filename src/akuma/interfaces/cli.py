import json
import platform
import shutil
from pathlib import Path

import typer

from akuma.core.models import Budget
from akuma.intelligence.scan import baseline, inventory

app = typer.Typer(pretty_exceptions_enable=False, no_args_is_help=True)


@app.command()
def doctor():
    typer.echo(
        json.dumps(
            {
                "python": platform.python_version(),
                **{
                    name: bool(shutil.which(name))
                    for name in ("git", "docker", "node", "npm", "ollama")
                },
            }
        )
    )


@app.command()
def init(repo: Path = Path(".")):
    try:
        with (repo / "akuma.json").open("x") as f:
            f.write(Budget().model_dump_json(indent=2))
    except OSError:
        raise typer.BadParameter(
            "Cannot create akuma.json without overwriting an existing path"
        )


@app.command()
def scan(
    repo: Path = Path("."),
    json_output: bool = typer.Option(False, "--json"),
    trusted_local: bool = False,
):
    try:
        result = inventory(repo)
        if trusted_local:
            result["commit"], result["dirty"] = baseline(repo.resolve())
    except (OSError, ValueError):
        raise typer.BadParameter("Invalid or oversized project")
    typer.echo(json.dumps(result, indent=None if json_output else 2))


def dispatch(repo, trusted_local, docker, suite, mode, goal):
    from akuma.core.service import run_project

    try:
        run = run_project(repo, trusted_local, docker, suite, mode, goal)
    except (OSError, ValueError):
        raise typer.BadParameter("Check path, options and budget configuration")
    typer.echo(run.model_dump_json())
    raise typer.Exit({"PASSED": 0, "FAILED": 1, "CANCELLED": 130}.get(run.status, 3))


@app.command()
def test(
    repo: Path = Path("."),
    suite: str = "unit",
    trusted_local: bool = False,
    docker: bool = False,
):
    dispatch(repo, trusted_local, docker, suite, "analyze", "")


@app.command()
def run(
    repo: Path = Path("."),
    goal: str = "",
    mode: str = "analyze",
    trusted_local: bool = False,
    docker: bool = False,
):
    dispatch(repo, trusted_local, docker, "all", mode, goal)


@app.command()
def report(run_id: str = typer.Option(...), format: str = "json"):
    from akuma.evidence.store import Store, render

    try:
        typer.echo(render(Store().get(run_id), format))
    except (ValueError, OSError):
        raise typer.BadParameter("Unknown run, invalid format or damaged evidence")
