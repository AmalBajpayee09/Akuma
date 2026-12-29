"""One operator-selected repository per listener. No checkout configuration."""

import hashlib
import hmac
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

import httpx
import jwt
import typer
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request

from akuma.interfaces.github import REPO, SHA, GitHub, Problem
from akuma.lab import poly


def installation(repo, identity, key, comments, drafts):
    now = int(time.time())
    token = jwt.encode(
        {"iat": now - 60, "exp": now + 480, "iss": identity}, key, algorithm="RS256"
    )
    with httpx.Client(
        base_url="https://api.github.com",
        trust_env=False,
        timeout=25,
        headers={"Authorization": "Bearer " + token},
    ) as app:
        iid = int(
            app.get(f"/repos/{repo}/installation").raise_for_status().json()["id"]
        )
        result = (
            app.post(
                f"/app/installations/{iid}/access_tokens",
                json={
                    "repositories": [repo.split("/")[1]],
                    "permissions": {
                        "contents": "write" if drafts else "read",
                        "pull_requests": "write" if comments or drafts else "read",
                    },
                },
            )
            .raise_for_status()
            .json()
        )
    gh = GitHub()
    gh.client = httpx.Client(
        base_url="https://api.github.com",
        trust_env=False,
        timeout=35,
        headers={"Authorization": "Bearer " + result["token"]},
    )
    return gh, iid


def inline(changes, files):
    """Only propose single-line replacements on actual right-side additions."""
    notes = []
    for file in files:
        path = file["filename"]
        if path not in changes or not re.fullmatch(r"[\w./-]+", path):
            continue
        old, new = [s.decode().splitlines() for s in changes[path]]
        if len(old) != len(new):
            continue
        line = None
        for row in file.get("patch", "").splitlines():
            hit = re.match(r"^@@ -[0-9,]+ \+(\d+)", row)
            if hit:
                line = int(hit[1])
            elif line and row.startswith(("+", " ")):
                if (
                    row.startswith("+")
                    and line <= len(old)
                    and row[1:] == old[line - 1] != new[line - 1]
                ):
                    replacement = new[line - 1]
                    if (
                        len(replacement) <= 300
                        and "`" not in replacement
                        and "@" not in replacement
                        and "<" not in replacement
                    ):
                        notes.append(
                            {
                                "path": path,
                                "line": line,
                                "side": "RIGHT",
                                "body": "This line is part of the patch that passed the failing suite. Review all proposed changes together.\n\n```suggestion\n"
                                + replacement
                                + "\n```",
                            }
                        )
                line += 1
    return notes[:8]


class Listener:
    def __init__(self, repo, language, connect, db, comments=False, drafts=False):
        if (
            not REPO.fullmatch(repo)
            or repo.split("/")[-1] in {".", ".."}
            or language not in poly.LANGS
        ):
            raise ValueError("Invalid repository or language")
        self.repo, self.lang, self.connect, self.db = repo, language, connect, db
        self.comments, self.drafts = comments, drafts
        self.lock = threading.Lock()
        self.base = "/repos/" + repo

    def process(self, number, expected, iid=None):
        with self.lock:
            gh, installed = self.connect()
            try:
                if iid is not None and installed != iid:
                    return "ignored"
                path = self.base + f"/pulls/{number}"

                def current():
                    if number:
                        pr = gh.api("GET", path)
                        if (
                            pr["state"] != "open"
                            or pr.get("draft")
                            or pr["head"]["ref"].startswith("akuma/repair-")
                            or (pr["head"].get("repo") or {}).get("full_name")
                            != self.repo
                        ):
                            return None
                        return pr["head"]["sha"], pr["base"]["sha"], pr["head"]["ref"]
                    branch = gh.api("GET", self.base)["default_branch"]
                    return gh.head(self.repo, branch)[0], None, branch

                rev = current()
                if (
                    not rev
                    or rev[0] != expected
                    or not SHA.fullmatch(expected)
                    or (number and not SHA.fullmatch(rev[1]))
                ):
                    return "stale"
                key = json.dumps(
                    [
                        installed,
                        self.repo,
                        self.lang,
                        number,
                        rev,
                        self.comments,
                        self.drafts,
                    ]
                )
                with sqlite3.connect(self.db) as db:
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, result TEXT)"
                    )
                    if not db.execute(
                        "INSERT OR IGNORE INTO jobs VALUES (?, 'running')", (key,)
                    ).rowcount:
                        return "duplicate"
                try:
                    outcome = self.evaluate(gh, path, number, rev, current)
                except Exception:
                    with db:
                        db.execute("DELETE FROM jobs WHERE id=?", (key,))
                    raise
                with db:
                    db.execute("UPDATE jobs SET result=? WHERE id=?", (outcome, key))
                return outcome
            finally:
                gh.close()

    def evaluate(self, gh, path, number, rev, current):
        sha, base, branch = rev
        with tempfile.TemporaryDirectory() as folder:

            def load(ref):
                root = Path(folder) / ref
                got, tree, _ = gh.download(
                    {"name": self.repo, "branch": ref}, root, self.lang
                )
                if got != ref:
                    raise Problem("Snapshot moved")
                return poly.read(root, self.lang), tree

            head, tree = load(sha)
            changes = {}
            if number:
                original = load(base)[0] if base != sha else head
                report = poly.judge(original, head, self.lang)
                verdict = report["verdict"]
                if self.comments:
                    after = report["original"]["after"]
                    payload = {
                        "event": "COMMENT",
                        "commit_id": sha,
                        "body": f"**AKUMA · {verdict}** on `{sha[:12]}` ({self.lang})\n\nOriginal suite on this revision — {after.get('passed', 0)} passed, {after.get('failed', 0)} failed. Only the indexed module was tested.\n\n"
                        + "\n".join("- " + s for s in report["flags"]),
                    }
                    if (
                        verdict == "BLOCK"
                        and after["verdict"] == "FAIL"
                        and not report["proposed"]
                    ):
                        poly.repair(head, self.lang, verified=changes)
                        if changes:
                            files = gh.api(
                                "GET", path + "/files", params={"per_page": 100}
                            )
                            notes = inline(changes, files)
                            if (
                                notes
                                and len(notes) == len(changes)
                                and len({n["path"] for n in notes}) == len(changes)
                            ):
                                payload["comments"] = notes
                    if current() != rev:
                        return "stale"
                    gh.api("POST", path + "/reviews", json=payload)
                return verdict
            if not self.drafts:
                return poly.run(head, self.lang, poly.image_for(self.lang))["verdict"]
            result = poly.repair(head, self.lang, verified=changes)
            if not changes or result["verdict"] != "PASS":
                return "no verified fix"
            patched = {**head, **{k: v[1] for k, v in changes.items()}}
            check = poly.judge(head, patched, self.lang)
            if check["verdict"] != "CHECKS_PASSED" or current() != rev:
                return "withheld"
            return gh.draft(
                {"name": self.repo, "branch": branch, "push": True},
                sha,
                tree,
                changes,
                sha,
                f"AKUMA reproduced {result['before']['failed']} failing checks on `{sha}`. The candidate passed {result['after']['passed']} checks and a separate comparison against the original suite. Review this automated {self.lang} patch before merging.",
            )

    def safe(self, *args):
        try:
            print("AKUMA", args[0], args[1][:12], self.process(*args), flush=True)
        except Exception as exc:  # noqa: BLE001 - redact transport errors at worker boundary
            print("AKUMA job failed", type(exc).__name__, flush=True)

    def poll(self):
        gh, _ = self.connect()
        try:
            branch = gh.api("GET", self.base)["default_branch"]
            jobs = [(0, gh.head(self.repo, branch)[0])]
            for page in range(1, 11):
                rows = gh.api(
                    "GET",
                    self.base + "/pulls",
                    params={"state": "open", "per_page": 100, "page": page},
                )
                jobs.extend(
                    (p["number"], p["head"]["sha"])
                    for p in rows
                    if not p["draft"]
                    and (p["head"].get("repo") or {}).get("full_name") == self.repo
                    and not p["head"]["ref"].startswith("akuma/repair-")
                )
                if len(rows) < 100:
                    break
        finally:
            gh.close()
        for job in jobs:
            self.safe(*job)


def server(listener, secret):
    if len(secret) < 32:
        raise ValueError("Use a random secret of at least 32 bytes")
    app = FastAPI(openapi_url=None)
    slots = threading.BoundedSemaphore(12)

    def worker(*args):
        try:
            listener.safe(*args)
        finally:
            slots.release()

    @app.post("/github", status_code=202)
    async def github(request: Request, tasks: BackgroundTasks):
        raw = bytearray()
        async for part in request.stream():
            if len(raw) + len(part) > 2_000_000:
                raise HTTPException(413)
            raw.extend(part)
        expected = "sha256=" + hmac.new(secret, raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(
            expected.encode(), request.headers.get("x-hub-signature-256", "").encode()
        ):
            raise HTTPException(403)
        event = request.headers.get("x-github-event")
        if event == "ping":
            return {"pong": True}
        try:
            obj = json.loads(raw)
            repo = obj["repository"]
            if repo["full_name"] != listener.repo:
                return {"ignored": True}
            if event == "pull_request" and obj["action"] in {
                "opened",
                "synchronize",
                "reopened",
                "ready_for_review",
            }:
                number = int(obj["number"])
                if number <= 0:
                    raise ValueError
                sha = obj["pull_request"]["head"]["sha"]
            elif (
                event == "push"
                and obj["ref"] == "refs/heads/" + repo["default_branch"]
                and not obj.get("deleted")
            ):
                number, sha = 0, obj["after"]
            else:
                return {"ignored": True}
            iid = int(obj["installation"]["id"])
            if not SHA.fullmatch(sha):
                raise ValueError
        except (TypeError, ValueError, KeyError, RecursionError):
            raise HTTPException(400) from None
        if not slots.acquire(False):
            raise HTTPException(503)
        tasks.add_task(worker, number, sha, iid)
        return {"queued": True}

    return app


def github_app(
    repo: str,
    language: str = "python",
    comments: bool = False,
    drafts: bool = False,
    webhook: bool = False,
    port: int = typer.Option(8791, min=1024, max=65535),
    once: bool = False,
):
    """Monitor one installed repository. Writes require explicit flags."""
    import uvicorn

    from akuma.interfaces.app_setup import home_dir

    home = home_dir()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = os.environ.get("AKUMA_APP_ID")
    pem = os.environ.get("AKUMA_APP_KEY_FILE")
    secret = os.environ.get("AKUMA_WEBHOOK_SECRET", "")
    if identity and pem:
        key = Path(pem).read_bytes()
    elif not identity and not pem and (home / "github-app.json").is_file():
        profile = json.loads((home / "github-app.json").read_text(encoding="utf8"))
        identity, key = profile["id"], profile["pem"].encode()
        secret = secret or profile.get("secret", "")
    else:
        raise typer.BadParameter(
            "Run akuma github-setup or set AKUMA_APP_ID and AKUMA_APP_KEY_FILE"
        )
    if webhook and len(secret.encode()) < 32:
        raise typer.BadParameter("A webhook secret of at least 32 bytes is required")

    def connect():
        return installation(repo, identity, key, comments, drafts)

    listener = Listener(repo, language, connect, home / "app.sqlite", comments, drafts)
    if webhook:
        uvicorn.run(
            server(listener, secret.encode()),
            host="127.0.0.1",
            port=port,
            access_log=False,
            proxy_headers=False,
        )
    else:
        while True:
            try:
                listener.poll()
            except Exception as exc:  # noqa: BLE001 - redact transport errors at worker boundary
                typer.echo("GitHub App polling failed " + type(exc).__name__, err=True)
                if once:
                    raise typer.Exit(1) from None
            if once:
                break
            time.sleep(90)
