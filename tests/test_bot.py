import hashlib
import hmac
import json
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from akuma.interfaces import bot

SHA = "1" * 40
BASE = "2" * 40
REPO = "owner/sample"
SECRET = b"x" * 40


def test_installation(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    client = httpx.Client

    def respond(req):
        if req.url.path.endswith("/installation"):
            assert (
                jwt.decode(
                    req.headers["Authorization"][7:],
                    key.public_key(),
                    algorithms=["RS256"],
                )["iss"]
                == "123"
            )
            return httpx.Response(200, json={"id": 42})
        assert req.url.path == "/app/installations/42/access_tokens"
        assert json.loads(req.content) == {
            "repositories": ["sample"],
            "permissions": {"contents": "read", "pull_requests": "write"},
        }
        return httpx.Response(201, json={"token": "ephemeral"})

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(respond), **kw),
    )
    gh, iid = bot.installation(REPO, "123", key, True, False)
    assert iid == 42 and gh.client.headers["Authorization"] == "Bearer ephemeral"
    gh.close()


def test_signed_event():
    jobs = []
    with TestClient(
        bot.server(SimpleNamespace(repo=REPO, safe=lambda *a: jobs.append(a)), SECRET)
    ) as client:

        def send(data, event="push", key=SECRET):
            raw = json.dumps(data).encode()
            sig = "sha256=" + hmac.new(key, raw, hashlib.sha256).hexdigest()
            return client.post(
                "/github",
                content=raw,
                headers={"X-GitHub-Event": event, "X-Hub-Signature-256": sig},
            )

        payload = {
            "repository": {"full_name": REPO, "default_branch": "main"},
            "installation": {"id": 42},
            "ref": "refs/heads/main",
            "after": SHA,
        }
        assert send(payload, key=b"wrong").status_code == 403
        assert send(dict(payload, ref="refs/heads/other")).json()["ignored"]
        assert send(dict(payload, after="bad")).status_code == 400
        assert send(payload).status_code == 202
        assert (
            send(
                dict(
                    payload,
                    action="opened",
                    number=3,
                    pull_request={"head": {"sha": SHA}},
                ),
                "pull_request",
            ).status_code
            == 202
        )
        assert jobs == [(0, SHA, 42), (3, SHA, 42)]


@pytest.mark.parametrize("mode", ["review", "draft", "dry", "fork", "stale", "moved"])
def test_events(tmp_path, monkeypatch, mode):
    calls = []
    pr = {
        "state": "open",
        "head": {
            "ref": "topic",
            "repo": {"full_name": "fork/sample" if mode == "fork" else REPO},
            "sha": SHA,
        },
        "base": {"sha": BASE},
    }

    def api(method, path, **kw):
        if method == "POST":
            calls.append(kw["json"])
        elif path.endswith("/files"):
            return [
                {
                    "filename": "calc.py",
                    "patch": "@@ -1 +1 @@\n-return x >= 1\n+return x > 1",
                }
            ]
        elif "/pulls/" in path:
            return pr
        else:
            return {"default_branch": "main"}

    def download(repo, root, language):
        root.mkdir()
        (root / "calc.py").write_bytes(b"return x > 1")
        return repo["branch"], "tree", None

    def run(files, *args):
        passed = b">=" in files["calc.py"]
        if mode == "moved":
            pr["head"]["sha"] = BASE
        return {
            "verdict": "PASS" if passed else "FAIL",
            "passed": int(passed),
            "failed": int(not passed),
            "suite": ["test"],
        }

    monkeypatch.setattr(bot.poly, "image_for", lambda l: "offline")
    monkeypatch.setattr(bot.poly, "run", run)
    gh = SimpleNamespace(
        api=api,
        download=download,
        head=lambda *a: (SHA, "tree"),
        close=lambda: None,
        draft=lambda *a: calls.append(a) or "draft",
    )
    listener = bot.Listener(
        REPO,
        "python",
        lambda: (gh, 42),
        tmp_path / "state",
        mode != "dry",
        mode == "draft",
    )
    n = 0 if mode == "draft" else 1
    assert listener.process(n, SHA, 43) == "ignored"
    result = listener.process(n, BASE if mode == "stale" else SHA, 42)
    if mode == "review":
        assert result == "BLOCK"
        assert calls[0]["event"] == "COMMENT" and calls[0]["comments"][0]["line"] == 1
        assert "return x >= 1" in calls[0]["comments"][0]["body"]
    elif mode == "draft":
        assert result == "draft" and calls[0][3]["calc.py"] == (
            b"return x > 1",
            b"return x >= 1",
        )
    else:
        assert not calls
    if calls:
        assert listener.process(n, SHA, 42) == "duplicate" and len(calls) == 1
