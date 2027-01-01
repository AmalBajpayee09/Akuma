import json

import pytest
from typer.testing import CliRunner

from akuma.intelligence.check import build_plan
from akuma.interfaces.cli import app


@pytest.mark.parametrize(
    "file,manager",
    [
        ("Pipfile", "Pipenv"),
        ("poetry.lock", "Poetry"),
        ("uv.lock", "uv"),
        ("requirements.txt", "pip"),
    ],
)
def test_workspace(tmp_path, file, manager):
    (tmp_path / "base.py").touch()
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / file).touch()
    (sub / "test_demo.py").write_text(
        "import pytest\n@pytest.mark.slow\nasync def test_a(): pass"
    )
    plans = build_plan(tmp_path, [], [])["python"]
    assert len(plans) == 2
    assert plans[1]["managers"] == [manager]
    assert plans[1]["markers"] == ["slow"]
    assert plans[1]["test_definitions"] == 1


@pytest.mark.parametrize("module,label", [("fastapi", "FastAPI"), ("flask", "Flask")])
def test_route(tmp_path, module, label):
    (tmp_path / "app.py").write_text(
        f"import {module}\n@app.get('/demo')\ndef demo(): pass\nraise RuntimeError()"
    )
    plan = build_plan(tmp_path, [], [])["python"][0]
    assert plan["frameworks"] == [label]
    assert plan["possible_routes"][0]["path"] == "/demo"


def test_django(tmp_path):
    (tmp_path / "manage.py").write_text("import django")
    (tmp_path / "settings.py").touch()
    (tmp_path / "tests.py").write_text(
        "class Example(unittest.TestCase):\n def test_x(self): pass"
    )
    plan = build_plan(tmp_path, [], [])["python"][0]
    assert plan["settings_candidates"] == ["settings.py"]
    assert plan["unittest_classes"] == 1
    assert "python manage.py test" in plan["commands"]


def run(tmp_path, outcome="passed", code=0, cmd="check", **extra):
    report = {
        "exitcode": code,
        "summary": {"total": 1, outcome: 1},
        "tests": [{"nodeid": "demo::test", "outcome": outcome, "longrepr": "PRIVATE"}],
    }
    (tmp_path / "report.json").write_text(json.dumps(report | extra))
    result = CliRunner().invoke(
        app,
        [cmd, "--repo", str(tmp_path), "--report", "pytest-json:report.json", "--json"],
    )
    assert "PRIVATE" not in result.output
    return result.exit_code


@pytest.mark.parametrize(
    "outcome,code,expected",
    [
        ("passed", 0, 0),
        ("failed", 1, 1),
        ("error", 1, 1),
        ("skipped", 0, 2),
        ("xfailed", 0, 2),
        ("xpassed", 0, 0),
        ("passed", 2, 1),
    ],
)
def test_gate(tmp_path, outcome, code, expected):
    assert run(tmp_path, outcome, code, "gate") == expected


@pytest.mark.parametrize(
    "bad",
    [
        {"summary": {"total": True}},
        {"exitcode": False},
        {"tests": []},
        {"tests": [None]},
        {"summary": {"total": 1, "failed": 1}},
    ],
)
def test_invalid(tmp_path, bad):
    assert run(tmp_path, **bad) == 2


def test_teardown(tmp_path):
    assert (
        run(
            tmp_path,
            tests=[
                {"nodeid": "x", "outcome": "passed", "teardown": {"outcome": "failed"}}
            ],
        )
        == 1
    )
