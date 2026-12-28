from pathlib import Path

import pytest
from typer.testing import CliRunner

from akuma.core.service import run_project
from akuma.intelligence.scan import inventory
from akuma.interfaces.cli import app
from akuma.repair.boundary import approved
from akuma.verification.oracle import evaluate, freeze

PATCH = Path("examples/inclusive.diff")


def test_real_proof(project):
    old = (project / "pricing.py").read_bytes()
    run = run_project(project, True, mode="repair", candidate=PATCH)
    assert run.verdict == "VERIFIED" and run.status == "PASSED", (
        run.reason,
        run.events,
    )
    assert len(run.challenger) == 5 and len(run.regression) == 2
    assert [e["exit_code"] for e in run.events if "exit_code" in e] == [1, 1, 0, 0]
    assert (project / "pricing.py").read_bytes() == old
    assert CliRunner().invoke(app, ["verify", "--run-id", run.run_id]).exit_code == 0

    def compare(after):
        return evaluate(run.cases, run.reproduction, after, run.challenger)

    assert compare(run.regression[:1]) == "REJECTED"
    for bad in ["skip", "xfail", "xpass", "fail", "error"]:
        copy = [c.model_copy() for c in run.regression]
        copy[1].status = bad
        assert compare(copy) == "REJECTED"
    assert evaluate(run.cases, run.reproduction, run.regression, []) == "REJECTED"


@pytest.mark.parametrize(
    "bad",
    [
        "test_pricing.py",
        "../pricing.py",
        "pytest.ini",
        "conftest.py",
        "/tmp/out",
        ".coveragerc",
    ],
)
def test_restricted_patch(project, bad):
    c = freeze(
        project,
        inventory(project)["files"],
        [dict(path="pricing.py", symbol="ships_free")],
    )
    valid = PATCH.read_text()
    assert approved(c, valid.replace("pricing.py", bad)) is None
    assert approved(c, valid + "-assert expected\n") is None
    assert approved(c, valid.replace("total >= 500", "True")) is None


def test_bad_input(project, tmp_path):
    bad = tmp_path / "bad.diff"
    bad.write_text(
        "--- a/test_pricing.py\n+++ b/test_pricing.py\n-    assert ships_free(500)\n+    pass\n"
    )
    r = run_project(project, True, mode="repair", candidate=bad)
    assert r.verdict == "REJECTED" and not r.regression and not r.candidate_diff
    assert run_project(project, True, mode="repair").status == "BLOCKED"


def test_provider_budget(project, monkeypatch):
    from akuma.providers.http import Chat

    choices = iter(["<", ">="])
    monkeypatch.setattr(
        Chat,
        "complete",
        lambda self, req, timeout, schema: schema(operator=next(choices)),
    )
    run = run_project(project, True, mode="repair", provider="ollama", model="stub")
    assert run.verdict == "VERIFIED"
    assert [e["attempt"] for e in run.events if e["stage"] == "PROPOSE"] == [1, 2]


def test_canonical_scratch_root(project, monkeypatch):
    from akuma.verification.oracle import unchanged

    monkeypatch.chdir(project.parent)
    contract = freeze(
        project,
        inventory(project)["files"],
        [dict(path="pricing.py", symbol="ships_free")],
    )
    assert unchanged(Path("project"), contract, contract.original, False)
