import json
import re
from xml.etree import ElementTree

from akuma.core.models import Case, digest

# Collect pytest's original node IDs, including parametrization and xfail.
PYTEST = """
import pytest, json, sys, pathlib
class Record:
    def pytest_runtest_logreport(self,report):
        if report.when=='call' or not report.passed:
            status={'passed':'pass','failed':'fail','skipped':'skip'}[report.outcome]
            if hasattr(report,'wasxfail'):
                status='xfail' if report.skipped else 'xpass'
            elif report.failed and report.when!='call':
                status='error'
            line=report.location[1]
            if report.failed and hasattr(report.longrepr,'reprcrash'):
                line=report.longrepr.reprcrash.lineno-1
            cases[report.nodeid]=dict(id=report.nodeid,status=status,duration_ms=int(report.duration*1000),
                location=report.location[0]+':'+str((line or 0)+1))
cases={}
rc=pytest.main(['-q','-p','no:cacheprovider','--junitxml=.result.xml',*sys.argv[1:]],plugins=[Record()])
pathlib.Path('.cases.json').write_text(json.dumps(list(cases.values())))
sys.exit(rc)
"""


def clean(value):
    if re.search(
        r"(?i)authorization|bearer|cookie|password|secret|api.?key|token|gh[pousr]_|sk-|github_pat_|AKIA|@|[A-Za-z0-9_-]{40}",
        value,
    ):
        return "redacted-" + digest(value.encode())[:12]
    return re.sub(r"[\x00-\x1f]", "", value)[:300]


def parse_pytest(raw, xml):
    if b"<!".lower() in xml.lower() or b"\0" in xml:
        raise ValueError("unsafe XML")
    try:
        tree = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise ValueError("invalid XML")
    items = tree.findall(".//testcase")
    cases = [Case.model_validate(row) for row in json.loads(raw)]
    if len(items) != len(cases):
        raise ValueError("collection or teardown error")
    for case, item in zip(cases, items, strict=True):
        case.signature = None
        if "[" in case.id:
            base, param = case.id.split("[", 1)
            case.id = base + "[" + digest(param.encode())[:12] + "]"
        case.id = clean(case.id)
        case.location = clean(case.location or "")
        failure = item.find("failure")
        if (
            (failure is not None) != (case.status == "fail")
            or (item.find("error") is not None) != (case.status == "error")
            or (item.find("skipped") is not None) != (case.status in ("skip", "xfail"))
        ):
            raise ValueError("report mismatch")
        if failure is not None:
            kind = (
                "assertion"
                if re.search(r"AssertionError|^assert ", failure.get("message", ""))
                else "exception"
            )
            case.signature = (
                kind
                + ":"
                + digest(
                    (case.id + str(case.location) + failure.get("message", "")).encode()
                )
            )
    return cases


def parse_tap(output):
    cases = []
    for state, name in re.findall(r"^(not ok|ok) \d+ - (.+)$", output, re.M):
        status = (
            "skip"
            if "# SKIP" in name
            else "xfail"
            if "# TODO" in name
            else "pass"
            if state == "ok"
            else "fail"
        )
        cases.append(Case(id=clean(name), status=status, duration_ms=0))
    if not re.search(rf"^1\.\.{len(cases)}$", output, re.M):
        raise ValueError("unsupported TAP")
    return cases


def coverage_summary(raw):
    data = json.loads(raw)["totals"]
    return {
        key: int(data[key])
        for key in ("covered_lines", "num_statements", "missing_lines")
    }
