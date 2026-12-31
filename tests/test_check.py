import json
from hashlib import sha256

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app


def run(root, *args, code=0):
    response = CliRunner().invoke(app, ["check", "--repo", str(root), "--json", *args])
    assert response.exit_code == code, (response.output, response.exception)
    result = json.loads(response.stdout)
    assert result["executed"] is False
    return result


def test_plan(tmp_path):
    (tmp_path / "test_price.py").write_text("import price")
    (tmp_path / "price.py").write_text("open('touched','w').close()")
    (tmp_path / "package.json").write_text('{"scripts":{"test":"exit 1"}}')
    result = run(tmp_path, "--plan", "--changed", "price.py")
    assert result["plan"] == ["npm", "pytest"]
    assert result["impact"]["packages"] == ["."]
    assert result["status"] == "planned"
    assert not (tmp_path / "touched").exists()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_eslint(tmp_path, level):
    src = tmp_path / "app.js"
    src.touch()
    messages = (
        [
            {
                "severity": level,
                "line": 3,
                "ruleId": "no-console",
                "message": "sensitive text",
            }
        ]
        if level
        else []
    )
    data = json.dumps([{"filePath": str(src), "messages": messages}]).encode()
    (tmp_path / "lint.json").write_bytes(data)
    result = run(tmp_path, "--report", "eslint:lint.json", code=int(level == 2))
    report = result["reports"][0]
    assert report["sha256"] == sha256(data).hexdigest()
    assert "sensitive text" not in str(result)
    assert report["provenance"] == "external"
    if level:
        assert report["findings"][0]["path"] == "app.js"
    else:
        assert result["status"] == "unverified"


def test_junit(tmp_path):
    xml = """<testsuites><testsuite tests="4" failures="1" errors="1" skipped="1">
    <testcase name="a"/><testcase name="b"><failure>secret</failure></testcase>
    <testcase name="c"><error/></testcase><testcase name="d"><skipped/></testcase>
    </testsuite></testsuites>"""
    (tmp_path / "test.xml").write_text(xml)
    result = run(tmp_path, "--report", "junit:test.xml", code=1)
    assert "secret" not in str(result)
    assert [x["state"] for x in result["reports"][0]["findings"]] == [
        "passed",
        "failure",
        "error",
        "skipped",
    ]


@pytest.mark.parametrize(
    "xml",
    [
        "",
        "<oops",
        "<testsuite/>",
        "<!DOCTYPE x><testsuite/>",
        '<testsuite tests="2"><testcase name="a"/></testsuite>',
        '<testsuite><testcase name="a"/><testcase name="a"/></testsuite>',
        '<testsuite><testcase name="a"><unknown/></testcase></testsuite>',
    ],
)
def test_bad_xml(tmp_path, xml):
    (tmp_path / "bad.xml").write_text(xml)
    assert run(tmp_path, "--report", "junit:bad.xml", code=2)["status"] == "blocked"


@pytest.mark.parametrize(
    "content",
    [
        "[]",
        "{}",
        "[1]",
        '[{"filePath":"../app.js","messages":[]}]',
        '[{"filePath":"app.js","messages":[{"severity":true}]}]',
        '[{"filePath":"app.js","messages":[],"errorCount":1}]',
        "oversize",
    ],
)
def test_bad_json(tmp_path, content):
    (tmp_path / "app.js").touch()
    if content == "oversize":
        content = " " * 2_000_001
    (tmp_path / "r").write_text(content)
    run(tmp_path, "--report", "eslint:r", code=2)


def test_paths(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "outside").write_text('<testsuite><testcase name="ok"/></testsuite>')
    for spec in ("junit:../outside", "eslint:missing", "other:report"):
        run(root, "--report", spec, code=2)
    try:
        (root / "alias").symlink_to(tmp_path / "outside")
    except OSError:
        pytest.skip("symlinks unavailable")
    run(root, "--report", "junit:alias", code=2)
