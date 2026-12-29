"""Single-use GitHub App manifest flow for a personal installation."""

import html
import json
import os
import re
import secrets
import webbrowser
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import httpx
import typer
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware


def home_dir():
    return (
        Path(os.environ.get("AKUMA_HOME", Path.home() / ".akuma"))
        .expanduser()
        .resolve()
    )


def convert(code):
    with httpx.Client(timeout=30, trust_env=False) as client:
        return (
            client.post("https://api.github.com/app-manifests/" + code + "/conversions")
            .raise_for_status()
            .json()
        )


def setup_server(target, port, comments, drafts, endpoint, exchange=convert):
    app = FastAPI(openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    lock = Lock()
    state = secrets.token_urlsafe(32)
    path = "/start/" + secrets.token_urlsafe(24)
    manifest = {
        "name": "AKUMA-local-" + secrets.token_hex(5),
        "url": "https://github.com/AmalBajpayee09/Akuma",
        "public": False,
        "redirect_url": f"http://127.0.0.1:{port}/complete",
        "default_permissions": {
            "contents": "write" if drafts else "read",
            "pull_requests": "write" if comments or drafts else "read",
        },
    }
    if endpoint:
        url = urlsplit(endpoint)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.query
            or url.fragment
            or url.path != "/github"
        ):
            raise typer.BadParameter("Use an HTTPS webhook ending in /github")
        manifest.update(
            hook_attributes={"url": endpoint, "active": True},
            default_events=["push", "pull_request"],
        )
    headers = {
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; form-action https://github.com",
    }

    @app.get(path)
    async def start():
        data = html.escape(json.dumps(manifest), quote=True)
        return HTMLResponse(
            f"""<!doctype html><title>AKUMA setup</title>
<h1>Connect your own GitHub App</h1>
<p>Review permissions on GitHub. Select only the intended repository on the installation screen.</p>
<p>The private key stays in your local AKUMA profile. Never share this page or your configuration file.</p>
<form action="https://github.com/settings/apps/new?state={state}" method="post">
<input name="manifest" type="hidden" value="{data}"><button>Continue to GitHub</button></form>""",
            headers=headers,
        )

    @app.get("/complete")
    def complete(request: Request):
        nonlocal state
        code = request.query_params.get("code", "")
        received = request.query_params.get("state", "")
        with lock:
            if (
                not state
                or not secrets.compare_digest(received.encode(), state.encode())
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", code)
            ):
                raise HTTPException(403)
            state = None
        try:
            result = exchange(code)
            slug = result["slug"]
            if not re.fullmatch(r"[A-Za-z0-9-]+", slug) or not result["pem"]:
                raise ValueError
            selected = {
                "id": str(int(result["id"])),
                "pem": result["pem"],
                "secret": result.get("webhook_secret") or "",
            }
            with open(
                target, "x", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)
            ) as file:
                json.dump(selected, file)
        except (httpx.HTTPError, KeyError, ValueError, TypeError, OSError):
            raise HTTPException(
                502,
                "Registration incomplete. Check your GitHub App settings before retrying.",
            ) from None
        app.state.done = True
        return RedirectResponse(
            "https://github.com/apps/" + slug + "/installations/new",
            headers=headers,
            status_code=303,
        )

    app.state.done = False
    return app, path


def github_setup(
    comments: bool = False,
    drafts: bool = False,
    webhook_url: str = "",
    port: int = typer.Option(8792, min=1024, max=65535),
):
    """Register a private GitHub App using a single-use browser flow."""
    home = home_dir()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any((d / ".git").exists() for d in [home, *home.parents]):
        raise typer.BadParameter("Set AKUMA_HOME outside any Git checkout")
    target = home / "github-app.json"
    if target.exists():
        raise typer.BadParameter(
            "App profile already exists. Set a separate AKUMA_HOME for another App."
        )
    app, path = setup_server(target, port, comments, drafts, webhook_url)

    class Setup(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                link = f"http://127.0.0.1:{port}" + path
                typer.echo("Private setup link  " + link)
                webbrowser.open(link)

        async def on_tick(self, counter):
            return app.state.done or counter >= 6000 or await super().on_tick(counter)

    Setup(
        uvicorn.Config(
            app, host="127.0.0.1", port=port, access_log=False, proxy_headers=False
        )
    ).run()
    if not app.state.done:
        raise typer.Exit(1)
    typer.echo(
        "Finish installation on GitHub. Start read-only with akuma github-app OWNER/REPO --once"
    )
