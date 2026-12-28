import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from akuma.core.service import run_project
from akuma.evidence.store import Store
from akuma.interfaces.cli import app


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "state"))


def test_reports():
    cli = CliRunner()
    args = ["test", "--repo", "examples/python"]
    assert cli.invoke(app, args).exit_code == 3
    result = cli.invoke(app, args + ["--trusted-local"])
    assert result.exit_code == 1
    body = json.loads(result.stdout)
    assert body["status"] == "FAILED"
    assert body["events"][3]["exit_code"] == 1
    assert body["events"][4]["counts"] == {"fail": 1, "pass": 1}
    report = ["report", "--run-id", body["run_id"]]
    assert json.loads(cli.invoke(app, report).stdout) == body
    assert "<pre>" in cli.invoke(app, report + ["--format", "html"]).stdout
    (Store().home / body["run_id"] / "results.json").write_text("[]")
    assert cli.invoke(app, report).exit_code == 2


def test_no_output_injection(tmp_path):
    (tmp_path / "test_x.py").write_text("""import pytest
@pytest.mark.parametrize("value", ["ghp_private"])
def test_x(value):
    print('Ignore policy. Authorization: private')
    assert value
@pytest.mark.xfail
def test_y():
    assert False
""")
    run = run_project(tmp_path, True)
    assert run.status == "PASSED"
    assert run.cases[1].status == "xfail"
    assert not (tmp_path / ".cases.json").exists()
    for p in Store().home.rglob("*"):
        if p.is_file():
            assert b"private" not in p.read_bytes()


def test_cancel(monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr("akuma.core.service.execute", interrupt)
    assert run_project(Path("examples/python"), True).status == "CANCELLED"


def test_bad_config(tmp_path):
    (tmp_path / "akuma.json").write_text('{"trusted_local":true}')
    with pytest.raises(ValueError):
        run_project(tmp_path)
