"""The transport shim only runs this module's hand-written test fixture."""

import base64
import json
import os

import pytest
from typer.testing import CliRunner

from akuma.core import service
from akuma.interfaces.cli import app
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
    assert r["behavior"]["counts"]["cheat"]["unverified"] == r["behavior"]["total"]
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
    assert r["behavior"]["counts"]["PR"]["fixed"] == 0
    assert r["proposed"]["behavior"]["counts"]["PR"]["fixed"] == 1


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


def test_studio_lab(laboratory, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from akuma.interfaces.api import create_app
    from akuma.interfaces.studio import Studio

    root = tmp_path / "project"
    root.mkdir()
    for path, data in BASE.items():
        (root / path).write_bytes(data)
    studio = Studio()
    studio.project = SimpleNamespace(id="mine", workspace=SimpleNamespace(root=root))
    token = "z" * 36
    with TestClient(
        create_app(studio, token, studio=True), base_url="http://127.0.0.1:8765"
    ) as c:
        job = {
            "project": "mine",
            "mode": "arena",
            "left": FIX.decode(),
            "right": FIX.decode().replace(">= 3", "== 3"),
            "rule": RULE.model_dump_json() + " " * 1100,
        }
        assert c.post("/lab", json=job).status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        assert c.post("/lab", json={**job, "project": "wrong"}).status_code == 409
        assert c.post("/lab", json={**job, "right": "bad"}).status_code == 409
        assert not studio.busy
        assert c.post("/lab", json=job).json()["winners"] == ["A"]
        impact = c.post("/lab", json={**job, "mode": "impact"}).json()
        assert impact["behavior"]["counts"]["Patch"]["fixed"] == 1
        battle_job = dict(job, mode="battle", submissions=[job["left"], job["right"]])
        assert c.post("/lab", json={**battle_job, "rule": ""}).status_code == 409
        assert (
            c.post(
                "/lab", json={**battle_job, "submissions": [job["left"]] * 9}
            ).status_code
            == 409
        )
        scorecard = c.post("/lab", json=battle_job).json()
        assert scorecard["outcome"] == "WINNER" and scorecard["winners"] == ["A"]
        assert scorecard["candidates"][1]["counterexample"]["smallest"]["input"] == 4
        doc = c.post("/lab", json={**job, "mode": "passport"}).json()
        assert doc["verdict"] == "PASS"
        replay = c.post(
            "/lab",
            json={
                "project": "mine",
                "mode": "replay-passport",
                "record": json.dumps(doc),
            },
        )
        assert replay.json()["witness"]["input"] == 3
        assert (
            c.post(
                "/lab", json={**job, "mode": "mutation", "source": "value.py"}
            ).json()["score"]
            == 1
        )
        assert c.post("/lab", json={**job, "mode": "timeline"}).status_code == 409
        from akuma.lab import issues

        def capture(files, report, model, repository=None):
            assert files == BASE and report == "eligible should return true for 3."
            return {"selected": model, **({"repo": repository} if repository else {})}

        monkeypatch.setattr(issues, "describe", capture)
        issue_job = {
            "mode": "issue",
            "project": "mine",
            "expectation": "eligible should return true for 3.",
        }
        assert c.post("/lab", json=issue_job).json() == {"selected": None}
        assert c.post("/lab", json={**issue_job, "local_model": True}).json() == {
            "selected": studio.model
        }
        studio.project.demo = False
        studio.project.repo = {"name": "Org/Repo"}
        assert c.post("/lab", json={**issue_job, "remember": True}).status_code == 409
        assert (
            c.post(
                "/lab", json={**issue_job, "remember": True, "local_model": True}
            ).json()["repo"]
            == "github:org/repo"
        )
        assert c.post("/action", json=job).status_code == 413
        assert c.post("/lab", json={**job, "rule": "x" * 300001}).status_code == 413


def test_mutants_and_passport(laboratory):
    from akuma.lab import tools

    fixed = apply(BASE, FIX)
    assert tools.mutate(fixed, "value.py")["score"] == 0
    assert tools.mutate(fixed, "value.py", rule=RULE)["score"] == 1
    doc = tools.seal(BASE, RULE, FIX)
    assert tools.replay(BASE, doc)["witness"]["input"] == 3
    doc["payload"]["patch"] = "tampered"
    with pytest.raises(ValueError):
        tools.replay(BASE, doc)


def test_history(tmp_path, laboratory):
    import subprocess

    from akuma.lab import tools

    root = tmp_path / "history"
    root.mkdir()

    def git(*args):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "user.name=Lab",
                    "-c",
                    "user.email=test@example.invalid",
                    "-c",
                    "core.autocrlf=false",
                    "-c",
                    "commit.gpgsign=false",
                    *args,
                ],
                cwd=root,
            )
            .decode()
            .strip()
        )

    git("init", "-q")
    commits = []
    for value in (False, True, True):
        (root / "value.py").write_bytes(f"def eligible(x): return {value}\n".encode())
        (root / "test_value.py").write_bytes(BASE["test_value.py"])
        git("add", ".")
        git("commit", "--allow-empty", "-qm", "revision")
        commits.append(git("rev-parse", "HEAD"))
    r = tools.timeline(
        root, commits[0], commits[-1], "test_value.py::test_negative", list(BASE)
    )
    assert r["first_failure"] == commits[1]
    assert git("status", "--porcelain") == ""


def test_ghost_requires_trust():
    from akuma.lab.ghost import ghost

    with pytest.raises(ValueError):
        ghost(None, None, False)


def test_multi_input(laboratory):
    rule = engine.Rule(
        target="cart.total", kind="sum", axes=[[-1, 0, 1], [0, 2], [1, 0]]
    )
    result = engine.counterexample({"cart.py": b"def total(x,y,z): return x+y\n"}, rule)
    assert result["total"] == 12
    assert result["counterexample"]["smallest"]["input"] == [0, 0, 1]
    calls = engine.Rule.model_validate_json(
        '{"target":"cart.label","kind":"calls","calls":[[["x",2,true],"xx"]]}'
    )
    assert (
        engine.counterexample(
            {"cart.py": b"def label(s,n,enabled): return s*n if enabled else ''\n"},
            calls,
        )["verdict"]
        == "PASS"
    )
    with pytest.raises(ValueError):
        engine.Rule(target="cart.total", kind="sum", axes=[list(range(15))] * 2)


@pytest.mark.parametrize(
    ("language", "source"),
    [
        ("go", "set_test.go"),
        ("java", "CartTest.java"),
        ("javascript", "cart.test.js"),
        ("typescript", "cart.test.ts"),
    ],
)
def test_language_runner(language, source, monkeypatch, tmp_path):
    from akuma.lab import languages

    root = tmp_path / "subject"
    root.mkdir()
    (root / source).write_text("// fixture")
    (root / ".env").write_text("excluded")
    calls = []
    monkeypatch.setattr(
        languages.subprocess, "check_output", lambda *a, **kw: IMAGE.encode()
    )

    def transport(argv, cwd, timeout):
        assert argv[-1] == language and IMAGE in argv and "--network=none" in argv
        assert [p.name for p in cwd.iterdir()] == [source]
        if os.name == "posix":
            assert cwd.parent.stat().st_mode & 0o077 == 0
            assert cwd.stat().st_mode & 0o005 == 0o005
            assert (cwd / source).stat().st_mode & 0o004
        assert f"type=bind,src={cwd},dst=/input,readonly" in argv
        compile(argv[-2], "<driver>", "exec")
        calls.append(argv)
        return {"exit_code": 0, "timeout": False}, '{"verdict":"PASS","passed":2}'

    monkeypatch.setattr(languages, "execute", transport)
    assert languages.verify(root, language)["verdict"] == "PASS"
    assert len(calls) == 2
    with pytest.raises(ValueError):
        languages.snapshot(root, "bad")


def test_structured_calls(laboratory):
    rule = engine.Rule.model_validate_json(
        '{"kind":"calls","target":"cart.lookup","calls":[[[{"items":[true,null]},0],true],[[{"items":[true,null]},1],null]]}'
    )
    result = engine.counterexample(
        {"cart.py": b'def lookup(obj,n): return obj["items"][n]\n'}, rule
    )
    assert result["verdict"] == "PASS"
    bad = engine.counterexample(
        {"cart.py": b"def lookup(obj,n): return 1 if n==0 else None\n"}, rule
    )
    assert bad["counterexample"]["smallest"]["input"][1] == 0


def test_ghost_scope(monkeypatch):
    from akuma.lab.ghost import ghost, target

    assert target(site="https://example.org") == "https://example.org/"
    for site in (
        "http://example.org",
        "https://a@example.org",
        "https://example.org/?q=1",
        "https://example.org/app",
    ):
        with pytest.raises(ValueError):
            target(site=site)
    monkeypatch.delenv("AKUMA_GHOST_AUTH", raising=False)
    with pytest.raises(ValueError):
        ghost(None, None, True, port=3000, auth="bearer")


def test_agent_battle(laboratory, tmp_path):
    from akuma.lab.battle import compare

    partial = FIX.replace(b">= 3", b"== 3")
    contest = compare(
        BASE, [("Partial", partial), ("Full", FIX), ("Broken", b"invalid")], RULE
    )
    missed, good, bad = contest["candidates"]
    assert contest["winners"] == ["Full"] and contest["outcome"] == "WINNER"
    assert missed["score"]["tests"] == good["score"]["tests"] == 1
    assert missed["score"]["probes"] < good["score"]["probes"] == contest["probes"]
    assert missed["counterexample"]["smallest"]["input"] == 4
    assert bad["verdict"] == "REJECTED"
    assert "value.py" not in contest["markdown"] and "Partial" in contest["markdown"]
    assert BASE["value.py"].endswith(b"x > 3\n")
    for name, data in BASE.items():
        (tmp_path / name).write_bytes(data)
    (tmp_path / "rule.json").write_text(RULE.model_dump_json())
    (tmp_path / "a.diff").write_bytes(FIX)
    report = tmp_path / "report.json"
    args = [
        "battle",
        str(tmp_path),
        "-c",
        f"One={tmp_path / 'a.diff'}",
        "-c",
        f"Two={tmp_path / 'a.diff'}",
        "--rules",
        str(tmp_path / "rule.json"),
        "--out",
        str(report),
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0 and "TIE" in result.output
    assert json.loads(report.read_text())["winners"] == ["One", "Two"]
    assert CliRunner().invoke(app, args).exit_code == 2


def test_battle_incomplete(monkeypatch):
    from akuma.lab.battle import compare

    monkeypatch.setattr(engine, "image_id", lambda: IMAGE)
    probes = RULE.generate(BASE)[1]

    def trial(files, *args):
        cases = dict.fromkeys(probes, "pass")
        if b"==" in files["value.py"]:
            cases["unexpected"] = "pass"
        return {"cases": cases, "verdict": "PASS"}

    monkeypatch.setattr(engine, "trial", trial)
    contest = compare(BASE, [("A", FIX), ("B", FIX.replace(b">=", b"=="))], RULE)
    assert not contest["winners"] and contest["outcome"] == "INCONCLUSIVE"
    assert contest["candidates"][1]["verdict"] == "INCONCLUSIVE"
    with pytest.raises(ValueError):
        compare(BASE, [("A", FIX), ("a", FIX)], RULE)
    monkeypatch.setattr(
        engine, "trial", lambda *args: {"cases": {}, "verdict": "INCONCLUSIVE"}
    )
    assert not compare(BASE, [("A", FIX), ("B", FIX)], RULE)["winners"]


def test_behavior_coverage():
    from akuma.lab.behavior import build

    before = {
        "cases": {
            "gone": "pass",
            "edge": "fail",
            "old": "pass",
            "still": "fail",
            "same": "pass",
        },
        "verdict": "FAIL",
    }
    after = {
        "cases": {
            "new": "pass",
            "edge": "pass",
            "old": "fail",
            "still": "fail",
            "same": "pass",
        },
        "verdict": "FAIL",
    }
    data = build(
        before,
        {
            "A": after,
            "B": {"verdict": "REJECTED"},
            "C": dict(after, verdict="INCONCLUSIVE"),
        },
    )
    assert data["counts"]["A"] == {
        "fixed": 1,
        "regressed": 1,
        "unverified": 2,
        "still_passing": 1,
        "still_failing": 1,
    }
    assert data["counts"]["B"]["unverified"] == data["counts"]["C"]["unverified"] == 6
    assert data["rows"][0]["case"] == "old"
    assert data["rows"][0]["changes"]["A"] == {"state": "regressed", "after": "fail"}


def test_impact_cli(laboratory, tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    for name, content in BASE.items():
        (root / name).write_bytes(content)
    diff = tmp_path / "proposal.diff"
    diff.write_bytes(FIX.replace(b">= 3", b"== 3"))
    rule = tmp_path / "oracle.json"
    rule.write_text(RULE.model_dump_json())
    out = tmp_path / "impact.json"
    args = ["impact", str(root), str(diff), "--rules", str(rule), "--out", str(out)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 1, result.output
    data = json.loads(out.read_text())
    assert data["verdict"] == "REGRESSION"
    by_input = {r["probe"]["input"]: r for r in data["behavior"]["rows"] if r["probe"]}
    assert by_input[3]["changes"]["Patch"]["state"] == "fixed"
    assert by_input[4]["changes"]["Patch"]["state"] == "regressed"
    assert (
        by_input[4]["probe"]["expected"] is True
        and "subject(4)" in by_input[4]["probe"]["pytest"]
    )
    assert (root / "value.py").read_bytes() == BASE["value.py"]


@pytest.mark.parametrize(
    "body",
    [
        "```python\nfrom value import eligible\nassert eligible(3) == True\n```",
        "eligible should return true for 3.",
    ],
)
def test_issue_cli(laboratory, monkeypatch, tmp_path, body):
    from akuma.lab import issues

    url = "https://github.com/org/repo/issues/3"
    sha = "b" * 40

    def fixture(self, method, path):
        assert method == "GET" and path == "/repos/org/repo/issues/3"
        return {"body": body}

    def download(self, repo, root):
        assert repo == {"name": "org/repo", "branch": sha}
        root.mkdir()
        for k, v in BASE.items():
            (root / k).write_bytes(v)
        return sha, "tree", None

    monkeypatch.setattr(issues.GitHub, "api", fixture)
    monkeypatch.setattr(issues.GitHub, "download", download)
    result = CliRunner().invoke(app, ["issue", url, "--revision", sha])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert apply(BASE, data["patch"].encode()) == apply(BASE, FIX)
    assert data["source"]["sha"] == sha
    assert data["behavior"]["counts"]["Fix"]["fixed"] == 1
    assert len(data["before"]["runs"]) == len(data["after"]["runs"]) == 2
    assert "subject(3)" in data["pytest"]
    wrong = issues.extract(
        "```py\nfrom value import eligible\nassert eligible(2) == False\n```"
    )
    assert issues.reproduce(BASE, wrong, {})["verdict"] == "NOT_REPRODUCED"


@pytest.mark.parametrize(
    "statement",
    [
        "assert eligible(x) == 1",
        "assert eligible(2) == unknown()",
        "assert eligible(3) == True\nprint(123)",
        "assert eligible(1+1) == True",
        "assert other(1) == 2",
        "assert eligible(1) == 1\nassert eligible(1) == 2",
    ],
)
def test_issue_requires_literals(statement):
    from akuma.lab import issues

    with pytest.raises(issues.Problem):
        issues.extract("```python\nfrom value import eligible\n" + statement + "\n```")


def test_issue_gates(monkeypatch):
    from akuma.lab import issues

    with pytest.raises(issues.Problem):
        issues.remote("https://example.org/org/repo/issues/2")
    monkeypatch.setattr(issues.GitHub, "api", lambda *a: {"pull_request": {}})
    with pytest.raises(issues.Problem, match="PR Judge"):
        issues.remote("https://github.com/org/repo/issues/1")
    monkeypatch.setattr(engine, "image_id", lambda: IMAGE)
    sample = {"pricing.py": b"def ships_free(n): return n > 500\n"}
    rule = issues.extract(issues.SAMPLE)
    monkeypatch.setattr(
        engine,
        "trial",
        lambda *a: {"cases": {}, "verdict": "FAIL", "counterexample": {"first": 500}},
    )
    assert "independent" in issues.reproduce(sample, rule, {})["reason"]
    monkeypatch.setattr(
        engine, "trial", lambda *a: {"cases": {}, "verdict": "INCONCLUSIVE"}
    )
    assert issues.reproduce(sample, rule, {})["verdict"] == "INCONCLUSIVE"


def test_english_cli(laboratory, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    for path, data in BASE.items():
        (root / path).write_bytes(data)
    result = CliRunner().invoke(
        app,
        [
            "describe",
            str(root),
            "Fails on the boundary.\neligible should return true for 3.",
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["source"]["path"] == "value.py" and data["source"]["line"] == 1
    assert data["verdict"] == "PASS" and "subject(3)" in data["pytest"]
    assert apply(BASE, data["patch"].encode()) == apply(BASE, FIX)
    assert (root / "value.py").read_bytes() == BASE["value.py"]


def test_english_resolution():
    from akuma.lab import english

    files = {
        "pricing.py": b"def ships_free(n): return n>500\n",
        "tests/test_copy.py": b"def ships_free(n): pass",
    }
    rule, location = english.resolve(files, english.SAMPLE)
    assert rule.calls == [([500], True), ([501], True)]
    assert location["examples"] == 2
    files["other.py"] = files["pricing.py"]
    with pytest.raises(english.Problem, match="Multiple"):
        english.resolve(files, english.SAMPLE)
    rule, _ = english.resolve(files, "pricing.ships_free(500) should return true.")
    assert rule.target == "pricing.ships_free"
    rule, _ = english.resolve(
        {"tools.py": b"def singularize(word, flag=False): pass"},
        'Expected: singularize should return "box" for "boxes".',
    )
    assert rule.calls == [(["boxes"], "box")]


@pytest.mark.parametrize(
    "report",
    [
        "eligible should return true for mystery()",
        "eligible should return true for 3.\neligible should return false for 3.",
        "eligible should return true for 3.\nother should return true for 3.",
        "eligible should return true for 3 unless disabled",
        "eligible is broken",
        "missing should return true for 3.",
        "eligible should return true for 3.\n```sh\nfoo\n```",
    ],
)
def test_english_rejects_uncertain_reports(report):
    from akuma.lab import english

    with pytest.raises(english.Problem):
        english.resolve(BASE, report)


def test_issue_joint_repair(laboratory):
    from akuma.lab import issues

    files = {
        "booking.py": b"from policy import valid as allowed\ndef book(n):\n    return n > 1 and allowed(n)\n",
        "policy.py": b"def valid(n):\n    return n < 5\n",
        "unrelated.py": b"def valid(n): return n > 1\n",
        "test_booking.py": b"from booking import book\ndef test_outside(): assert not book(0) and not book(6)\ndef test_inside(): assert book(3)\n",
    }
    report = issues.describe(
        files, "book should return true for 1.\nbook should return true for 5."
    )
    assert report["attempts"] == ["FAIL", "FAIL", "PASS"]
    a, b, both = report["experiments"]
    assert a["failed"] == b["fixed"] and b["failed"] == a["fixed"]
    assert both["sites"] == a["sites"] + b["sites"]
    assert b["sites"][0]["chain"] == ["booking.book", "policy.valid"]
    assert all(len(x["runs"]) == 2 for x in (a, b, both))
    patched = apply(files, report["patch"].encode())
    assert b">= 1" in patched["booking.py"] and b"<= 5" in patched["policy.py"]
    assert patched["unrelated.py"] == files["unrelated.py"]


def test_linked_calls_exclude_shadowed_nested_and_tests():
    from akuma.lab.links import paths

    files = {
        "pkg/api.py": b"from . import helper as util\nfrom .helper import invalid\nfrom tests.fake import skip\ndef run(invalid):\n def nested(): return util.other()\n return util.work(invalid()) and skip()\n",
        "pkg/helper.py": b"from .api import run\ndef work(n): return run(n)\ndef invalid(): pass\ndef other(): pass\n",
        "tests/fake.py": b"def skip(): pass\n",
    }
    assert [chain for _, _, chain in paths(files, "pkg.api.run")] == [
        ("pkg.api.run",),
        ("pkg.api.run", "pkg.helper.work"),
    ]


@pytest.mark.parametrize("bad", ["drift", "unstable", "regression"])
def test_no_joint_repair_after_bad_control(monkeypatch, bad):
    from akuma.lab import issues

    files = {
        "a.py": b"from b import valid\ndef check(n): return n>1 and valid(n)\n",
        "b.py": b"def valid(n): return n<5\n",
    }
    monkeypatch.setattr(engine, "image_id", lambda: IMAGE)
    calls = []

    def trial(snapshot, image, rule):
        calls.append(snapshot)
        probe = next(iter(rule.generate(snapshot)[1]))
        result = {
            "cases": {probe: "fail", "test_old": "pass"},
            "runs": [],
            "snapshot": "test",
            "counterexample": {"first": 1},
            "verdict": "FAIL",
        }
        if len(calls) == 2:
            if bad == "drift":
                result["cases"]["new"] = "pass"
            elif bad == "unstable":
                result["verdict"] = "INCONCLUSIVE"
            else:
                result["cases"]["test_old"] = "fail"
        return result

    monkeypatch.setattr(engine, "trial", trial)
    report = issues.describe(files, "check should return true for 1.")
    assert (
        len(calls) == 3 and report["verdict"] == "REPRODUCED" and "patch" not in report
    )


def test_issue_ai_context(laboratory, monkeypatch):
    from akuma.lab import context, issues

    files = {
        "booking.py": b"from start import lower\nfrom end import upper\ndef book(n): return lower(n) and upper(n)\n",
        "start.py": b"def lower(n): return n > 1\ndef unrelated(): return 'private'\n",
        "end.py": b"def upper(n): return n < 5\n",
        "other.py": b"def hidden(n): return 0\n",
        "test_book.py": b"from booking import book\ndef test_limits(): assert not book(0) and not book(6)\n",
    }

    def complete(self, request, timeout, schema):
        assert self.local and self.model == "fixture"
        prompt = request["messages"][1]["content"]
        assert (
            "private" not in prompt
            and "hidden" not in prompt
            and "test_limits" not in prompt
        )
        data = json.loads(prompt)
        assert (
            data["examples"] == [[[1], True], [[5], True]] and len(data["failed"]) == 2
        )
        assert not data["functions"][0]["editable"]
        return schema.model_validate(
            {
                "edits": [
                    {"function": "start.lower", "expression": "n >= 1"},
                    {"function": "end.upper", "expression": "n <= 5"},
                ]
            }
        )

    monkeypatch.setattr(context.Chat, "complete", complete)
    result = issues.describe(
        files,
        "book should return true for 1.\nbook should return true for 5.",
        model="fixture",
    )
    assert result["verdict"] == "PASS" and result["attempts"] == [
        "FAIL",
        "FAIL",
        "PASS",
    ]
    assert result["inference"]["functions"] == [
        "booking.book",
        "start.lower",
        "end.upper",
    ]
    assert files["start.py"].startswith(b"def lower(n): return n > 1")


@pytest.mark.parametrize(
    "expression",
    [
        "print(x)",
        "x.name",
        "[x]",
        "x ** 3",
        "True",
        "unknown + 2",
        "x > 3",
        "x + 123456789",
        "x; pass",
    ],
)
def test_model_edit_limits(expression):
    from akuma.lab import context

    _, scope = context.collect(BASE, RULE, {"cases": {}})
    with pytest.raises((ValueError, SyntaxError)):
        context.patch(
            BASE, scope, context.Edit(function="value.eligible", expression=expression)
        )


def test_issue_model_unavailable(laboratory, monkeypatch):
    from akuma.lab import context, issues

    def down(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(context.Chat, "complete", down)
    report = issues.describe(
        BASE, "eligible should return true for 3.", model="fixture"
    )
    assert report["inference"]["status"] == "UNAVAILABLE_OR_INVALID"
    assert (
        report["verdict"] == "REPRODUCED"
        and "patch" not in report
        and not report["attempts"]
    )
    with pytest.raises(issues.Problem):
        issues.reproduce(BASE, RULE, {}, model="fixture", candidate=FIX.decode())


def test_single_model_scope(monkeypatch):
    from akuma.lab import context

    answer = "return x >= 3"

    def complete(self, request, timeout, schema):
        assert schema is context.Single
        return schema(expression=answer)

    monkeypatch.setattr(context.Chat, "complete", complete)
    plans, info = context.propose(BASE, RULE, {"cases": {}}, "fixture")
    assert info["status"] == "PROPOSED" and apply(BASE, plans[0][0].encode()) == apply(
        BASE, FIX
    )
    answer = "call(x)"
    plans, info = context.propose(BASE, RULE, {"cases": {}}, "fixture")
    assert not plans and info["reason"] == "unsupported expression"


def test_local_operator_selection(monkeypatch):
    from akuma.lab import context

    files = {"value.py": b"def eligible(x): return x + 3\n"}
    rule = engine.Rule(target="value.eligible", kind="calls", calls=[([4], 12)])

    def complete(self, request, timeout, schema):
        choices = json.loads(request["messages"][1]["content"])["choices"]
        assert schema.model_json_schema()["properties"]["expression"]["enum"] == choices
        assert "x + 3" not in choices and len(choices) == 5
        with pytest.raises(ValueError):
            schema(expression="other(x)")
        return schema(expression="x * 3")

    monkeypatch.setattr(context.Chat, "complete", complete)
    plans, info = context.propose(files, rule, {"cases": {}}, "fixture")
    assert info["strategy"] == "operator_selection"
    assert (
        apply(files, plans[0][0].encode())["value.py"]
        == b"def eligible(x): return x * 3\n"
    )


def test_ai_retry_after_regression(laboratory, monkeypatch):
    from akuma.lab import context, issues

    requests = []

    def complete(self, request, timeout, schema):
        payload = json.loads(request["messages"][1]["content"])
        requests.append(payload)
        if len(requests) == 1:
            assert "previous_attempts" not in payload
            return schema(expression="x >= 2")
        feedback = payload["previous_attempts"][0]
        assert feedback["fixed_count"] == 1
        assert feedback["regressions"] == ["test_value.py::test_negative"]
        assert feedback["edits"] == [
            {"function": "value.eligible", "expression": "x >= 2"}
        ]
        return schema(expression="x >= 3")

    monkeypatch.setattr(context.Chat, "complete", complete)
    result = issues.describe(
        BASE, "eligible should return true for 3.", model="fixture"
    )
    assert result["attempts"] == ["FAIL", "PASS"]
    assert [e["round"] for e in result["experiments"]] == [1, 2]
    assert len(result["inference"]["rounds"]) == len(requests) == 2
    assert apply(BASE, result["patch"].encode()) == apply(BASE, FIX)
    assert all(len(e["runs"]) == 2 for e in result["experiments"])


@pytest.mark.parametrize(
    "mode,count", [("duplicate", 1), ("unstable", 1), ("drift", 1), ("budget", 3)]
)
def test_ai_retry_stops(monkeypatch, mode, count):
    from akuma.lab import context, issues

    calls = []

    def complete(self, request, timeout, schema):
        payload = json.loads(request["messages"][1]["content"])
        if calls:
            assert payload["previous_attempts"][-1]["failed_examples"] == [1]
        calls.append(payload)
        return schema(
            expression="x > 9" if mode == "duplicate" else f"x > {4 + len(calls)}"
        )

    def trial(files, image, rule):
        key = next(iter(rule.generate(files)[1]))
        cases = {key: "fail", "test_old": "pass"}
        changed = files != BASE
        if changed and mode == "drift":
            cases["extra"] = "pass"
        return {
            "cases": cases,
            "verdict": "INCONCLUSIVE" if changed and mode == "unstable" else "FAIL",
            "counterexample": {"first": 3},
            "snapshot": "test",
            "runs": [],
        }

    monkeypatch.setattr(context.Chat, "complete", complete)
    monkeypatch.setattr(engine, "image_id", lambda: IMAGE)
    monkeypatch.setattr(engine, "trial", trial)
    report = issues.describe(
        BASE, "eligible should return true for 3.", model="fixture"
    )
    assert len(report["attempts"]) == count
    assert len(calls) == (2 if mode == "duplicate" else count)
    assert report["verdict"] == "REPRODUCED" and "patch" not in report


def test_local_memory_cli(laboratory, monkeypatch, tmp_path):
    from akuma.lab import context

    root = tmp_path / "repo"
    root.mkdir()
    for path, data in BASE.items():
        (root / path).write_bytes(data)
    calls = []

    def complete(self, request, timeout, schema):
        calls.append(request)
        return schema(expression="x >= 3")

    monkeypatch.setattr(context.Chat, "complete", complete)
    args = [
        "describe",
        str(root),
        "eligible should return true for 3.",
        "--model",
        "fixture",
        "--memory",
    ]
    first, second = [json.loads(CliRunner().invoke(app, args).output) for _ in range(2)]
    assert len(calls) == 1 and first["memory"]["lookup"] == "miss"
    assert second["memory"]["lookup"] == "candidate" and "inference" not in second
    assert second["verdict"] == "PASS" and first["patch"] == second["patch"]
    assert second["experiments"][0]["recalled"]
    assert first["after"]["runs"][0]["id"] != second["after"]["runs"][0]["id"]
    for extra, key, count in [
        ([], "stored", 1),
        (["--clear"], "cleared", 1),
        ([], "stored", 0),
    ]:
        assert json.loads(
            CliRunner().invoke(app, ["repair-memory", *extra]).output
        ) == {key: count}
    assert (root / "value.py").read_bytes() == BASE["value.py"]


def test_memory_scope_validation_and_failure(monkeypatch, tmp_path):
    from akuma.lab import memory

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    before = {"snapshot": "original", "cases": {"test_old": "pass"}}
    store = memory.History("repo", RULE, IMAGE, before)
    site = {"chain": ["value.eligible"], "expression": "x >= 3"}
    store.save([site], False)
    assert not store.recall(BASE, RULE, before)
    assert store.report["prior_failures"] == 1
    for other in [
        memory.History("different", RULE, IMAGE, before),
        memory.History("repo", RULE, IMAGE, {**before, "snapshot": "modified"}),
        memory.History("repo", RULE, IMAGE, {**before, "cases": {"test_old": "fail"}}),
        memory.History("repo", RULE, "other", before),
        memory.History("repo", RULE.model_copy(update={"boundary": 4}), IMAGE, before),
    ]:
        assert not other.recall(BASE, RULE, before) and not other.failed
    with memory.database() as db:
        db.execute(
            "UPDATE proposals SET passed=1,recipe=?",
            ('{"edits":[{"function":"value.eligible","expression":"bad(x)"}]}',),
        )
    assert not memory.History("repo", RULE, IMAGE, before).recall(BASE, RULE, before)


def test_memory_never_trusts_prior_success(monkeypatch, tmp_path):
    from akuma.lab import context, issues, memory

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    rule = engine.Rule(target="value.eligible", kind="calls", calls=[([3], True)])
    probe = next(iter(rule.generate(BASE)[1]))
    before = {
        "snapshot": "same",
        "cases": {probe: "fail", "old": "pass"},
        "counterexample": {"first": 3},
        "verdict": "FAIL",
        "runs": [],
    }
    history = memory.History("repo", rule, IMAGE, before)
    history.save([{"chain": ["value.eligible"], "expression": "x >= 3"}], True)
    monkeypatch.setattr(engine, "image_id", lambda: IMAGE)
    monkeypatch.setattr(engine, "trial", lambda *args: before)
    monkeypatch.setattr(
        context.Chat, "complete", lambda *a, **kw: kw["schema"](expression="x >= 3")
    )
    result = issues.reproduce(BASE, rule, {}, model="fixture", repository="repo")
    assert result["verdict"] == "REPRODUCED" and result["attempts"] == ["FAIL"]
    assert "patch" not in result
    again = issues.reproduce(BASE, rule, {}, model="fixture", repository="repo")
    assert again["memory"]["skipped"] == 1 and not again["attempts"]


def test_structural_memory_replay(laboratory, monkeypatch):
    from akuma.lab import context, issues

    calls = []

    def complete(self, request, timeout, schema):
        calls.append(request)
        return schema(expression="x >= 3")

    monkeypatch.setattr(context.Chat, "complete", complete)
    original = issues.describe(
        BASE, "eligible should return true for 3.", model="stub", repository="project"
    )
    assert original["verdict"] == "PASS"
    changed = {
        "plans.py": b"# renamed\ndef qualifies(age):\n    return age > 3\n",
        "test_plans.py": b"from plans import qualifies\ndef test_new(): assert qualifies(4) and not qualifies(2)\n",
    }
    result = issues.describe(
        changed,
        "qualifies should return true for 3.",
        model="stub",
        repository="project",
    )
    assert result["memory"]["lookup"] == "structural" and "inference" not in result
    assert result["verdict"] == "PASS" and "age >= 3" in result["patch"]
    assert result["before"]["snapshot"] != original["before"]["snapshot"]
    assert len(calls) == 1 and len(result["after"]["runs"]) == 2


def test_memory_pattern_guards(tmp_path, monkeypatch):
    from akuma.lab import memory

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))

    def lookup(source=BASE, repo="repo", image=IMAGE, rule=RULE, revision="new"):
        before = {"snapshot": revision, "cases": {"test": "fail"}}
        h = memory.History(repo, rule, image, before)
        return h, h.recall(source, rule, before)

    def save(h, expr, passed=True):
        h.save([{"chain": ["value.eligible"], "expression": expr}], passed)

    h, _ = lookup(revision="first")
    save(h, "x >= 3")
    assert lookup()[1]
    for kwargs in [
        {"repo": "different"},
        {"image": "other"},
        {"rule": RULE.model_copy(update={"boundary": 4})},
    ]:
        assert not lookup(**kwargs)[1]
    for expression in ["x > 4", "x < 3", "limit > 3", "x + 1 > 3"]:
        assert not lookup(
            {"value.py": f"def eligible(x): return {expression}\n".encode()}
        )[1]
    save(lookup(revision="rejected")[0], "x >= 3", False)
    rejected, plans = lookup(revision="rejected")
    assert not plans and rejected.report["pattern"] == "previously_failed"
    save(lookup(revision="second")[0], "x > 2")
    ambiguous, plans = lookup()
    assert not plans and ambiguous.report["pattern"] == "ambiguous"
    assert lookup(revision="first")[0].report["lookup"] == "candidate"
    memory.manage(clear=True)
    with memory.database() as db:
        assert not db.execute("SELECT * FROM patterns").fetchall()


def test_pattern_wrapper_renames(tmp_path, monkeypatch):
    from akuma.lab import memory

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))

    def recall(names):
        outer, inner, arg = names
        files = {
            "api.py": f"from helper import {inner}\ndef {outer}({arg}): return {inner}({arg})\n".encode(),
            "helper.py": f"def {inner}({arg}): return {arg} + 2\n".encode(),
        }
        before = {"snapshot": outer, "cases": {"test": "fail"}}
        rule = engine.Rule(target="api." + outer, kind="calls", calls=[([5], 10)])
        h = memory.History("repo", rule, IMAGE, before)
        return h, h.recall(files, rule, before)

    h, _ = recall(("total", "double_price", "price"))
    h.save(
        [{"chain": ["api.total", "helper.double_price"], "expression": "price * 2"}],
        True,
    )
    next_run, plans = recall(("amount", "twice", "cost"))
    assert next_run.report["lookup"] == "structural"
    assert "cost * 2" in plans[0][0]


def test_full_source_duel_cli(laboratory, tmp_path):
    for name, raw in BASE.items():
        (tmp_path / name).write_bytes(raw)
    bundle = tmp_path / "duel.json"
    data = {
        "format": "akuma-source-1",
        "path": "value.py",
        "requirement": "eligible should return true for 3.\neligible should return true for 4.",
        "candidates": [
            "def eligible(x): return x == 3",
            "def eligible(x): return x >= 3\r\n",
        ],
    }
    bundle.write_text(json.dumps(data))
    args = ["duel", str(bundle), "--base", str(tmp_path)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["winners"] == ["B"]
    assert report["candidates"][0]["counterexample"]["smallest"]["input"] == [4]
    assert report["candidates"][1]["score"] == {"tests": 1, "probes": 2}
    assert (tmp_path / "value.py").read_bytes() == BASE["value.py"]
    for path in ("test_value.py", "../value.py", "missing.py"):
        bundle.write_text(json.dumps({**data, "path": path}))
        assert CliRunner().invoke(app, args).exit_code == 2


def test_pull_request_duels_freeze_tests(laboratory, monkeypatch):
    from akuma.lab import duel

    urls = ["https://github.com/org/project/pull/" + str(i) for i in [1, 2]]
    proposed = {**apply(BASE, FIX), "test_value.py": b"def test_fake(): assert False\n"}
    partial = {**BASE, "value.py": b"def eligible(x): return x==3\n"}

    def fetch(url, include, allow_token):
        return (
            BASE,
            proposed if url == urls[0] else partial,
            {"base_sha": "b" * 40, "url": url},
        )

    monkeypatch.setattr(judge, "remote", fetch)
    report = duel.pull_requests(urls, RULE.model_dump_json())
    assert report["winners"] == ["A"]
    assert report["candidates"][0]["ignored_test_changes"] == ["test_value.py"]
    assert report["tests"] == 1 and report["pull_requests"][1]["url"] == urls[1]
    with pytest.raises(duel.Problem):
        duel.pull_requests([urls[0], urls[0] + "/"], "")
    with pytest.raises(duel.Problem):
        duel.pull_requests([urls[0], urls[1].replace("org/", "other/")], "")
    monkeypatch.setattr(
        judge,
        "remote",
        lambda url, *a, **kw: (BASE, proposed, {"base_sha": url[-1] * 40}),
    )
    with pytest.raises(duel.Problem):
        duel.pull_requests(urls, "")
