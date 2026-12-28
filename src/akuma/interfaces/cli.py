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
