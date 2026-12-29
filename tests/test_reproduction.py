from akuma.core.models import Case
from akuma.core.service import run_project
from akuma.debugging.reproduce import classify


def test_reproduces(project):
    r = run_project(project, True, reproduce=True)
    assert r.status == "FAILED" and r.diagnosis["result"] == "REPRODUCED"
    assert r.diagnosis["locations"][0]["symbol"] == "ships_free"
    assert r.reproduction[0].signature == r.cases[0].signature
    (project / "pricing.py").write_text("pass")
    assert run_project(project, True, reproduce=True).status == "BLOCKED"


def test_classification():
    def case(status):
        return Case(id="x", status=status, duration_ms=1)

    assert classify([case("fail")], [case("pass")]) == "FLAKY"
    assert classify([case("error")], [case("error")]) == "ENVIRONMENT"
    assert classify([case("fail")], [case("fail")]) == "UNKNOWN"


def test_duplicate_assertions_do_not_reproduce():
    failed = Case(
        id="test", status="fail", signature="assertion:boundary", duration_ms=1
    )
    assert classify([failed], [failed, failed]) == "UNKNOWN"
    assert classify([failed, failed], [failed]) == "UNKNOWN"
