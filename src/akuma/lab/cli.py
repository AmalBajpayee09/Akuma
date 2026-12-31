# ruff: noqa: B008 -- Typer option declarations are inspected at registration.
import json
import subprocess
import tarfile
from pathlib import Path

import httpx
import typer

from akuma.interfaces.github import Problem
from akuma.lab import engine, poly, tools
from akuma.lab.judge import judge as evaluate
from akuma.lab.judge import remote
from akuma.lab.patch import apply


def emit(operation, out):
    try:
        result = operation()
        raw = json.dumps(result, indent=2, ensure_ascii=True)
        if out:
            with out.open("x", encoding="utf8") as f:
                f.write(raw + "\n")
        typer.echo(raw)
    except Problem as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from None
    except (
        OSError,
        SyntaxError,
        RecursionError,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
        tarfile.TarError,
        httpx.HTTPError,
        subprocess.SubprocessError,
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


def repair_memory(
    clear: bool = typer.Option(
        False, "--clear", help="Erase all local AI proposal history."
    ),
):
    """Count or clear the local proposal store for all repositories."""
    import sqlite3

    from akuma.lab.memory import manage

    try:
        typer.echo(json.dumps(manage(clear)))
    except (OSError, sqlite3.Error) as exc:
        raise typer.BadParameter("Cannot access local repair memory.") from exc


def describe(
    base: Path,
    report: str,
    include: list[str] = typer.Option(None),
    reproduce_only: bool = False,
    memory: bool = typer.Option(
        False, "--memory", help="Remember local AI proposals for this repository."
    ),
    model: str | None = typer.Option(
        None, help="Use this local Ollama model for issue repairs."
    ),
    out: Path | None = None,
):
    """Test an English expectation against a local Python snapshot in Docker."""
    from akuma.lab import issues

    if memory and not model:
        raise typer.BadParameter("--memory requires --model")
    emit(
        lambda: issues.describe(
            engine.read(base, include or ()),
            report,
            repository="local:" + str(base.resolve()) if memory else None,
            repair=not reproduce_only,
            model=model,
        ),
        out,
    )


def issue(
    url: str,
    revision: str = "",
    include: list[str] = typer.Option(None),
    reproduce_only: bool = False,
    memory: bool = typer.Option(
        False, "--memory", help="Remember local AI proposals for this repository."
    ),
    model: str | None = typer.Option(
        None, help="Use this local Ollama model for issue repairs."
    ),
    candidate: Path | None = None,
    out: Path | None = None,
):
    """Reproduce English or assertion-based GitHub reports in Docker. Never publish changes."""
    from akuma.lab import issues

    def run():
        if memory and not model:
            raise Problem("--memory requires --model")
        patch = None
        if candidate:
            if (
                reproduce_only
                or not candidate.is_file()
                or candidate.stat().st_size > 128000
            ):
                raise ValueError
            patch = candidate.read_text(encoding="utf8")
        return issues.remote(
            url,
            revision,
            include or (),
            repair=not reproduce_only,
            allow_token=True,
            candidate=patch,
            remember=memory,
            model=model,
        )

    emit(run, out)


def impact(base: Path, patch: Path, rules: Path | None = None, out: Path | None = None):
    """Map each Python test and rule input before and after one unified diff."""

    def run():
        if not patch.is_file():
            raise ValueError
        with patch.open("rb") as f:
            raw = f.read(128001)
        if len(raw) > 128000:
            raise ValueError
        return engine.impact(
            engine.read(base), raw.replace(b"\r\n", b"\n"), engine.load_rule(rules)
        )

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
    language: str = "python",
    include: list[str] = typer.Option(None),
    rules: Path | None = None,
    out: Path | None = None,
):
    """Compare --base and --head directories or inspect --pr GitHub URL read-only."""

    def run():
        if pr and not (base or head):
            before, after, source = remote(pr, include, language=language)
        elif base and head and not pr:
            before, after = (
                poly.read(base, language, include),
                poly.read(head, language, include),
            )
            source = {"scope": include or f"indexed {language} snapshot"}
        else:
            raise ValueError
        if language != "python":
            if rules:
                raise ValueError("rules require Python")
            return dict(poly.judge(before, after, language), source=source)
        return dict(evaluate(before, after, engine.load_rule(rules)), source=source)

    emit(run, out)


def mutate(
    repo: Path,
    source: str = typer.Option(...),
    limit: int = typer.Option(5, min=1, max=20),
    rules: Path | None = None,
    out: Path | None = None,
):
    """Change comparisons one at a time and measure which changes tests catch."""
    emit(
        lambda: tools.mutate(engine.read(repo), source, limit, engine.load_rule(rules)),
        out,
    )


def time_machine(
    repo: Path,
    good: str = typer.Option(...),
    bad: str = typer.Option(...),
    test: str = typer.Option(...),
    include: list[str] = typer.Option(...),
    out: Path | None = None,
):
    """Locate the first observed failing revision in a trusted local Git history."""
    emit(lambda: tools.timeline(repo, good, bad, test, include), out)


def passport(
    repo: Path,
    rules: Path = typer.Option(...),
    patch: Path = typer.Option(...),
    out: Path = typer.Option(...),
):
    """Record a failing rule and verified patch. The output contains source changes."""

    def run():
        if patch.stat().st_size > 128000:
            raise ValueError
        return tools.seal(
            engine.read(repo), engine.load_rule(rules), patch.read_bytes()
        )

    emit(run, out)


def replay_passport(repo: Path, record: Path, out: Path | None = None):
    """Reproduce both sides with the same Python snapshot and Docker image."""

    def run():
        if record.stat().st_size > 8000000:
            raise ValueError
        return tools.replay(engine.read(repo), json.loads(record.read_bytes()))

    emit(run, out)


def ghost(
    page: Path,
    journey: Path,
    trusted_local: bool = typer.Option(False, "--trusted-local"),
    out: Path | None = None,
):
    """Check a reviewed standalone HTML journey at desktop and phone viewport sizes."""
    from akuma.lab.ghost import ghost as check

    emit(lambda: check(page, journey, trusted_local), out)


def ghost_app(
    journey: Path,
    port: int | None = None,
    origin: str | None = None,
    auth: str = "none",
    allow_action: list[str] = typer.Option(None),
    out: Path | None = None,
):
    """Check an authorized local port or HTTPS origin with a disposable test session."""
    from akuma.lab.ghost import ghost

    def run():
        if not port and not origin:
            raise ValueError("choose an app")
        return ghost(
            None, journey, True, port=port, site=origin, auth=auth, actions=allow_action
        )

    emit(run, out)


def verify_module(
    repo: Path, language: str = typer.Option(...), out: Path | None = None
):
    """Run javascript, typescript, go or java tests twice in local Docker."""
    from akuma.lab.languages import verify as check

    emit(lambda: check(repo, language), out)


def repair_module(
    repo: Path,
    language: str = typer.Option(...),
    source: str | None = None,
    model: str | None = None,
    limit: int = typer.Option(8, min=1, max=20),
    out: Path | None = None,
):
    """Search comparison and arithmetic fixes. Return a diff without changing the checkout."""
    emit(
        lambda: poly.repair(poly.read(repo, language), language, limit, source, model),
        out,
    )


def monorepo(repo: Path, out: Path | None = None):
    """Run every detected test module and report incomplete coverage."""
    from akuma.lab import mono

    emit(lambda: mono.verify(repo), out)


def workspace(
    repo: Path,
    profile: str = typer.Option(...),
    image: str = typer.Option(...),
    timeout: int = 900,
    memory: int = 4096,
    out: Path | None = None,
):
    """Test a complete tree with a locally prepared dependency image."""
    from akuma.lab.workspace import verify

    emit(lambda: verify(repo, profile, image, timeout, memory), out)


def lens(
    patch: Path | None = typer.Argument(None),
    as_json: bool = typer.Option(False, "--json"),
):
    """Read a UTF-8 unified diff from a file or stdin. No Docker or execution."""
    import sys

    from akuma.lab import lens as analyzer

    try:
        if patch is None:
            if sys.stdin.isatty():
                raise ValueError
            raw = sys.stdin.buffer.read(analyzer.LIMIT + 1)
        else:
            with patch.open("rb") as stream:
                raw = stream.read(analyzer.LIMIT + 1)
        if not raw.strip() or len(raw) > analyzer.LIMIT:
            raise ValueError
        report = analyzer.analyze([{"patch": raw.decode("utf-8-sig")}])
    except (OSError, ValueError):
        typer.echo(
            "Provide a nonempty UTF-8 diff up to 500,000 bytes by file or stdin.",
            err=True,
        )
        raise typer.Exit(2) from None
    typer.echo(json.dumps(report, indent=2) if as_json else analyzer.markdown(report))


def affected(
    repo: Path,
    changed: list[str] = typer.Option(..., "--changed", "-c"),
    run: bool = False,
    compare: bool = False,
    language: str = "python",
    out: Path | None = None,
    packages: bool = typer.Option(
        False, "--packages", help="Include all tests in affected workspace packages."
    ),
):
    """Explain dependency paths. --run tests in Docker. --compare also checks the full snapshot."""
    from akuma.lab.affected import review

    if run or compare:
        emit(
            lambda: review(
                repo, changed, run, compare, language=language, package_scope=packages
            ),
            out,
        )
        return
    try:
        data = json.dumps(
            review(repo, changed, language=language, package_scope=packages), indent=2
        )
        if out:
            with out.open("x", encoding="utf8") as stream:
                stream.write(data + "\n")
        typer.echo(data)
    except (OSError, ValueError, RecursionError) as exc:
        raise typer.BadParameter(
            "Check language, checkout, paths, output and graph limits"
        ) from exc


def register(app):
    from akuma.lab.automation import install_checks, watch
    from akuma.lab.battle import battle
    from akuma.lab.duel import duel
    from akuma.lab.guard import guard

    for func in (
        affected,
        guard,
        lens,
        install_checks,
        watch,
        ghost_app,
        repair_module,
        workspace,
        monorepo,
        verify_module,
        arena,
        battle,
        duel,
        impact,
        issue,
        describe,
        repair_memory,
        counterexample,
        judge,
        mutate,
        time_machine,
        passport,
        replay_passport,
        ghost,
    ):
        app.command()(func)
