import pytest

from akuma.lab import mono, poly
from akuma.lab.languages import check


@pytest.mark.parametrize(
    ("lang", "name", "test"),
    [
        ("javascript", "index.js", "a.test.js"),
        ("typescript", "index.ts", "a.spec.ts"),
        ("java", "App.java", "AppTest.java"),
        ("go", "app.go", "app_test.go"),
        ("python", "app.py", "test_app.py"),
    ],
)
def test_repair_judge(monkeypatch, lang, name, test):
    files = {name: b"return x > 3\n", test: b"frozen"}
    fixed = {**files, name: b"return x >= 3\n"}
    monkeypatch.setattr(poly, "image_for", lambda _: "pinned")

    def run(snapshot, language, image):
        assert image == "pinned" and language == lang
        passed = b">=" in snapshot[name]
        return {
            "verdict": "PASS" if passed else "FAIL",
            "suite": "s",
            "failed": int(not passed),
            "passed": int(passed),
        }

    monkeypatch.setattr(poly, "run", run)
    assert poly.repair(files, lang)["verdict"] == "PASS"
    assert files[name] == b"return x > 3\n"
    assert poly.judge(files, fixed, lang)["verdict"] == "CHECKS_PASSED"
    assert poly.judge(fixed, {name: files[name]}, lang)["verdict"] == "BLOCK"
    with pytest.raises(ValueError):
        poly.repair(files, lang, source=test)


def test_monorepo_complete_and_partial(tmp_path, monkeypatch):
    for sub, marker, test in [
        ("a", "go.mod", "pkg_test.go"),
        ("b", "package.json", "pkg.test.ts"),
        ("c", "pytest.ini", "test_main.py"),
    ]:
        root = tmp_path / sub
        root.mkdir()
        (root / marker).write_text("")
        (root / test).write_text(" ")
    monkeypatch.setattr(poly, "image_for", lambda _: "img")
    monkeypatch.setattr(poly, "run", lambda *args: {"verdict": "PASS"})
    result = mono.verify(tmp_path)
    assert len(result["modules"]) == 3 and result["verdict"] == "PASS"
    (tmp_path / "extra_test.rb").write_text("")
    assert mono.verify(tmp_path)["verdict"] == "INCONCLUSIVE"
    monkeypatch.setattr(poly, "run", lambda *args: {"verdict": "FAIL"})
    result = mono.verify(tmp_path)
    assert result["verdict"] == "FAIL" and len(result["modules"]) == 3


def test_module_traversal():
    with pytest.raises(ValueError):
        check({"../out.js": b""}, "javascript", "sha256:" + "0" * 64)
