import pytest

from akuma.lab import workspace as w


def test_tree(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for path in [
        ".env",
        ".npmrc",
        "go.mod",
        "vendor/pkg/code.go",
        "lib/pom.xml",
        "src/a.ts",
        "node_modules/pkg/index.js",
    ]:
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text("fixture")
    info = w.stage(repo, tmp_path / "snapshot")
    assert info["files"] == 4 and not (tmp_path / "snapshot" / ".npmrc").exists()
    assert w.stage(repo, tmp_path / "next") == info


@pytest.mark.parametrize("profile", w.PROFILES)
def test_offline(tmp_path, monkeypatch, profile):
    (tmp_path / "go.mod").write_text("placeholder")
    monkeypatch.setattr(
        w.subprocess, "check_output", lambda *a, **kw: b"sha256:" + b"0" * 64
    )

    def transport(argv, cwd, timeout):
        for flag in [
            "--network=none",
            "--read-only",
            "--pull=never",
            "--user=65534:65534",
            "--cap-drop=ALL",
        ]:
            assert flag in argv
        assert w.PROFILES[profile] in argv[-1]
        return {"timeout": True, "exit_code": -9}, "mock token must stay hidden"

    monkeypatch.setattr(w, "execute", transport)
    result = w.verify(tmp_path, profile, "fixture:local")
    assert result["verdict"] == "INCONCLUSIVE" and "mock token" not in str(result)


def test_browser_permissions():
    from akuma.lab.ghost import permissions

    for spec in ("GET /", "POST /a?x=1", "POST //bad", "PATCH /a/../b", "DELETE *"):
        with pytest.raises(ValueError):
            permissions([spec])
    assert permissions(["POST /order", "PATCH /a"]) == {
        ("POST", "/order"),
        ("PATCH", "/a"),
    }
