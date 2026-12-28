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


def test_docker_output(monkeypatch, tmp_path):
    import base64

    from akuma.core import service
    from akuma.runtime.runner import command, execute

    def transport(argv, cwd, timeout):
        assert any(s.endswith("dst=/input,readonly") for s in argv)
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / name).read_bytes()).decode()
                for name in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(service, "execute", transport)
    assert run_project(Path("examples/python"), docker=True).status == "FAILED"


def test_git_baseline(tmp_path):
    import subprocess

    from akuma.intelligence.scan import baseline

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "user.name=test",
                *args,
            ],
            cwd=tmp_path,
        )

    git("init", "-q")
    (tmp_path / "test_a.py").write_text("def test_ok(): assert True")
    git("add", "test_a.py")
    git("commit", "-qm", "fixture")
    assert baseline(tmp_path) == (git("rev-parse", "HEAD").decode().strip(), False)
    (tmp_path / "test_a.py").write_text("")
    assert baseline(tmp_path)[1] is True


def test_nested_baseline(tmp_path):
    import subprocess

    from akuma.intelligence.scan import baseline

    root = tmp_path / "repo"
    nested = root / "sub"
    nested.mkdir(parents=True)

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "user.name=test",
                *args,
            ],
            cwd=root,
        )

    git("init", "-q")
    source = nested / "module.py"
    source.write_text("x=1")
    git("add", ".")
    git("commit", "-qm", "nested fixture")
    (root / "unrelated").write_text("unrelated change")
    assert baseline(nested) == (git("rev-parse", "HEAD").decode().strip(), False)
    source.write_text("x=2")
    assert baseline(nested)[1]
