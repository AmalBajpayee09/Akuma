"""Read-only planning and import of external observations."""

import ast
import json
from collections import Counter
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree as ET

from pydantic import BaseModel

from akuma.core.models import digest
from akuma.intelligence.graph import analyze, test_path
from akuma.intelligence.multilang import projects
from akuma.intelligence.python_plan import discover
from akuma.intelligence.scan import inventory
from akuma.testing.adapters import clean


class Finding(BaseModel):
    id: str
    state: Literal["passed", "failure", "error", "skipped", "warning"]
    path: str | None = None
    line: int | None = None


class Evidence(BaseModel):
    tool: Literal[
        "go-json",
        "trx",
        "pytest-json",
        "jest",
        "vitest",
        "eslint",
        "junit",
        "api",
        "ghost",
        "api-junit",
        "browser-junit",
    ]
    sha256: str
    findings: list[Finding]
    provenance: Literal["external"] = "external"
    freshness: Literal["unknown"] = "unknown"


def require(condition):
    if not condition:
        raise ValueError("Invalid or unsupported evidence")


def local(root, name):
    require(isinstance(name, str) and name.strip() and len(name) <= 1024)
    path = Path(name)
    require(".." not in path.parts and (not path.drive or path.is_absolute()))
    # Reject foreign drive / UNC paths before filesystem access.
    require(not name.startswith(("//", "\\\\")) and ":" not in name[len(path.drive) :])
    require("\\" not in name or path.drive or Path("a\\b").name == "b")
    path = root / path
    path.relative_to(root)
    require(not path.is_symlink() and path.resolve(strict=True).is_relative_to(root))
    require(path.is_file())
    return path


def read(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return data


def eslint(root, data):
    rows = json.loads(data.decode("utf-8-sig"))
    require(isinstance(rows, list) and 0 < len(rows) <= 5000)
    seen = set()
    results = []
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get("messages"), list))
        path = local(root, row["filePath"]).relative_to(root).as_posix()
        require(path not in seen)
        seen.add(path)
        counts = Counter()
        for item in row["messages"]:
            require(isinstance(item, dict) and len(results) < 5000)
            level = item["severity"]
            require(type(level) is int and level in (1, 2))
            counts[level] += 1
            line = item.get("line")
            require(line is None or (type(line) is int and 0 < line <= 10**8))
            rule = item.get("ruleId") or "diagnostic"
            require(isinstance(rule, str))
            results.append(
                Finding(
                    id=clean(rule),
                    path=clean(path),
                    line=line,
                    state="error" if level == 2 else "warning",
                )
            )
        for key, level in (("errorCount", 2), ("warningCount", 1)):
            if key in row:
                require(type(row[key]) is int and row[key] == counts[level])
    return results


def junit(data):
    require(b"<!" not in data and b"\0" not in data)
    require(data.count(b"<") <= 40000)
    tree = ET.fromstring(data.decode("utf-8-sig"))
    results = []
    seen = set()

    def suite(node, names):
        require(node.tag in ("testsuites", "testsuite") and len(names) < 12)
        names = (*names, node.get("name", ""))
        start = len(results)
        for case in node:
            if case.tag in ("properties", "system-out", "system-err"):
                continue
            if case.tag == "testsuite":
                suite(case, names)
                continue
            require(node.tag == "testsuite" and case.tag == "testcase")
            require(case.get("name", "").strip() and len(results) < 5000)
            key = (*names, case.get("classname", ""), case.get("name"))
            require(sum(map(len, key)) <= 1024 and key not in seen)
            seen.add(key)
            states = [
                x.tag
                for x in case
                if x.tag not in ("system-out", "system-err", "properties")
            ]
            require(len(states) <= 1)
            if states:
                require(states[0] in ("failure", "error", "skipped"))
            results.append(
                Finding(
                    id=clean("::".join(filter(None, key))),
                    state=states[0] if states else "passed",
                )
            )
        counts = Counter(f.state for f in results[start:])
        for field, count in (
            ("tests", len(results) - start),
            ("errors", counts["error"]),
            ("failures", counts["failure"]),
            ("skipped", counts["skipped"]),
        ):
            if field in node.attrib:
                require(node.get(field) == str(count))

    suite(tree, ())
    require(results and len(results) == sum(1 for _ in tree.iter("testcase")))
    return results


def marked_tests(data):
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError, RecursionError):
        return
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef)
        ) or not node.name.startswith("test"):
            continue
        for decorator in node.decorator_list:
            marker = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(marker, ast.Attribute) and marker.attr in ("api", "browser"):
                parent = marker.value
                if (
                    isinstance(parent, ast.Attribute)
                    and parent.attr == "mark"
                    and isinstance(parent.value, ast.Name)
                    and parent.value.id == "pytest"
                ):
                    yield marker.attr


def web_findings(tool, data):
    if tool == "api":
        from akuma.lab.api_check import Observation

        row = Observation.model_validate_json(data)
        require(row.passed() == (row.verdict == "PASS"))
        return [Finding(id="GET", state="passed" if row.passed() else "failure")]
    obj = json.loads(data.decode("utf-8-sig"))
    require(isinstance(obj, dict) and obj.get("feature") == "ghost")
    runs = obj["runs"]
    require(isinstance(runs, list) and len(runs) == 2)
    findings = []
    for row, size in zip(runs, [(1366, 768), (390, 844)], strict=True):
        require(isinstance(row, dict) and (row.get("width"), row.get("height")) == size)
        require(row.get("verdict") in ("PASS", "FAIL"))
        findings.append(
            Finding(
                id=f"{size[0]}x{size[1]}",
                state="passed" if row["verdict"] == "PASS" else "failure",
            )
        )
    require(
        obj.get("verdict")
        == ("PASS" if all(x.state == "passed" for x in findings) else "FAIL")
    )
    return findings


def javascript_plans(root, hashes):
    from akuma.intelligence.understand import MANAGERS

    plans = []
    for key, expected in sorted(hashes.items()):
        folder = Path(key).parent
        if Path(key).name != "package.json":
            continue
        data = read(local(root, key), 500000)
        require(digest(data) == expected)
        try:
            package = json.loads(data.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            continue
        if not isinstance(package, dict):
            continue
        names = set()
        for section in ("dependencies", "devDependencies", "peerDependencies"):
            values = package.get(section)
            if isinstance(values, dict):
                names.update(values)
        scripts = package.get("scripts")
        script = scripts.get("test") if isinstance(scripts, dict) else None
        script = script.strip() if isinstance(script, str) else ""
        runner = script.split(maxsplit=1)[0] if script else ""
        if runner in ("jest", "vitest"):
            names.add(runner)
        native_test = script.split()[:2] == ["node", "--test"]
        managers = set()
        for parent in (folder, *folder.parents):
            for lock, mgr in MANAGERS.items():
                if (
                    mgr in ("npm", "pnpm", "yarn", "bun")
                    and (root / parent / lock).is_file()
                ):
                    managers.add(mgr)
            if managers:
                break
        declared = package.get("packageManager")
        if isinstance(declared, str) and declared.split("@")[0] in (
            "npm",
            "pnpm",
            "yarn",
            "bun",
        ):
            managers = {declared.split("@")[0]}
        plans.append(
            {
                "package": clean(folder.as_posix()),
                "managers": sorted(managers),
                "frameworks": [
                    label
                    for dep, label in (("react", "React"), ("next", "Next.js"))
                    if dep in names
                ],
                "runners": sorted(names & {"jest", "vitest"})
                + (["node:test"] if native_test else []),
                "report_commands": [
                    cmd
                    for dep, cmd in (
                        ("jest", "jest --json --outputFile=jest-results.json"),
                        (
                            "vitest",
                            "vitest run --reporter=json --outputFile=vitest-results.json",
                        ),
                    )
                    if dep in names
                ],
                "test_script": bool(script),
            }
        )
    return plans


def javascript_results(data):
    states = {
        "passed": "passed",
        "failed": "failure",
        "pending": "skipped",
        "skipped": "skipped",
        "todo": "skipped",
        "disabled": "skipped",
    }
    obj = json.loads(data.decode("utf-8-sig"))
    require(isinstance(obj, dict) and type(obj.get("success")) is bool)
    suites = obj.get("testResults")
    require(isinstance(suites, list) and 0 < len(suites) <= 5000)
    results = []
    for suite in suites:
        require(
            isinstance(suite, dict)
            and suite.get("status") in ("passed", "failed", "pending", "skipped")
        )
        cases = suite.get("assertionResults")
        require(isinstance(cases, list) and len(results) + len(cases) <= 5000)
        failed = False
        for case in cases:
            require(isinstance(case, dict))
            name = case.get("fullName") or case.get("title")
            status = case.get("status")
            require(
                isinstance(name, str)
                and name.strip()
                and isinstance(status, str)
                and status in states
            )
            failed |= status == "failed"
            results.append(Finding(id=clean(name), state=states[status]))
        if suite["status"] == "failed" and not failed:
            results.append(Finding(id="Suite error", state="error"))
    counts = Counter(f.state for f in results)
    for key, expected in (
        ("numTotalTests", len(results) - counts["error"]),
        ("numPassedTests", counts["passed"]),
        ("numFailedTests", counts["failure"]),
    ):
        require(type(obj.get(key)) is int and obj[key] == expected)
    runner_failed = not obj["success"] or obj.get("numFailedTestSuites")
    if runner_failed and not counts["error"] and not counts["failure"]:
        results.append(Finding(id="Runner error", state="error"))
    require(results)
    return results


def pytest_results(data):
    report = json.loads(data.decode("utf-8-sig"))
    require(isinstance(report, dict))
    summary = report.get("summary")
    cases = report.get("tests")
    code = report.get("exitcode")
    require(type(code) is int and code in range(6))
    require(
        isinstance(summary, dict) and isinstance(cases, list) and len(cases) <= 5000
    )
    require(type(summary.get("total")) is int and summary["total"] == len(cases))
    states = {
        "passed": "passed",
        "failed": "failure",
        "error": "error",
        "skipped": "skipped",
        "xfailed": "skipped",
        "xpassed": "passed",
    }
    counts = Counter()
    findings = []
    seen = set()
    for case in cases:
        require(isinstance(case, dict))
        name = case.get("nodeid")
        outcome = case.get("outcome")
        require(isinstance(name, str) and name.strip() and name not in seen)
        require(isinstance(outcome, str) and outcome in states)
        seen.add(name)
        counts[outcome] += 1
        state = states[outcome]
        for phase in ("setup", "call", "teardown"):
            item = case.get(phase, {})
            require(isinstance(item, dict))
            if item.get("outcome") == "failed":
                state = "failure" if phase == "call" else "error"
        findings.append(Finding(id=clean(name), state=state))
    for key in states:
        value = summary.get(key, 0)
        require(type(value) is int and value == counts[key])
    if code and not any(f.state in ("failure", "error") for f in findings):
        findings.append(Finding(id="pytest session error", state="error"))
    require(findings)
    return findings


def go_results(data):
    states = {"pass": "passed", "fail": "failure", "skip": "skipped"}
    active = set()
    running = set()
    failed = set()
    results = []
    for line in data.decode("utf-8-sig").splitlines():
        event = json.loads(line)
        require(isinstance(event, dict))
        action = event.get("Action")
        package = event.get("Package")
        name = event.get("Test", "")
        require(
            isinstance(package, str)
            and package.strip()
            and isinstance(name, str)
            and isinstance(action, str)
        )
        key = (package, name)
        if action == "start":
            require(not name and package not in active)
            active.add(package)
            continue
        require(package in active)
        if action == "run":
            require(name and key not in running)
            running.add(key)
        elif action in ("pause", "cont", "output", "bench"):
            continue
        elif action in states:
            if name:
                require(key in running)
                running.remove(key)
                results.append(
                    Finding(id=clean(package + "::" + name), state=states[action])
                )
                if action == "fail":
                    failed.add(package)
            else:
                active.remove(package)
                if action == "fail" and package not in failed:
                    results.append(Finding(id=clean(package), state="error"))
                failed.discard(package)
        else:
            require(False)
        require(len(results) <= 5000)
    require(results and not running and not active)
    return results


def trx_results(data):
    require(b"<!" not in data and b"\0" not in data)
    root = ET.fromstring(data.decode("utf-8-sig"))
    ns = "{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}"
    require(root.tag == ns + "TestRun")
    summaries = root.findall(ns + "ResultSummary")
    blocks = root.findall(ns + "Results")
    require(len(summaries) == len(blocks) == 1)
    summary = summaries[0]
    cases = list(blocks[0])
    require(
        0 < len(cases) <= 5000
        and len(cases) == len(root.findall(".//" + ns + "UnitTestResult"))
    )
    states = {
        "Passed": "passed",
        "Failed": "failure",
        "NotExecuted": "skipped",
        "Error": "error",
        "Timeout": "error",
        "Aborted": "error",
    }
    results = []
    for case in cases:
        name = case.get("testName")
        outcome = case.get("outcome")
        require(
            case.tag == ns + "UnitTestResult"
            and name
            and name.strip()
            and outcome in states
        )
        results.append(Finding(id=clean(name), state=states[outcome]))
    counters = summary.find(ns + "Counters")
    counts = Counter(f.state for f in results)
    require(counters is not None and counters.get("total") == str(len(results)))
    for attr, state in (
        ("passed", "passed"),
        ("failed", "failure"),
        ("notExecuted", "skipped"),
    ):
        require(counters.get(attr, "0") == str(counts[state]))
    if (
        summary.get("outcome") not in ("Completed", "Passed")
        and not counts["failure"]
        and not counts["error"]
    ):
        results.append(Finding(id="TRX session error", state="error"))
    return results


def build_plan(repo, changed, reports):
    root = repo.resolve(strict=True)
    index = inventory(root)
    files = index["files"]
    hashes = {k: v["sha256"] for k, v in files.items()}
    result = {
        "schema_version": 1,
        "executed": False,
        "indexed": len(files),
        "project_warnings": [],
        "javascript": javascript_plans(root, hashes),
        "plan": index["plan"],
        "inventory_sha256": digest(json.dumps(hashes, sort_keys=True).encode()),
        "reports": [],
        "impact": None,
        "status": "planned",
    }
    result["projects"] = projects(root, result["project_warnings"])
    sources = {}
    markers = {"api": [], "browser": []}
    for key, expected in hashes.items():
        if not key.endswith(".py"):
            continue
        data = read(local(root, key), 500000)
        require(digest(data) == expected)
        sources[key] = data
        if test_path(key):
            for name in sorted(set(marked_tests(data))):
                markers[name].append(clean(key))
    result["python"] = discover(root, hashes, sources)
    result["marked_test_files"] = markers
    if changed:
        impact = analyze(sources, changed, package_scope=True)
        result["impact"] = {
            "scope": impact["scope"],
            "fallback": impact["fallback"],
            "selection": list(map(clean, impact["selection"])),
            "packages": list(map(clean, impact["package_graph"]["affected"])),
        }
    require(len(reports) <= 8)
    seen = set()
    total = 0
    for spec in reports:
        tool, _, name = spec.partition(":")
        require(
            tool
            in (
                "go-json",
                "trx",
                "pytest-json",
                "jest",
                "vitest",
                "eslint",
                "junit",
                "api-junit",
                "browser-junit",
                "api",
                "ghost",
            )
        )
        data = read(local(root, name), 2_000_000)
        sha = digest(data)
        require(sha not in seen)
        seen.add(sha)
        if tool == "go-json":
            findings = go_results(data)
        elif tool == "trx":
            findings = trx_results(data)
        elif tool == "pytest-json":
            findings = pytest_results(data)
        elif tool in ("jest", "vitest"):
            findings = javascript_results(data)
        elif tool == "eslint":
            findings = eslint(root, data)
        elif tool in ("api", "ghost"):
            findings = web_findings(tool, data)
        else:
            findings = junit(data)
        total += len(findings)
        require(total <= 5000)
        evidence = Evidence(tool=tool, sha256=sha, findings=findings)
        result["reports"].append(evidence.model_dump())
        if any(f.state in ("failure", "error") for f in findings):
            result["status"] = "external_failures"
        elif result["status"] == "planned":
            result["status"] = "unverified"
    return result
