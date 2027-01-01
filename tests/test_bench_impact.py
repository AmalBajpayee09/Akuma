import runpy
from pathlib import Path

import pytest

bench = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/bench_impact.py")
)


def test_control_sources():
    py, js = bench["controls"]()
    assert py[0] == "python"
    assert js[0] == "javascript"
    for _, files, key, old, new, _ in (py, js):
        assert files[key].count(old) == 1
        broken = {**files, key: files[key].replace(old, new)}
        assert bench["snapshot"](files) != bench["snapshot"](broken)


@pytest.mark.parametrize(
    ("selected", "expected", "message"),
    [
        ({"cases": ["a"], "failed": []}, ["b"], "Failure mismatch"),
        ({"cases": ["a"], "failed": ["b"]}, ["b"], "Unknown failing"),
        ({"cases": ["c"], "failed": []}, ["b"], "Unknown selected"),
        ({"cases": ["b"], "failed": ["b"]}, [], "Full suite missed"),
    ],
)
def test_reject_bad_comparison(selected, expected, message):
    with pytest.raises(ValueError, match=message):
        bench["compare"]({"cases": ["a", "b"], "failed": ["b"]}, selected, expected)


@pytest.mark.parametrize("index", [0, 1])
def test_selection_audit(index, monkeypatch):
    audit = bench["audit"]
    fixture = list(bench["controls"]())[index]
    _, files, changed, old, _, case = fixture

    def simulated(language, source, paths):
        failed = [case] if old not in source[changed] else []
        cases = [
            case if name.endswith(("test_total.py", "fee.test.js")) else name
            for name in paths
        ]
        return {"ms": 5, "cases": cases, "failed": failed}

    monkeypatch.setitem(audit.__globals__, "run", simulated)
    phases = audit(*fixture, 2)["phases"]
    assert phases[0]["snapshot"] == phases[2]["snapshot"] == bench["snapshot"](files)
    assert phases[0]["snapshot"] != phases[1]["snapshot"]
    assert len(phases[1]["paths"]["selected"]) == 2 - index
    assert len(phases[1]["paths"]["full"]) == 3 - index
    assert list(phases[0]["samples"][1]) == ["selected", "full"]
