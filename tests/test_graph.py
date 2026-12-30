import json
import subprocess

import pytest
from typer.testing import CliRunner

from akuma.core.service import run_project
from akuma.intelligence.graph import analyze
from akuma.interfaces.cli import app
from akuma.lab import affected

FILES = {
    "shop/__init__.py": b"",
    "shop/rate.py": b"def cost(): return 9",
    "shop/cart.py": b"from .rate import cost",
    "test_checkout.py": b"from shop import cart\ndef test_checkout(): assert cart.cost()==9",
    "test_unrelated.py": b"def test_other(): assert True",
}


def test_nested_git_execution(project):
    for path, data in FILES.items():
        f = project / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(data)

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            cwd=project,
            text=True,
        ).strip()

    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (project / "shop/rate.py").write_text("def cost(): return 8")
    git("commit", "-qam", "break price")
    result = run_project(project, True, base=base)
    assert result.events[2]["selection"] == ["test_checkout.py"]
    assert result.status == "FAILED" and len(result.cases) == 1
    assert result.cases[0].id.endswith("::test_checkout")
    report = CliRunner().invoke(app, ["affected", str(project), "-c", "shop/rate.py"])
    assert report.exit_code == 0
    assert json.loads(report.output)["chains"] == [
        ["shop/rate.py", "shop/cart.py", "test_checkout.py"]
    ]


@pytest.mark.parametrize(
    "extra,change",
    [
        ({"conftest.py": b""}, "shop/rate.py"),
        ({"unseen.py": b"x=0"}, "unseen.py"),
        ({"b.py": b"from somewhere import *"}, "shop/rate.py"),
        ({"b.py": b"__import__('shop')"}, "shop/rate.py"),
        ({"b.py": b"this is invalid :"}, "shop/rate.py"),
        ({}, "shop/__init__.py"),
        ({}, "deleted.py"),
        ({}, "pytest.ini"),
        ({"-x/test_a.py": b""}, "shop/rate.py"),
    ],
)
def test_uncertainty_falls_back(extra, change):
    report = analyze({**FILES, **extra}, ["shop/rate.py", change])
    assert report["scope"] == "full" and report["fallback"] and not report["selection"]


def test_cycle_src_and_fanout():
    files = {
        "src/pkg/a.py": b"from . import b",
        "src/pkg/b.py": b"from . import a",
        "test_other.py": b"",
        **{f"test_{n}.py": b"from pkg.a import value" for n in range(1000)},
    }
    plan = analyze(files, ["src/pkg/b.py"])
    assert (
        plan["matched"] == 1000
        and plan["scope"] == "full"
        and len(plan["chains"]) == 50
    )
    assert plan["chains"][0] == ["src/pkg/b.py", "src/pkg/a.py", "test_0.py"]


def test_audit_catches_missed_failure(tmp_path, monkeypatch):
    for name, content in FILES.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
    monkeypatch.setattr(affected.engine, "image_id", lambda: "img")

    def trial(files, image, targets=None):
        assert files == FILES and image == "img"
        return {
            "verdict": "PASS" if targets else "FAIL",
            "runs": [],
            "cases": {
                "test_checkout": "pass",
                **({} if targets else {"test_other": "fail"}),
            },
        }

    monkeypatch.setattr(affected.engine, "trial", trial)
    result = affected.review(tmp_path, ["shop/rate.py"], compare=True)
    assert result["missed"] == ["test_other"] and result["verdict"] == "FAIL"
    (tmp_path / "shop/rate.py").write_text("x=1")
    with pytest.raises(ValueError, match="snapshot changed"):
        affected.review(tmp_path, ["shop/rate.py"], expected=result["snapshot"])
