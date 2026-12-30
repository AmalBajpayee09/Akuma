import json

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app
from akuma.lab import guard


@pytest.fixture
def project_guard(tmp_path, monkeypatch):
    root = tmp_path / "checkout"
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "state"))
    for folder in ("shop", "bank"):
        base = root / folder
        base.mkdir(parents=True)
        (base / "pytest.ini").write_text("[pytest]")
        (base / "price.py").write_text("def free(x): return x > 5\n")
        (base / f"test_{folder}.py").write_text("def test_edge(): pass")
    monkeypatch.setattr(guard.poly, "image_for", lambda lang: "local")
    monkeypatch.setattr(guard.affected, "trial", simulate)
    return root


def simulate(files, lang, image, targets):
    assert lang == "python" and not targets
    cases = {
        f"{f}/test_{f}.py::test_edge": "pass"
        if b">=" in files[f + "/price.py"]
        else "fail"
        for f in ("shop", "bank")
    }
    return {"cases": cases, "verdict": "FAIL" if "fail" in cases.values() else "PASS"}


def test_joint(project_guard):
    root = project_guard
    r = guard.check(root, "python")
    assert r["verdict"] == "FAIL" and r["candidate"] == "VERIFIED"
    assert [c["path"] for c in r["causes"]] == ["bank/price.py", "shop/price.py"]
    assert all(c["lines"] == [1] and c["reproduced"] == 1 for c in r["causes"])
    assert b">=" not in (root / "bank/price.py").read_bytes()
    assert guard.check(root, "python")["causes"][0]["prior_matches"] == 1
    (root / "shop/price.py").write_text("def free(x): return x >= 5\n")
    assert guard.check(root, "python")["changed"] == ["shop/price.py"]
    history = guard.manage(root, "python", "history")
    assert "patch" not in str(history) and "hashes" not in str(history)
    assert guard.history(root, "go") == []
    assert guard.manage(root, "python", "forget") == {"cleared": 3}


@pytest.mark.parametrize("issue", ["missing", "different", "unstable", "unneeded"])
def test_reject(project_guard, monkeypatch, issue):
    def trial(files, *args):
        result = simulate(files, *args)
        if issue == "missing":
            result["cases"].pop("bank/test_bank.py::test_edge")
        elif issue == "different" and result["verdict"] == "PASS":
            result["cases"]["extra"] = "pass"
        elif issue == "unstable":
            result["verdict"] = "INCONCLUSIVE"
        elif (
            issue == "unneeded"
            and result["verdict"] == "FAIL"
            and "pass" in result["cases"].values()
        ):
            result["cases"] = dict.fromkeys(result["cases"], "skip")
        return result

    monkeypatch.setattr(guard.affected, "trial", trial)
    result = guard.check(project_guard, "python")
    assert "patch" not in result and result["verdict"] != "PASS"


def test_stale(project_guard, monkeypatch):
    def trial(files, *args):
        (project_guard / "shop/price.py").write_text("changed")
        return simulate(files, *args)

    monkeypatch.setattr(guard.affected, "trial", trial)
    with pytest.raises(ValueError, match="changed"):
        guard.check(project_guard, "python")
    assert not guard.history(project_guard, "python")


def test_worker(project_guard, monkeypatch):
    root = project_guard
    launched = []
    monkeypatch.setattr(
        guard.subprocess, "Popen", lambda args, **kw: launched.append(args)
    )
    guard.manage(root, "python", "start")
    with pytest.raises(ValueError, match="Already"):
        guard.manage(root, "python", "start")
    token = launched[0][-3]
    ticks = []

    def sleep(seconds):
        ticks.append(seconds)
        if len(ticks) == 3:
            guard.manage(root, "python", "stop")

    monkeypatch.setattr(guard.time, "sleep", sleep)
    guard.worker(root, "python", token, 2, 0)
    assert ticks == [2] * 3 and len(guard.history(root, "python")) == 1
    assert not guard.heartbeat(root, "python", token, "watching")
    assert guard.manage(root, "python", "status")["state"] == "stopped"


def test_cli(project_guard):
    result = CliRunner().invoke(app, ["guard", str(project_guard), "--limit", "0"])
    assert result.exit_code == 1 and json.loads(result.stdout)["failed"] == 2
    assert "patch" not in result.stdout


def test_memory_limit(project_guard):
    for i in range(25):
        guard.remember(project_guard, "python", {"i": i})
    assert [r["i"] for r in guard.history(project_guard, "python")] == list(
        range(24, 4, -1)
    )


def test_lost_coverage_blocks_patch(project_guard):
    guard.remember(
        project_guard, "python", {"tests": 3, "verdict": "PASS", "causes": []}
    )
    report = guard.check(project_guard, "python")
    assert report["verdict"] == "INCONCLUSIVE" and "patch" not in report


def test_recovered(project_guard):
    guard.check(project_guard, "python")
    for path in project_guard.glob("*/price.py"):
        path.write_text("def free(x): return x >= 5\n")
    assert guard.check(project_guard, "python")["transition"] == "recovered"
