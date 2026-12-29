import json
import subprocess
import tarfile
from pathlib import Path

import httpx
import typer
from akuma.interfaces.github import Problem
from akuma.lab import engine
from akuma.lab.judge import judge as evaluate, remote
from akuma.lab.patch import apply


def emit(operation, out):
    try:
        result = operation()
        raw = json.dumps(result, indent=2, ensure_ascii=True)
        if out:
            with out.open("x", encoding="utf8") as f:
                f.write(raw + "\n")
        typer.echo(raw)
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
        tarfile.TarError,
        httpx.HTTPError,
        subprocess.SubprocessError,
        Problem,
    ) as exc:
        typer.echo(
            "Cannot run. Check Docker, image, paths, contract, permissions and output name. "
            + type(exc).__name__,
            err=True,
        )
        raise typer.Exit(2)
    if "winners" in result:
        if not result["winners"]:
            raise typer.Exit(1)
    elif result["verdict"] not in ("PASS", "CHECKS_PASSED"):
        raise typer.Exit(1)


def arena(
    base: Path,
    candidate: list[str] = typer.Option(..., "--candidate", "-c"),
    rules: Path | None = None,
    out: Path | None = None,
    repeats: int = typer.Option(2, min=2, max=5),
):
    """Compare 2–8 NAME=directory or NAME=patch.diff entries against BASE."""

    def run():
        original = engine.read(base)
        entries = {}
        for arg in candidate:
            label, sep, value = arg.partition("=")
            if not sep or not value or label in entries:
                raise ValueError
            path = Path(value)
            if path.is_file() and path.stat().st_size <= 128000:
                entries[label] = apply(original, path.read_bytes())
            else:
                entries[label] = engine.read(path)
        return engine.arena(original, entries, engine.load_rule(rules), repeats)

    emit(run, out)


def counterexample(
    repo: Path, rules: Path = typer.Option(...), out: Path | None = None
):
    """Generate a finite test sweep. Report the smallest observed failing input."""
    emit(lambda: engine.counterexample(engine.read(repo), engine.load_rule(rules)), out)


def judge(
    base: Path | None = None,
    head: Path | None = None,
    pr: str | None = None,
    include: list[str] = typer.Option(None),
    rules: Path | None = None,
    out: Path | None = None,
):
    """Compare --base and --head directories or inspect --pr GitHub URL read-only."""

    def run():
        if pr and not (base or head):
            before, after, source = remote(pr, include)
        elif base and head and not pr:
            before, after = engine.read(base, include), engine.read(head, include)
            source = {"scope": include or "indexed Python snapshot"}
        else:
            raise ValueError
        return dict(evaluate(before, after, engine.load_rule(rules)), source=source)

    emit(run, out)


def register(app):
    for func in (arena, counterexample, judge):
        app.command()(func)
