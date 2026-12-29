import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["analyze", "repair"] = "analyze"


def create_app(workspace, token, port=8765, *, studio=False):
    if len(token) < 24 or not token.isascii():
        raise ValueError("invalid token")

    @asynccontextmanager
    async def lifetime(app):
        try:
            yield
        finally:
            workspace.close()

    app = FastAPI(lifespan=lifetime, openapi_url=None)
    host = f"127.0.0.1:{port}"

    @app.middleware("http")
    async def protect(request: Request, call_next):
        headers = request.headers
        if (
            headers.get("host") != host
            or headers.get("origin", "http://" + host) != "http://" + host
        ):
            return JSONResponse({"detail": "invalid origin"}, status_code=403)
        if request.url.path != "/" and not secrets.compare_digest(
            headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        if request.method == "POST":
            size = headers.get("content-length", "")
            if (
                not size.isdecimal()
                or len(size) > 6
                or int(size)
                > (300000 if studio and request.url.path == "/lab" else 1024)
                or "transfer-encoding" in headers
            ):
                return JSONResponse({"detail": "size limit"}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    if studio:
        from akuma.interfaces.studio import routes

        routes(app, workspace)
        return app

    def get(run_id):
        try:
            return workspace.get(run_id)
        except (OSError, ValueError):
            raise HTTPException(404, "Unknown run or damaged evidence")

    @app.get("/v1/runs")
    def recent():
        return dict(
            runs=workspace.recent(),
            can_run=workspace.trusted,
            can_repair=bool(workspace.candidate),
            project=workspace.root.name,
        )

    @app.post("/v1/runs", status_code=202)
    def start(job: Job):
        try:
            return {"run_id": workspace.start(job.mode)}
        except PermissionError:
            raise HTTPException(403, "Execution disabled")
        except RuntimeError:
            raise HTTPException(409, "Another run is active")
        except (ValueError, OSError):
            raise HTTPException(422, "Invalid workspace config")

    @app.get("/v1/runs/{run_id}")
    def status(run_id: str):
        return workspace.summary(get(run_id))

    @app.get("/v1/runs/{run_id}/report")
    def report(run_id: str):
        return get(run_id).model_dump()

    @app.get("/v1/runs/{run_id}/events")
    def events(run_id: str):
        return get(run_id).events

    @app.get("/v1/runs/{run_id}/artifacts")
    def artifacts(run_id: str):
        return get(run_id).artifacts

    @app.post("/v1/runs/{run_id}/cancel")
    def cancel(run_id: str):
        get(run_id)
        return {"requested": workspace.cancel(run_id)}

    @app.get("/")
    def dashboard():
        from pathlib import Path

        from fastapi.responses import HTMLResponse

        return HTMLResponse(
            Path(__file__).with_name("dashboard.html").read_text(encoding="utf8")
        )

    return app
