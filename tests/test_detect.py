import json
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app
from akuma.interfaces.detect import node_version


def cli(repo, cmd="detect"):
    r = CliRunner().invoke(app, [cmd, "--repo", str(repo), "--json"])
    assert r.exit_code == 0, (r.output, r.exception)
    return json.loads(r.stdout)


@pytest.mark.parametrize(
    "script", ["node --test", "node --test --test-reporter=tap", "node  --test test.js"]
)
def test_node(tmp_path, script):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": script}}))
    result = cli(tmp_path)
    assert result["suggestions"][0]["command"] == "node --test"
    assert result["javascript"][0]["runners"] == ["node:test"]


@pytest.mark.parametrize("mgr", ["npm", "pnpm", "yarn", "bun"])
def test_manager(tmp_path, mgr):
    (tmp_path / "package.json").write_text(
        json.dumps({"packageManager": mgr + "@1", "scripts": {"test": "echo PRIVATE"}})
    )
    result = cli(tmp_path)
    assert result["suggestions"][0]["command"] == mgr + " run test"
    assert "PRIVATE" not in str(result)


def test_no_execution(tmp_path, monkeypatch):
    (tmp_path / "test_a.py").write_text("raise RuntimeError()\ndef test_x(): pass")
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: pytest.fail("unexpected probe")
    )
    assert cli(tmp_path, "doctor")["executed"] is False


def test_missing(tmp_path, monkeypatch):
    (tmp_path / "go.mod").touch()
    monkeypatch.setattr(shutil, "which", lambda _: None)
    result = cli(tmp_path, "doctor")
    assert result["status"] == "review"
    assert "go missing" in str(result)


def test_node_shadow(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: str(tmp_path / "node.exe"))
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: pytest.fail("ran local node")
    )
    assert node_version(tmp_path) is None


def test_venv(tmp_path):
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv/pyvenv.cfg").touch()
    result = cli(tmp_path, "doctor")
    assert result["project_venv"] and result["status"] == "review"


@pytest.mark.parametrize("cmd", ["detect", "doctor"])
def test_blocked(tmp_path, cmd):
    r = CliRunner().invoke(app, [cmd, "--repo", str(tmp_path / "missing"), "--json"])
    assert r.exit_code == 2 and json.loads(r.stdout)["status"] == "blocked"


def test_conflict(tmp_path):
    for name in ("yarn.lock", "package-lock.json"):
        (tmp_path / name).touch()
    (tmp_path / "package.json").write_text('{"scripts":{"test":"custom"}}')
    assert cli(tmp_path, "doctor")["status"] == "review"
