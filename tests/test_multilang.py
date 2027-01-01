import json

import pytest
from typer.testing import CliRunner

from akuma.intelligence.check import build_plan
from akuma.interfaces.cli import app


@pytest.mark.parametrize(
    "manifest,source,language,token,label",
    [
        ("pom.xml", "App.java", "Java", "spring-boot", "Spring Boot"),
        ("build.gradle.kts", "App.kt", "Kotlin", "org.junit", "JUnit"),
        ("build.gradle", "Test.java", "Java", "junit", "JUnit"),
        ("go.mod", "demo_test.go", "Go", "", "Go testing"),
        ("Cargo.toml", "lib.rs", "Rust", "#[test]", "Rust test"),
        ("CMakeLists.txt", "lib.cpp", "C++", "gtest", "GoogleTest"),
        ("CMakeLists.txt", "lib.c", "C", "enable_testing()", "CTest"),
        ("tests.csproj", "App.cs", "C#", "xunit", "xUnit"),
        ("tests.sln", "App.cs", "C#", "nunit", "NUnit"),
        ("tests.slnx", "App.cs", "C#", "MSTest", "MSTest"),
    ],
)
def test_projects(tmp_path, manifest, source, language, token, label):
    folder = tmp_path / "sub"
    folder.mkdir()
    (folder / manifest).write_text(token)
    (folder / source).touch()
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "pom.xml").touch()
    plans = build_plan(tmp_path, [], [])["projects"]
    assert len(plans) == 1
    project = plans[0]
    assert project["root"] == "sub" and project["languages"] == [language]
    assert label in project["signals"] and project["commands"]


def run(root, tool, body, cmd="check"):
    (root / "results.txt").write_text(body)
    result = CliRunner().invoke(
        app, [cmd, "--repo", str(root), "--report", tool + ":results.txt", "--json"]
    )
    assert "PRIVATE" not in result.output
    return result.exit_code


def stream(status):
    return "\n".join(
        json.dumps({"Package": "pkg", "Action": a, "Test": t, "Output": "PRIVATE"})
        for a, t in [
            ("start", ""),
            ("run", "TestX"),
            ("output", "TestX"),
            (status, "TestX"),
            ("fail" if status == "fail" else "pass", ""),
        ]
    )


@pytest.mark.parametrize(
    "status,expected", [("pass", 0), ("fail", 1), ("skip", 2), ("unknown", 2)]
)
def test_go(tmp_path, status, expected):
    assert run(tmp_path, "go-json", stream(status), "gate") == expected


def test_truncated(tmp_path):
    assert run(tmp_path, "go-json", stream("pass").rsplit("\n", 1)[0]) == 2


def test_package_failure(tmp_path):
    events = stream("pass").splitlines()
    events[-1] = events[-1].replace('"pass"', '"fail"')
    assert run(tmp_path, "go-json", "\n".join(events)) == 1


def trx(state):
    return f'<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><Results><UnitTestResult testName="demo" outcome="{state}"><Output>PRIVATE</Output></UnitTestResult></Results><ResultSummary outcome="Completed"><Counters total="1" passed="{int(state == "Passed")}" failed="{int(state == "Failed")}" notExecuted="{int(state == "NotExecuted")}"/></ResultSummary></TestRun>'


@pytest.mark.parametrize(
    "state,expected",
    [("Passed", 0), ("Failed", 1), ("NotExecuted", 2), ("Timeout", 1), ("Unknown", 2)],
)
def test_trx(tmp_path, state, expected):
    assert run(tmp_path, "trx", trx(state), "gate") == expected


def test_trx_counts(tmp_path):
    assert run(tmp_path, "trx", trx("Passed").replace('total="1"', 'total="2"')) == 2
