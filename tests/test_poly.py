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


@pytest.mark.parametrize(
    ("lang", "suffix"),
    [
        ("javascript", "js"),
        ("typescript", "ts"),
        ("go", "go"),
        ("java", "java"),
        ("python", "py"),
    ],
)
def test_pr_snapshot_and_pin(monkeypatch, lang, suffix):
    import io
    import tarfile

    from akuma.interfaces.github import GitHub, snapshot
    from akuma.lab.judge import remote

    sha = ("b" * 40, "a" * 40)
    monkeypatch.setenv("GH_TOKEN", "unused")

    def metadata(self, method, path):
        assert method == "GET" and path == "/repos/example/test/pulls/7"
        assert "authorization" not in self.client.headers
        return {"base": {"sha": sha[0]}, "head": {"sha": sha[1]}, "changed_files": 1}

    def download(self, repo, root, language):
        assert repo["branch"] in sha and language == lang
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as archive:
            for name in ("file." + suffix, ".env", "other.txt"):
                item = tarfile.TarInfo("repo-root/" + name)
                item.size = 40
                archive.addfile(item, io.BytesIO(repo["branch"].encode()))
        snapshot(buf.getvalue(), root, language)
        assert not (root / ".env").exists()
        return repo["branch"], None, None

    monkeypatch.setattr(GitHub, "api", metadata)
    monkeypatch.setattr(GitHub, "download", download)
    url = "https://github.com/example/test/pull/7"
    before, after, source = remote(url, [], sha, language=lang, allow_token=False)
    assert before == {"file." + suffix: sha[0].encode()} and after == {
        "file." + suffix: sha[1].encode()
    }
    assert source["head_sha"] == sha[1]
    with pytest.raises(ValueError):
        remote(url, [], sha[::-1], language=lang, allow_token=False)


def test_incremental_session(tmp_path, monkeypatch):
    for module in ("api", "billing"):
        folder = tmp_path / module
        folder.mkdir()
        (folder / "pytest.ini").write_text("[pytest]")
        (folder / "test_app.py").write_text("def test_ok(): pass")
        (folder / "main.py").write_bytes(b"ok")
    image = ["v1"]
    calls = []
    monkeypatch.setattr(poly, "image_for", lambda _: image[0])

    def run(files, lang, ident):
        calls.append(ident)
        return {
            "suite": ["edge"],
            "verdict": "PASS" if files["main.py"] == b"ok" else "FAIL",
        }

    monkeypatch.setattr(poly, "run", run)
    session = mono.Session()

    def check(mode, selected=None):
        return session.review(tmp_path, mode, selected)

    assert len(check("scan")["modules"]) == 2 and not calls
    with pytest.raises(ValueError):
        check("selected", ["python:../escape"])
    chosen = ["python:api"]
    first = check("selected", chosen)
    assert first["verdict"] == "INCONCLUSIVE" and len(calls) == 1
    assert check("changed")["cached"] == 1 and len(calls) == 2
    assert check("watch")["cached"] == 2 and len(calls) == 2
    image[0] = "v2"
    assert check("changed")["executed"] == 2 and calls[-2:] == ["v2", "v2"]
    source = tmp_path / "api/main.py"
    source.write_bytes(b"bad")
    failure = check("watch")
    assert (
        failure["executed"] == 1 and failure["modules"][0]["transition"] == "regression"
    )
    assert check("watch")["executed"] == 0
    assert check("changed")["executed"] == 1
    monkeypatch.setattr(
        poly,
        "repair",
        lambda files, lang: {"image": "v2", "verdict": "PASS", "patch": "proposal"},
    )
    assert check("fix", chosen)["patch"] == "proposal" and source.read_bytes() == b"bad"
    source.write_bytes(b"ok")
    assert check("fix", chosen)["verdict"] == "INCONCLUSIVE"
    assert check("watch")["modules"][0]["transition"] == "recovered"
    (tmp_path / "api/test_app.py").unlink()
    report = check("all")
    assert (
        report["removed_tests"] == ["api/test_app.py"]
        and report["verdict"] == "INCONCLUSIVE"
    )
    assert check("changed")["removed_count"] == 1


def test_smaller_suite_cannot_clear_failure(tmp_path, monkeypatch):
    test = tmp_path / "test_cart.py"
    test.write_text("before")
    monkeypatch.setattr(poly, "image_for", lambda _: "runner")
    outcomes = iter(
        [
            {
                "verdict": "FAIL",
                "passed": 1,
                "failed": 1,
                "suite": ["basic", "boundary"],
            },
            {"verdict": "PASS", "passed": 1, "failed": 0, "suite": ["basic"]},
        ]
    )
    monkeypatch.setattr(poly, "run", lambda *_: next(outcomes))
    session = mono.Session()
    assert session.review(tmp_path, "all")["verdict"] == "FAIL"
    test.write_text("after")
    report = session.review(tmp_path, "watch")
    assert report["verdict"] == "INCONCLUSIVE"
    assert report["modules"][0]["missing_cases"] == 1
    assert "transition" not in report["modules"][0]
    assert session.review(tmp_path, "watch")["verdict"] == "INCONCLUSIVE"
