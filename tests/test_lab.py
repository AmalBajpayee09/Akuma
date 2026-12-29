"""The transport shim only runs this module's hand-written test fixture."""

import base64
import json
import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app
from akuma.core import service
from akuma.lab import engine, judge
from akuma.lab.patch import apply
from akuma.runtime.runner import command, execute

IMAGE = "sha256:" + "a" * 64
BASE = {
    "value.py": b"def eligible(x):\n    return x > 3\n",
    "test_value.py": b"from value import eligible\ndef test_negative():assert not eligible(2)\n",
}
FIX = b"--- a/value.py\n+++ b/value.py\n@@ -2 +2 @@\n-    return x > 3\n+    return x >= 3\n"
RULE = engine.Rule(target="value.eligible", kind="at_least", boundary=3, radius=3)


@pytest.fixture
def laboratory(monkeypatch, tmp_path):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "events"))
    monkeypatch.setattr(service.shutil, "which", lambda *a: "docker")
    for mod in (engine, judge):
        monkeypatch.setattr(mod, "image_id", lambda: IMAGE)

    def transport(argv, cwd, timeout):
        assert IMAGE in argv and "--network=none" in argv
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / name).read_bytes()).decode()
                for name in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service, "execute", transport)


def test_arena(laboratory):
    good = apply(BASE, FIX)
    changed = {**good, "test_value.py": b"pass"}
    r = engine.arena(BASE, {"bad": BASE, "ok": good, "cheat": changed}, RULE)
    assert r["winners"] == ["ok"], r
    assert r["baseline"]["counterexample"]["smallest"]["input"] == 3
    assert r["candidates"][-1]["verdict"] == "DISQUALIFIED"
    assert len(r["baseline"]["runs"]) == 2


def test_minimum_and_cli(laboratory, tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "value.py").write_bytes(b"def eligible(x):return False\n")
    spec = tmp_path / "spec.json"
    spec.write_text(RULE.model_dump_json())
    result = CliRunner().invoke(
        app, ["counterexample", str(root), "--rules", str(spec)]
    )
    assert result.exit_code == 1, result.output
    c = json.loads(result.output)["counterexample"]
    assert c["first"] == 6 and c["smallest"]["input"] == 3
    assert "subject(3)" in c["smallest"]["pytest"]


def test_added_test_backport(laboratory):
    head = apply(BASE, FIX)
    head["test_value.py"] += b"def test_edge():assert eligible(3)\n"
    r = judge.judge(BASE, head)
    assert r["verdict"] == "CHECKS_PASSED", r
    assert r["proposed"]["fixed"] == ["test_value.py::test_edge"]
    assert not r["original"]["fixed"]


def test_frozen_suite_catches_removed_test(laboratory):
    head = {
        "value.py": b"def eligible(x):return True\n",
        "test_value.py": b"def test_fake():assert True\n",
    }
    r = judge.judge(BASE, head)
    assert r["verdict"] == "BLOCK" and r["original"]["regressions"]
    assert "assertions removed or rewritten" in r["flags"]


@pytest.mark.parametrize(
    "data",
    [
        FIX.replace(b"value.py", b"../value.py"),
        FIX.replace(b"value.py", b"test_value.py"),
        FIX.replace(b"> 3", b"> 4"),
        FIX[:-15],
        b"",
    ],
)
def test_patch_refusal(data):
    with pytest.raises(ValueError):
        apply(BASE, data)


def test_no_implicit_remote():
    with pytest.raises(ValueError):
        judge.remote("https://example.org/org/repo/pull/1")
    with pytest.raises(ValueError):
        engine.Rule(target="os.system('x')", kind="identity")
    with pytest.raises(ValueError):
        engine.Rule(target="a.b", kind="at_least")
