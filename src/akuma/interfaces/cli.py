import json
import platform
import shutil
from pathlib import Path

import typer

from akuma.core.models import VERSION, Budget
from akuma.intelligence.scan import baseline, inventory
from akuma.interfaces.app_setup import github_setup
from akuma.interfaces.bot import github_app
from akuma.interfaces.detect import detect, show
from akuma.interfaces.gate import gate
from akuma.interfaces.understand import understand
from akuma.lab.cli import register

app = typer.Typer(pretty_exceptions_enable=False, no_args_is_help=True)
register(app)
app.command()(github_app)
app.command()(github_setup)
app.command()(gate)
app.command()(detect)
app.command()(understand)


@app.callback(invoke_without_command=True)
def main(
    version: bool = typer.Option(
        False, "--version", is_eager=True, help="Show the AKUMA version and exit."
    ),
):
    """Review changes, reproduce failures and verify fixes locally."""
    if version:
        typer.echo(f"AKUMA {VERSION}")
        raise typer.Exit()


@app.command()
def doctor(
    repo: Path | None = None,
    json_output: bool = typer.Option(False, "--json"),
    versions: bool = typer.Option(False, "--versions", help="Run trusted host Node version probe."),
):
    """Check host tools or inspect a project with --repo."""
    if repo is not None or versions:
        return show(repo or Path("."), json_output, diagnose=True, versions=versions)

    typer.echo(
        json.dumps(
            {
                "akuma": VERSION,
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


def dispatch(repo, trusted_local, docker, suite, mode, goal, reproduce=False, **kwargs):
    from akuma.core.service import run_project

    try:
        run = run_project(
            repo, trusted_local, docker, suite, mode, goal, reproduce, **kwargs
        )
    except (OSError, ValueError):
        raise typer.BadParameter("Check path, options and budget configuration")
    typer.echo(run.model_dump_json())
    raise typer.Exit({"PASSED": 0, "FAILED": 1, "CANCELLED": 130}.get(run.status, 3))


@app.command()
def test(
    repo: Path = Path("."),
    suite: str = "all",
    base: str | None = None,
    trusted_local: bool = False,
    docker: bool = False,
):
    dispatch(repo, trusted_local, docker, suite, "analyze", "", base=base)


@app.command()
def run(
    repo: Path = Path("."),
    goal: str = "",
    reproduce: bool = False,
    spec: Path | None = None,
    candidate: Path | None = None,
    provider: str | None = None,
    model: str | None = None,
    mode: str = "analyze",
    trusted_local: bool = False,
    docker: bool = False,
):
    dispatch(
        repo,
        trusted_local,
        docker,
        "all",
        mode,
        goal,
        reproduce,
        candidate=candidate,
        spec=spec,
        provider=provider,
        model=model,
    )


@app.command()
def report(run_id: str = typer.Option(...), format: str = "json"):
    from akuma.evidence.store import Store, render

    try:
        typer.echo(render(Store().get(run_id), format))
    except (ValueError, OSError):
        raise typer.BadParameter("Unknown run, invalid format or damaged evidence")


@app.command()
def generate(
    requirement: str = typer.Option(...),
    provider: str = typer.Option(...),
    model: str = typer.Option(...),
    repo: Path = Path("."),
):
    """Request a review-only test draft. Never runs the returned code."""
    import http.client

    from akuma.core.service import config
    from akuma.providers.http import Chat
    from akuma.providers.http import generate as draft

    try:
        limits = config(repo)
        if not limits.max_steps:
            raise ValueError
        result = draft(
            Chat(provider, model),
            requirement,
            min(30, limits.command_timeout_seconds, limits.run_timeout_seconds),
        )
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        SyntaxError,
        RecursionError,
        OSError,
        http.client.HTTPException,
    ):
        typer.echo("Proposal unavailable or rejected", err=True)
        raise typer.Exit(3)
    typer.echo(result.model_dump_json())


@app.command()
def coverage(path: Path):
    """Import totals from an existing coverage.py JSON file."""
    from akuma.testing.adapters import coverage_summary

    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2000000:
            raise ValueError
        typer.echo(json.dumps(coverage_summary(path.read_bytes())))
    except (ValueError, TypeError, OSError, KeyError, RecursionError):
        raise typer.BadParameter("Invalid coverage file")


@app.command()
def debug(run_id: str = typer.Option(...)):
    """Inspect recorded reproduction without executing any code."""
    from akuma.evidence.store import Store

    try:
        r = Store().get(run_id)
    except (OSError, ValueError):
        raise typer.BadParameter("Invalid or damaged run")
    typer.echo(
        json.dumps(
            dict(
                run_id=run_id,
                commit=r.commit,
                diagnosis=r.diagnosis,
                failures=[
                    c.model_dump() for c in r.cases if c.status in ("fail", "error")
                ],
            )
        )
    )


@app.command()
def verify(run_id: str = typer.Option(...)):
    """Re-evaluate saved evidence offline. Use capsule replay for fresh execution."""
    from akuma.evidence.capsule import stored_evidence
    from akuma.evidence.store import Store

    try:
        run = Store().get(run_id)
        result = run.verdict or "INCONCLUSIVE"
        if result == "VERIFIED":
            checked, _ = stored_evidence(run_id)
            result = checked.verdict or "INCONCLUSIVE"
    except (ValueError, OSError, KeyError, TypeError, RecursionError):
        raise typer.BadParameter("Invalid or damaged run")
    typer.echo(
        json.dumps(dict(run_id=run_id, verdict=result, source="stored evidence"))
    )
    raise typer.Exit({"VERIFIED": 0, "REJECTED": 1}.get(result, 3))


capsule = typer.Typer(no_args_is_help=True)
app.add_typer(capsule, name="capsule")


@capsule.command("export")
def export_capsule(run_id: str = typer.Option(...), out: Path = typer.Option(...)):
    from akuma.evidence.capsule import export

    try:
        export(run_id, out)
    except (ValueError, OSError, KeyError):
        raise typer.BadParameter(
            "Requires intact reproduced evidence and a new output path"
        )
    typer.echo(json.dumps(dict(run_id=run_id, exported=True)))


@capsule.command("replay")
def replay_capsule(
    path: Path,
    repo: Path = Path("."),
    trusted_local: bool = False,
    docker: bool = False,
    spec: Path | None = None,
):
    from zipfile import BadZipFile

    from akuma.evidence.capsule import ReplayBlocked, replay

    try:
        run = replay(path, repo, trusted_local, docker, spec)
    except ReplayBlocked as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(3)
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        RecursionError,
        BadZipFile,
        RuntimeError,
        IndexError,
    ):
        raise typer.BadParameter("Invalid or damaged capsule")
    typer.echo(
        json.dumps(
            dict(
                run_id=run.run_id, matched=True, status=run.status, verdict=run.verdict
            )
        )
    )


def workspace_for(repo, trusted_local, candidate):
    from akuma.core.workspace import Workspace

    try:
        return Workspace(repo, trusted_local, candidate)
    except (OSError, ValueError):
        raise typer.BadParameter("Check repository, candidate and explicit trust")


@app.command()
def serve(
    repo: Path = Path("."),
    port: int = typer.Option(8765, min=1024, max=65535),
    trusted_local: bool = False,
    candidate: Path | None = None,
):
    """Start the loopback API, read-only unless explicitly trusted."""
    import os
    import secrets

    import uvicorn

    from akuma.interfaces.api import create_app

    token = os.getenv("AKUMA_SERVER_TOKEN")
    if not token:
        token = secrets.token_urlsafe(32)
        typer.echo("Temporary local access token  " + token, err=True)
    elif len(token) < 24 or not token.isascii():
        raise typer.BadParameter("Invalid server token")
    api = create_app(workspace_for(repo, trusted_local, candidate), token, port)
    uvicorn.run(api, host="127.0.0.1", port=port, access_log=False, proxy_headers=False)


@app.command()
def mcp(
    repo: Path = Path("."), trusted_local: bool = False, candidate: Path | None = None
):
    """Serve scoped MCP tools over stdio."""
    from akuma.interfaces.mcp_server import server

    workspace = workspace_for(repo, trusted_local, candidate)
    try:
        server(workspace).run(transport="stdio")
    finally:
        workspace.close()


@app.command()
def studio(
    port: int = typer.Option(8765, min=1024, max=65535),
    model: str = "qwen2.5-coder:1.5b",
    open_browser: bool = True,
    history_repo: Path | None = None,
    module_root: Path | None = None,
    app_origin: str | None = None,
    ghost_auth: str = "none",
    allow_action: list[str] = typer.Option(None),
    app_port: int | None = typer.Option(
        None,
        min=1024,
        max=65535,
        help="Allow Ghost to read your trusted loopback test app.",
    ),
):
    """Open the local GitHub studio. Remote snapshots always run in Docker."""
    import secrets
    import webbrowser

    import uvicorn

    from akuma.interfaces.api import create_app
    from akuma.interfaces.studio import Studio

    token = secrets.token_urlsafe(32)
    from akuma.lab.ghost import permissions, target

    try:
        target(app_port, app_origin, ghost_auth)
        if permissions(allow_action) and ghost_auth == "none":
            raise ValueError
    except ValueError as exc:
        raise typer.BadParameter(
            "Check app origin, port and authentication mode."
        ) from exc
    if app_port == port:
        raise typer.BadParameter("Choose a different app port.")
    server = create_app(
        Studio(
            model,
            history_repo,
            app_port,
            app_origin,
            ghost_auth,
            module_root,
            allow_action,
        ),
        token,
        port,
        studio=True,
    )
    link = f"http://127.0.0.1:{port}/#{token}"

    class BrowserServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                typer.echo("Private Studio link  " + link, err=True)
                if open_browser:
                    webbrowser.open(link)

    BrowserServer(
        uvicorn.Config(
            server, host="127.0.0.1", port=port, access_log=False, proxy_headers=False
        )
    ).run()


@app.command()
def check(
    repo: Path = Path("."),
    plan: bool = typer.Option(False, "--plan", help="Plan only (default)."),
    changed: list[str] = typer.Option(
        [], "--changed", help="Changed Python path, repeatable."
    ),
    report: list[str] = typer.Option(
        [],
        "--report",
        help="TOOL:FILE under repo (go-json, trx, pytest-json, jest, vitest, eslint, junit, api-junit, browser-junit, api, ghost).",
    ),
    json_output: bool = typer.Option(False, "--json"),
):
    """Plan tests and inspect external reports without executing project code."""
    from xml.etree.ElementTree import ParseError
    from akuma.intelligence.check import build_plan

    try:
        result = build_plan(repo, changed, report)
    except (ValueError, OSError, RuntimeError, KeyError, ParseError, OverflowError):
        reason = "Check repository, changed paths and report formats or size limits."
        typer.echo(
            json.dumps({"status": "blocked", "executed": False, "reason": reason})
            if json_output
            else "Blocked. " + reason
        )
        raise typer.Exit(2)
    if json_output:
        typer.echo(json.dumps(result, sort_keys=True))
    else:
        typer.echo(
            f"AKUMA Check | {result['indexed']} indexed files | No tests executed"
        )
        typer.echo("Base test plans: " + (", ".join(result["plan"]) or "none"))
        for warning in result["project_warnings"]:
            typer.echo(warning)
        for project in result["projects"]:
            signals = project["languages"] + project["build"] + project["signals"]
            typer.echo(f"Project {project['root']} | {', '.join(signals)}")
            for command in project["commands"]:
                typer.echo(f"  Suggested: {command}")
        for project in result["python"]:
            signals = project["managers"] + project["frameworks"]
            typer.echo(
                f"Python {project['root']} | {', '.join(signals) or 'project'} | "
                f"{project['test_definitions']} test definitions | "
                f"{len(project['possible_routes'])} possible routes"
            )
            for command in project["commands"]:
                typer.echo(f"  Suggested: {command}")
        for project in result["javascript"]:
            signals = project["managers"] + project["frameworks"] + project["runners"]
            script = "test script present" if project["test_script"] else "no test script"
            typer.echo(f"JS {project['package']} | {', '.join(signals) or 'unknown'} | {script}")
            for command in project["report_commands"]:
                typer.echo(f"  Suggested local runner: {command}")
        for name, paths in result["marked_test_files"].items():
            if paths:
                typer.echo(f"{name} markers: " + ", ".join(paths))
        if impact := result["impact"]:
            typer.echo("Python scope: " + impact["scope"])
            for field in ("packages", "selection", "fallback"):
                if impact[field]:
                    typer.echo(field + ": " + ", ".join(impact[field]))
        for evidence in result["reports"]:
            items = evidence["findings"]
            typer.echo(
                f"{evidence['tool']} (external, unverified) | {len(items)} records"
            )
            for item in [i for i in items if i["state"] != "passed"][:20]:
                location = (
                    f"{item['path']}:{item['line'] or '?'} " if item["path"] else ""
                )
                typer.echo(f"  {item['state']} {location}{item['id']}")
    if result["status"] == "external_failures":
        raise typer.Exit(1)


@app.command()
def api_check(
    port: int = typer.Option(..., min=1024, max=65535),
    path: str = typer.Option(..., help="Reviewed local route, e.g. /health"),
    expect_status: int = typer.Option(200, min=200, max=599),
    expect_json: str | None = None,
    out: Path | None = None,
):
    """Send one GET to your trusted 127.0.0.1 test app and compare the response."""
    import asyncio

    import httpx

    from akuma.lab.api_check import probe

    try:
        result = asyncio.run(probe(port, path, expect_status, expect_json))
        raw = result.model_dump_json()
        if out:
            with out.open("x", encoding="utf-8") as stream:
                stream.write(raw + "\n")
    except FileExistsError:
        typer.echo("Output already exists. Choose a new file.", err=True)
        raise typer.Exit(2) from None
    except (httpx.HTTPError, OSError, ValueError, RecursionError):
        typer.echo(
            "Blocked. Check route, JSON, local service and output path.", err=True
        )
        raise typer.Exit(2) from None
    typer.echo(raw)
    if not result.passed():
        raise typer.Exit(1)
