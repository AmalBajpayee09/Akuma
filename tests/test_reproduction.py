import shutil
import subprocess

import pytest

from akuma.core.models import Case
from akuma.core.service import run_project
from akuma.debugging.reproduce import classify


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "evidence"))
    root = tmp_path / "project"
    shutil.copytree("examples/python", root)
    for args in [["init", "-q"], ["add", "."], ["commit", "-qm", "fixture"]]:
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            cwd=root,
            check=True,
        )
    return root


def test_reproduces(project):
    r = run_project(project, True, reproduce=True)
    assert r.status == "FAILED" and r.diagnosis["result"] == "REPRODUCED"
    assert r.diagnosis["locations"][0]["symbol"] == "ships_free"
    assert r.reproduction[0].signature == r.cases[0].signature
    (project / "pricing.py").write_text("pass")
    assert run_project(project, True, reproduce=True).status == "BLOCKED"


def test_classification():
    def case(status):
        return Case(id="x", status=status, duration_ms=1)

    assert classify([case("fail")], [case("pass")]) == "FLAKY"
    assert classify([case("error")], [case("error")]) == "ENVIRONMENT"
    assert classify([case("fail")], [case("fail")]) == "UNKNOWN"
