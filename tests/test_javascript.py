import json

import pytest
from typer.testing import CliRunner

from akuma.intelligence.check import build_plan
from akuma.interfaces.cli import app


@pytest.mark.parametrize(
    "manager,lock",
    [
        ("npm", "package-lock.json"),
        ("pnpm", "pnpm-lock.yaml"),
        ("yarn", "yarn.lock"),
        ("bun", "bun.lockb"),
        ("bun", "bun.lock"),
    ],
)
def test_nested(tmp_path, manager, lock):
    (tmp_path / lock).touch()
    sub = tmp_path / "app"
    sub.mkdir()
    (sub / "package.json").write_text(
        json.dumps(
            {
                "dependencies": {"next": "*", "react": "*"},
                "scripts": {"test": "vitest run"},
            }
        )
    )
    assert build_plan(tmp_path, [], [])["javascript"] == [
        {
            "package": "app",
            "managers": [manager],
            "frameworks": ["React", "Next.js"],
            "runners": ["vitest"],
            "test_script": True,
            "report_commands": [
                "vitest run --reporter=json --outputFile=vitest-results.json"
            ],
        }
    ]


@pytest.fixture
def report():
    return {
        "success": True,
        "numTotalTests": 1,
        "numPassedTests": 1,
        "numFailedTests": 0,
        "testResults": [
            {
                "status": "passed",
                "assertionResults": [
                    {
                        "fullName": "math",
                        "status": "passed",
                        "failureMessages": ["PRIVATE"],
                    }
                ],
            }
        ],
    }


def run(root, tool, data, cmd="check"):
    (root / "result.json").write_text(json.dumps(data))
    result = CliRunner().invoke(
        app, [cmd, "--repo", str(root), "--report", tool + ":result.json", "--json"]
    )
    assert "PRIVATE" not in result.output
    return result.exit_code, json.loads(result.output)


@pytest.mark.parametrize("tool", ["jest", "vitest"])
@pytest.mark.parametrize("cmd", ["gate", "check"])
def test_reports(tmp_path, tool, cmd, report):
    assert run(tmp_path, tool, report, cmd)[0] == 0
    report.update(success=False, numPassedTests=0, numFailedTests=1)
    suite = report["testResults"][0]
    suite["status"] = "failed"
    suite["assertionResults"][0]["status"] = "failed"
    assert run(tmp_path, tool, report, cmd)[0] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"numTotalTests": 2},
        {"numPassedTests": True},
        {"testResults": []},
        {"success": None},
    ],
)
def test_invalid(tmp_path, report, change):
    assert run(tmp_path, "jest", report | change)[0] == 2


def test_only_skips(tmp_path, report):
    report["numPassedTests"] = 0
    report["testResults"][0]["assertionResults"][0]["status"] = "pending"
    assert run(tmp_path, "vitest", report, "gate")[0] == 2


def test_suite_error(tmp_path, report):
    report["testResults"][0]["status"] = "failed"
    assert run(tmp_path, "jest", report, "gate")[0] == 1


def test_snapshot_failure(tmp_path, report):
    report["success"] = False
    assert run(tmp_path, "jest", report, "gate")[0] == 1
