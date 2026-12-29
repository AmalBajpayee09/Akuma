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
        assert "AKUMA Diff Lens" in calls[0]["body"] and "x = 1" in calls[0]["body"]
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


def test_setup_callback(tmp_path):
    import os
    import re

    from akuma.interfaces.app_setup import setup_server

    target = tmp_path / "profile"

    def exchange(code):
        assert code == "one-use"
        return {
            "slug": "akuma-sample",
            "id": 78,
            "pem": "PRIVATE MATERIAL",
            "webhook_secret": "abc",
            "client_secret": "discard",
        }

    app, path = setup_server(target, 8792, True, False, "", exchange)
    with TestClient(app, base_url="http://127.0.0.1:8792") as browser:
        page = browser.get(path)
        assert (
            "PRIVATE" not in page.text and page.headers["cache-control"] == "no-store"
        )
        assert browser.get("/complete?state=bad&code=one-use").status_code == 403
        state = re.search(r"state=([A-Za-z0-9_-]+)", page.text)[1]
        link = f"/complete?state={state}&code=one-use"
        result = browser.get(link, follow_redirects=False)
        assert result.status_code == 303
        assert (
            result.headers["location"]
            == "https://github.com/apps/akuma-sample/installations/new"
        )
        assert "PRIVATE" not in result.text and "discard" not in target.read_text()
        assert browser.get(link).status_code == 403
        if os.name != "nt":
            assert target.stat().st_mode & 0o077 == 0


def test_read_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    for name in ("AKUMA_APP_ID", "AKUMA_APP_KEY_FILE", "AKUMA_WEBHOOK_SECRET"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "github-app.json").write_text(
        json.dumps({"id": "123", "pem": "pem", "secret": "x" * 40})
    )
    calls = []
    monkeypatch.setattr(bot, "installation", lambda *args: calls.append(args))
    monkeypatch.setattr(bot.Listener, "poll", lambda self: self.connect())
    bot.github_app(REPO, once=True)
    assert calls == [(REPO, "123", b"pem", False, False)]


def test_uncertain_write_and_poll(tmp_path, monkeypatch):
    calls = []
    gh = SimpleNamespace(
        api=lambda method, path, **kw: (
            [] if path.endswith("/pulls") else {"default_branch": "main"}
        ),
        head=lambda *a: (SHA, "tree"),
        close=lambda: None,
    )

    def publish(*a):
        calls.append(1)
        raise bot.UnknownPublication

    worker = bot.Listener(REPO, "go", lambda: (gh, 5), tmp_path / "db", drafts=True)
    monkeypatch.setattr(worker, "evaluate", publish)
    worker.poll()
    monkeypatch.setattr(worker, "safe", lambda *a: pytest.fail("Unexpected retry"))
    worker.poll()
    assert calls == [1] and worker.process(0, SHA) == "duplicate"
    assert worker.key(5, 1, SHA) == bot.Listener(REPO, "go", None, None).key(5, 1, SHA)


def test_skip_partial_suggestion():
    changes = {"calc.py": (b"old\nsecond", b"new\nother")}
    assert not bot.inline(
        changes, [{"filename": "calc.py", "patch": "@@ -1 +1 @@\n-old\n+old"}]
    )


def test_activity_is_scoped(tmp_path, monkeypatch):
    import sqlite3

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    db = tmp_path / "app.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, result TEXT)")
        for repo in (REPO, "other/secret"):
            key = bot.Listener(repo, "python", None, db).key(5, 9, SHA)
            conn.execute(
                "INSERT INTO jobs VALUES (?,?)",
                (key, "BLOCK" if repo == REPO else "private result"),
            )
    (tmp_path / "github-app.json").write_text("invalid key file must not be read")
    assert bot.activity(REPO) == {
        "configured": True,
        "activity": [
            {"target": "PR #9", "sha": SHA[:12], "result": "BLOCK", "lang": "python"}
        ],
    }


@pytest.mark.parametrize(
    "outcome,code",
    [
        ("PASS", 0),
        ("BLOCK", 1),
        ("INCONCLUSIVE", 2),
        ("check GitHub before retrying", 2),
    ],
)
def test_poll_status_cached(tmp_path, monkeypatch, outcome, code):
    gh = SimpleNamespace(
        api=lambda method, path, **kw: (
            [] if path.endswith("/pulls") else {"default_branch": "main"}
        ),
        head=lambda *a: (SHA, "tree"),
        close=lambda: None,
    )
    worker = bot.Listener(REPO, "go", lambda: (gh, 5), tmp_path / "state")
    monkeypatch.setattr(worker, "evaluate", lambda *args: outcome)
    assert worker.poll() == code
    monkeypatch.setattr(worker, "safe", lambda *a: pytest.fail("published twice"))
    assert worker.poll() == code


def test_once_worker_failure(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from akuma.interfaces.cli import app

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    monkeypatch.delenv("AKUMA_APP_ID", raising=False)
    monkeypatch.delenv("AKUMA_APP_KEY_FILE", raising=False)
    (tmp_path / "github-app.json").write_text(json.dumps({"id": "123", "pem": "test"}))
    gh = SimpleNamespace(
        api=lambda method, path, **kw: (
            [] if path.endswith("/pulls") else {"default_branch": "main"}
        ),
        head=lambda *a: (SHA, "tree"),
        close=lambda: None,
    )
    monkeypatch.setattr(bot, "installation", lambda *a: (gh, 5))

    def unavailable(*a):
        raise OSError("private details")

    monkeypatch.setattr(bot.Listener, "evaluate", unavailable)
    result = CliRunner().invoke(app, ["github-app", REPO, "--once"])
    assert (
        result.exit_code == 2
        and "job failed" in result.output
        and "private details" not in result.output
    )


@pytest.mark.parametrize("failure", [None, "api", "transport"])
def test_check_only(monkeypatch, tmp_path, failure):
    from typer.testing import CliRunner

    from akuma.interfaces.cli import app

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    monkeypatch.setenv("AKUMA_APP_ID", "123")
    key = tmp_path / "app.pem"
    key.write_bytes(b"local-test")
    monkeypatch.setenv("AKUMA_APP_KEY_FILE", str(key))
    calls = []

    def api(method, path, **kw):
        assert method == "GET"
        calls.append(path)
        if failure == "api":
            raise bot.Problem("GitHub returned 403.")
        if failure:
            raise RuntimeError("private details")
        if path.endswith("/pulls"):
            assert kw["params"]["per_page"] == 1
            return []
        return {"default_branch": "main", "full_name": REPO}

    def connect(repo, identity, pem, comments, drafts):
        assert repo == REPO and not comments and not drafts
        return SimpleNamespace(
            api=api, head=lambda *a: (SHA, "tree"), close=lambda: calls.append("closed")
        ), 42

    monkeypatch.setattr(bot, "installation", connect)
    runner = CliRunner()
    for flag in ["--comments", "--drafts", "--webhook", "--once"]:
        assert runner.invoke(app, ["github-app", REPO, "--check", flag]).exit_code == 2
    assert not calls
    result = runner.invoke(app, ["github-app", REPO, "--check"])
    assert result.exit_code == (2 if failure else 0)
    assert calls[-1] == "closed" and "private details" not in result.output
    assert not (tmp_path / "app.sqlite").exists()
    if not failure:
        assert json.loads(result.output) == {
            "repository": REPO,
            "default_branch": "main",
            "sha": SHA,
            "pulls_read": True,
        }
        assert calls == ["/repos/" + REPO, "/repos/" + REPO + "/pulls", "closed"]


def test_check_missing_key_is_redacted(monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from akuma.interfaces.cli import app

    monkeypatch.setenv("AKUMA_HOME", str(tmp_path))
    monkeypatch.setenv("AKUMA_APP_ID", "123")
    monkeypatch.setenv("AKUMA_APP_KEY_FILE", str(tmp_path / "private-location.pem"))
    result = CliRunner().invoke(app, ["github-app", REPO, "--check"])
    assert result.exit_code == 2 and "private-location" not in result.output
    assert "Cannot read" in result.output
