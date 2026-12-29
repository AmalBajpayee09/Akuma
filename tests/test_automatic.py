from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app
from akuma.interfaces.studio import Studio
from akuma.lab import automation, poly
from akuma.lab.multi import Change, Proposal, materialize


def test_actions_setup(tmp_path):
    cli = CliRunner()
    assert cli.invoke(app, ["install-checks", str(tmp_path)]).exit_code == 0
    workflow = tmp_path / ".github/workflows/akuma.yml"
    text = workflow.read_text()
    assert (
        "push:" in text
        and "pull_request:" in text
        and "pull_request_target" not in text
    )
    assert "contents: read" in text and "persist-credentials: false" in text
    assert "secrets." not in text
    assert cli.invoke(app, ["install-checks", str(tmp_path)]).exit_code != 0
    assert text == workflow.read_text()


def test_debounce(tmp_path, monkeypatch):
    values = iter([1, 1, 1, 2, 3, 3])
    monkeypatch.setattr(automation, "state", lambda _: next(values))
    monkeypatch.setattr(automation.time, "sleep", lambda _: None)
    changes = automation.updates(tmp_path, 0)
    assert next(changes) == 1
    assert next(changes) == 3


def test_watch_branch(monkeypatch):
    studio = Studio()
    try:
        studio.project = SimpleNamespace(
            id="key", sha="old", repo={"name": "org/name", "branch": "main"}, demo=False
        )
        revisions = iter(["old", "new"])
        monkeypatch.setattr(studio.gh, "head", lambda *args: (next(revisions), "tree"))
        jobs = []
        monkeypatch.setattr(
            studio, "start", lambda *args, **kwargs: jobs.append((args, kwargs))
        )
        assert not studio.check_head("key")["changed"] and not jobs
        assert studio.check_head("key")["changed"] and jobs == [
            (("analyze", "key"), {"refresh": True})
        ]
    finally:
        studio.close()


@pytest.mark.parametrize(
    "language,ext",
    [
        ("python", "py"),
        ("javascript", "js"),
        ("typescript", "ts"),
        ("java", "java"),
        ("go", "go"),
    ],
)
def test_joint_repair(monkeypatch, language, ext):
    files = {k + "." + ext: b"return x > 2\n" for k in ("cart", "invoice", "quote")}
    monkeypatch.setattr(poly, "image_for", lambda _: "local")

    def run(updated, *args):
        passed = sum(b">=" in raw for raw in updated.values())
        return {
            "verdict": "PASS" if passed == 3 else "FAIL",
            "failed": 3 - passed,
            "passed": passed,
            "suite": "frozen",
        }

    monkeypatch.setattr(poly, "run", run)
    result = poly.repair(files, language)
    assert result["verdict"] == "PASS" and result["patch"].count("--- a/") == 3
    assert all(b">=" not in raw for raw in files.values())


def test_multi_model_edits():
    files = {
        "prices.py": b"return balance(rate, tax)",
        "tax.py": b"return 0",
        "test_tax.py": b"test",
    }
    edits = Proposal(
        edits=[
            Change(path="prices.py", old="rate, tax", new="tax, rate"),
            Change(path="tax.py", old="return 0", new="return amount"),
        ]
    )
    assert len(materialize(files, edits)) == 2
    for k in ("../bad.py", "test_tax.py", "new.py"):
        edits.edits[0].path = k
        with pytest.raises(ValueError):
            materialize(files, edits)


def test_flags_and_arithmetic():
    files = {
        "cache.ts": b'let loaded = true; // false\nconst example = "return true";',
        "rotation.ts": b"return (m - (i % m)) % m;",
        "cache.test.ts": b"let test = false;",
    }
    variants = dict(poly.candidates(files, None))
    assert variants == {
        "cache.ts": 'let loaded = false; // false\nconst example = "return true";',
        "rotation.ts": "return (m + (i % m)) % m;",
    }


def test_rebind_fresh_context():
    from akuma.lab.multi import stale_bindings

    old = (
        b"with acquire() as fresh:\n    saved = previous.items\n    previous = fresh\n"
    )
    assert list(stale_bindings({"state.py": old, "test_state.py": old})) == [
        {
            "state.py": "with acquire() as fresh:\n    previous = fresh\n    saved = previous.items\n"
        }
    ]
    assert not list(stale_bindings({"state.py": old.replace(b"items", b"items()")}))
    assert not list(stale_bindings({"state.py": old}, "different.py"))
