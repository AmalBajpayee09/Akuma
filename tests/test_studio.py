from time import sleep

import pytest
from fastapi.testclient import TestClient

from akuma.interfaces.api import create_app
from akuma.interfaces.studio import Studio
from akuma.repair.studio import prepare
from akuma.repair.isolated import read_spec, freeze_external, combinations
from akuma.intelligence.scan import inventory


def test_studio_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "home"))
    studio = Studio()
    token = "t" * 36
    with TestClient(
        create_app(studio, token, studio=True), base_url="http://127.0.0.1:8765"
    ) as c:
        assert c.get("/session").status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        assert (
            c.post(
                "/action", json=dict(action="select", project="other/repo")
            ).status_code
            == 409
        )

        def act(action, key, rid=None):
            res = c.post("/action", json=dict(action=action, project=key, run=rid))
            assert res.status_code == 200, res.text
            for _ in range(900):
                s = c.get("/session").json()
                if not s["busy"]:
                    assert not s["issue"], s
                    return res.json()["id"]
                sleep(0.04)
            pytest.fail("timeout")

        act("select", "sample")
        key = c.get("/session").json()["project"]["id"]
        scan = {"mode": "check-suites", "project": key}
        assert c.post("/lab", json=scan).json()["modules"][0]["id"] == "python:."
        assert (
            c.post(
                "/lab", json=dict(scan, check_mode="fix", selected=["python:."])
            ).json()["verdict"]
            == "INCONCLUSIVE"
        )
        assert (
            c.post(
                "/lab",
                json=dict(scan, check_mode="selected", selected=["python:../outside"]),
            ).status_code
            == 409
        )
        rid = act("repair", key)
        assert c.get(f"/report/{key}/{rid}").json()["run"]["verdict"] == "VERIFIED"
        assert c.get(f"/capsule/{key}/{rid}").content.startswith(b"PK")
        act("replay", key, rid)
        r = c.get(f"/report/{key}/{rid}").json()
        assert r["replay"] and r["replay"]["id"] != rid
        assert (
            c.post(
                "/draft",
                json=dict(
                    project=key,
                    run=rid,
                    confirm="CREATE_DRAFT",
                    patch_hash=r["replay"]["hash"],
                ),
            ).status_code
            == 409
        )
        assert (
            c.post("/action", json=dict(action="repair", project="stale")).status_code
            == 409
        )


def test_auto_contract(project):
    spec = prepare(project, "f" * 40, None)
    parsed = read_spec(spec, inventory(project)["files"])
    assert parsed.observe == "boolean"
    line = next(
        i
        for i, l in enumerate((project / "test_pricing.py").read_text().splitlines(), 1)
        if "assert ships_free(500)" in l
    )
    contract = freeze_external(
        project,
        parsed,
        [
            dict(
                path="pricing.py",
                symbol="ships_free",
                assertion=f"test_pricing.py:{line}",
            )
        ],
    )
    assert b"return total >= 500" in combinations(contract)[0][0].data
    assert prepare(project, "a" * 40, b'{"hashes":{}}') is None


def test_studio_github_end_to_end(tmp_path, monkeypatch):
    """Only our own pricing fixture executes on the host. Simulate external transports."""
    import base64, json
    from akuma.core import service
    from akuma.runtime.runner import command, execute
    from akuma.repair import isolated
    from akuma.providers.http import Chat

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "store"))
    studio = Studio()
    repo = dict(name="example/project", branch="main", push=True, private=True)
    studio.gh.login = "example"
    monkeypatch.setattr(studio.gh, "repos", lambda page: [repo])

    def download(selected, root):
        assert selected == repo
        import shutil

        shutil.copytree("examples/python", root)
        return "a" * 40, "b" * 40, None

    monkeypatch.setattr(studio.gh, "download", download)
    monkeypatch.setattr(isolated, "image_id", lambda: "sha256:" + "f" * 64)
    monkeypatch.setattr(service.shutil, "which", lambda *a: "docker")

    def transport(args, cwd, timeout, cancel=None):
        assert args[0] == "docker"
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout, cancel)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / f).read_bytes()).decode()
                for f in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service, "execute", transport)
    monkeypatch.setattr(
        Chat, "complete", lambda self, request, timeout, schema: schema(choice=1)
    )
    sent = []

    def draft(project, sha, tree, changes, rid, body):
        assert project == repo and sha == "a" * 40 and tree == "b" * 40
        assert list(changes) == ["pricing.py"]
        assert b"total >= 500" in changes["pricing.py"][1]
        sent.append(rid)
        return "https://github.com/example/project/pull/1"

    monkeypatch.setattr(studio.gh, "draft", draft)
    token = "z" * 36
    with TestClient(
        create_app(studio, token, studio=True),
        base_url="http://127.0.0.1:8765",
        headers={"Authorization": "Bearer " + token},
    ) as c:
        assert c.get("/repos").json() == [repo]

        def act(action, project, rid=None):
            res = c.post("/action", json=dict(action=action, project=project, run=rid))
            assert res.status_code == 200, res.text
            studio.thread.join(60)
            assert not studio.issue and not studio.busy
            return res.json()["id"]

        act("select", repo["name"])
        key = c.get("/session").json()["project"]["id"]
        rid = act("repair", key)
        args = dict(project=key, run=rid, patch_hash="bad", confirm="CREATE_DRAFT")
        assert c.post("/draft", json=args).status_code == 409
        act("replay", key, rid)
        assert c.post("/draft", json=args).status_code == 409
        assert not sent
        args["patch_hash"] = c.get(f"/report/{key}/{rid}").json()["replay"]["hash"]
        assert c.post("/draft", json=args).status_code == 200
        assert c.post("/draft", json=args).status_code == 409
        assert sent == [rid]
