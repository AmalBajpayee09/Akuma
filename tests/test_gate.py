import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "results.xml").write_text('<testsuite><testcase name="a"/></testsuite>')
    (tmp_path / "price.py").write_text("raise Exception('no imports')")
    (tmp_path / "test_price.py").write_text("import price")
    (tmp_path / "change.diff").write_bytes(Path("examples/inclusive.diff").read_bytes())
    (tmp_path / "coverage.json").write_text(
        '{"totals":{"covered_lines":2,"missing_lines":1,"num_statements":3,"percent_covered":100}}'
    )
    (tmp_path / "app.js").touch()
    (tmp_path / "lint.json").write_text(
        '[{"filePath":"app.js","messages":[{"severity":1,"ruleId":"no-console","line":2}]}]'
    )
    return tmp_path


def gate(repo, *args, code=0, tests=True):
    cmd = ["gate", "--repo", str(repo), "--json"]
    if tests:
        cmd.extend(["--report", "junit:results.xml"])
    result = CliRunner().invoke(app, [*cmd, *args])
    assert result.exit_code == code, (result.output, result.exception)
    obj = json.loads(result.stdout)
    assert obj["status"] == ["met", "failed", "blocked"][code]
    assert obj["executed"] is False
    return obj


@pytest.mark.parametrize("value,code", [(0, 0), (66, 0), (67, 1), (100, 1)])
def test_threshold(repo, value, code):
    obj = gate(
        repo, "--coverage", "coverage.json", "--min-coverage", str(value), code=code
    )
    assert obj["coverage"]["covered"] == 2
    assert obj["coverage"]["freshness"] == "unknown"


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        "not-json",
        "[]",
        '{"totals":null}',
        '{"totals":{"num_statements":1,"missing_lines":1,"covered_lines":1}}',
        '{"totals":{"num_statements":0,"missing_lines":0,"covered_lines":0}}',
        '{"totals":{"num_statements":1,"missing_lines":0,"covered_lines":true}}',
        '{"totals":{"num_statements":1,"missing_lines":0,"covered_lines":0,"covered_lines":1}}',
    ],
)
def test_invalid_coverage(repo, raw):
    (repo / "coverage.json").write_text(raw)
    gate(repo, "--coverage", "coverage.json", code=2)


@pytest.mark.parametrize(
    "args",
    [
        ["--min-coverage", "0"],
        ["--max-warnings", "1"],
        ["--fail-on-change"],
        ["--coverage", "../outside"],
        ["--diff", "missing"],
    ],
)
def test_required_inputs(repo, args):
    assert gate(repo, *args, code=2)["blocked"]


def test_no_tests(repo):
    gate(repo, code=2, tests=False)
    gate(repo, "--report", "eslint:lint.json", code=2, tests=False)


@pytest.mark.parametrize("tag,code", [("failure", 1), ("error", 1), ("skipped", 2)])
def test_outcomes(repo, tag, code):
    (repo / "results.xml").write_text(
        f'<testsuite><testcase name="case"><{tag}>private output</{tag}></testcase></testsuite>'
    )
    data = gate(repo, code=code)
    assert "private output" not in str(data)
    assert data["counts"] == {tag: 1}


def test_warning_budget(repo):
    args = ["--report", "eslint:lint.json", "--max-warnings"]
    gate(repo, *args, "0", code=1)
    assert gate(repo, *args, "1")["counts"] == {"warning": 1, "passed": 1}


def test_lens(repo):
    args = ["--changed", "price.py", "--diff", "change.diff"]
    data = gate(repo, *args)
    assert data["boundaries"]["findings"][0]["input"] == 500
    assert data["check"]["impact"]["packages"] == ["."]
    assert data["review"]
    gate(repo, *args, "--fail-on-change", code=1)
    with (repo / "change.diff").open("a") as stream:
        stream.write("\n@@ -1 +1 @@\n-removed\n")
    gate(repo, *args, code=2)


def test_markdown(repo):
    path = repo / "review.md"
    args = [
        "gate",
        "--repo",
        str(repo),
        "--report",
        "junit:results.xml",
        "--diff",
        "change.diff",
        "--report",
        "eslint:lint.json",
        "--max-warnings",
        "1",
        "--coverage",
        "coverage.json",
        "--min-coverage",
        "66",
        "--changed",
        "price.py",
        "--out",
        str(path),
    ]
    runner = CliRunner()
    result = runner.invoke(app, args)
    assert result.exit_code == 0
    text = path.read_text(encoding="utf-8")
    assert (
        "app.js:2 no-console" in text and "66.67%" in text and "Python impact" in text
    )
    assert "500" in text and "freshness unknown" in text
    assert runner.invoke(app, args).exit_code == 2
    assert path.read_text(encoding="utf-8") == text


def test_blocked_precedence(repo):
    (repo / "results.xml").write_text(
        '<testsuite><testcase name="a"><failure/></testcase></testsuite>'
    )
    data = gate(repo, "--min-coverage", "70", code=2)
    assert data["failed"] and data["blocked"]
