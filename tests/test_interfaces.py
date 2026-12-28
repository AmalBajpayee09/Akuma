import asyncio
import json
import os
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from typer.testing import CliRunner

from akuma.core.workspace import Workspace
from akuma.interfaces.api import create_app
from akuma.interfaces.cli import app
from akuma.plugins.registry import Counts, Registry

TOKEN = "a" * 32


def client(w):
    return TestClient(
        create_app(w, TOKEN),
        base_url="http://127.0.0.1:8765",
        headers={"Authorization": "Bearer " + TOKEN},
    )


def wait(c, rid):
    for _ in range(400):
        r = c.get("/v1/runs/" + rid + "/report").json()
        if r.get("finished_at"):
            return r
        time.sleep(0.05)
    pytest.fail("job did not finish")


async def read_stdio(project, rid):
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-c",
            "from akuma.interfaces.cli import app;app()",
            "mcp",
            "--repo",
            str(project),
        ],
        env={"AKUMA_HOME": os.environ["AKUMA_HOME"]},
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            assert names == {
                "scan_repository",
                "list_runs",
                "get_report",
                "get_run_status",
            }
            result = await session.call_tool("get_report", {"run_id": rid})
            assert not result.isError
            return result.structuredContent


def test_same_evidence(project):
    with client(Workspace(project, True, Path("examples/inclusive.diff"))) as c:
        response = c.post("/v1/runs", json={"mode": "repair"})
        assert response.status_code == 202
        rid = response.json()["run_id"]
        report = wait(c, rid)
        assert report["verdict"] == "VERIFIED"
        assert c.get("/v1/runs").json()["runs"][0]["run_id"] == rid
        assert c.get(f"/v1/runs/{rid}/events").json() == report["events"]
        assert c.get(f"/v1/runs/{rid}/artifacts").json() == report["artifacts"]
        assert (
            json.loads(CliRunner().invoke(app, ["report", "--run-id", rid]).stdout)
            == report
        )
        assert asyncio.run(read_stdio(project, rid)) == report
    with client(Workspace(project.parent)) as c:
        assert c.get("/v1/runs/" + rid).status_code == 404


def test_policy(project):
    with client(Workspace(project)) as c:
        for header, code in [
            ({"Authorization": "bad"}, 401),
            ({"Host": "example.com"}, 403),
            ({"Origin": "null"}, 403),
        ]:
            assert c.get("/v1/runs", headers=header).status_code == code
        assert c.post("/v1/runs", json={}).status_code == 403
        assert c.post("/v1/runs", json={"repo": "../another"}).status_code == 422
        assert c.post("/v1/runs", content="x" * 1200).status_code == 413


def test_stop(project):
    (project / "test_wait.py").write_text(
        "import time\ndef test_wait(): time.sleep(30)"
    )
    with client(Workspace(project, True)) as c:
        rid = c.post("/v1/runs", json={}).json()["run_id"]
        time.sleep(0.4)
        assert c.post("/v1/runs", json={}).status_code == 409
        cancel = f"/v1/runs/{rid}/cancel"
        assert c.post(cancel).json()["requested"]
        assert wait(c, rid)["status"] == "CANCELLED"
        assert not c.post(cancel).json()["requested"]


def test_registry():
    registry = Registry()
    registry.register(Counts())
    with pytest.raises(ValueError):
        registry.register(Counts())
    bad = Counts()
    bad.api_version = 2
    with pytest.raises(ValueError):
        Registry().register(bad)


def test_partial_result(project):
    from akuma import Budget, Run

    w = Workspace(project)
    r = Run(
        repo_id=w.repo_id,
        runner="trusted-local",
        budget=Budget(),
        config_hash="fixture",
        status="FAILED",
    )
    w.store.save(r, "DIAGNOSE")
    assert w.get(r.run_id).status == "RUNNING"
    assert r.status == "FAILED"
    with client(w) as c:
        html = c.get("/")
        assert (
            html.status_code == 200
            and "Run explorer" in html.text
            and TOKEN not in html.text
        )
        assert "frame-ancestors 'none'" in html.headers["content-security-policy"]


def test_filtered_api(project):
    from akuma import run_project

    assert run_project(project, True, suite="api").status == "BLOCKED"
    api = run_project(Path("examples/web"), True, suite="api")
    assert api.status == "PASSED" and len(api.cases) == 3
    assert all("test_api" in case.id for case in api.cases)
    with pytest.raises(ValueError):
        run_project(project, True, mode="repair", suite="unit")
