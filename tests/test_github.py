import base64
import io
import tarfile
import pytest
from akuma.interfaces.github import GitHub, Problem, snapshot


def archive(*paths):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as t:
        for path in paths:
            entry = tarfile.TarInfo("project/" + path)
            entry.size = 4
            t.addfile(entry, io.BytesIO(b"pass"))
    return data.getvalue()


def test_copy_only_selected_regular_files(tmp_path):
    root = tmp_path / "tree"
    assert (
        snapshot(
            archive(
                "test_l.py",
                "pkg/l.py",
                ".env",
                "credentials.py",
                ".akuma/repair.json",
                ".git/settings.py",
            ),
            root,
        )
        == b"pass"
    )
    assert sorted(p.name for p in root.rglob("*.py")) == ["l.py", "test_l.py"]


@pytest.mark.parametrize("paths", [("../escape.py",), ("a.py", "A.py"), ("x\\y.py",)])
def test_invalid_snapshot(tmp_path, paths):
    with pytest.raises(Problem):
        snapshot(archive(*paths), tmp_path / "tree")
    assert not (tmp_path / "escape.py").exists()


def test_draft_and_stale_guard(monkeypatch):
    gh = GitHub()
    requests = []
    repo = dict(name="example/sample", branch="main", push=True)

    def api(method, path, **params):
        requests.append((method, path, params))
        if "/contents/" in path:
            return dict(
                type="file",
                sha="blob",
                path="code.py",
                content=base64.b64encode(b"old"),
            )
        if method == "GET":
            return dict(tree=[dict(path="code.py", mode="100755", sha="blob")])
        return {"number": 18, "sha": "e" * 40}

    monkeypatch.setattr(gh, "api", api)
    monkeypatch.setattr(gh, "head", lambda *args: ("base", "tree"))

    def publish(path="code.py"):
        return gh.draft(
            repo, "base", "tree", {path: (b"old", b"new")}, "f" * 32, "evidence"
        )

    with pytest.raises(Problem):
        publish(".github/workflows/job.yml")
    assert not requests
    assert publish() == "https://github.com/example/sample/pull/18"
    writes = [(p, k["json"]) for m, p, k in requests if m == "POST"]
    assert [p.split("/")[-1] for p, k in writes] == [
        "trees",
        "commits",
        "refs",
        "pulls",
    ]
    assert writes[0][1]["tree"][0]["mode"] == "100755"
    assert writes[-1][1]["draft"] and writes[-1][1]["base"] == "main"
    assert writes[2][1]["ref"].startswith("refs/heads/akuma/repair-")
    requests.clear()
    monkeypatch.setattr(gh, "head", lambda *args: ("new", "tree"))
    with pytest.raises(Problem):
        publish()
    assert not requests
