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
from akuma.lab import lens, poly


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
        if (
            len(old) != len(new)
            or sum(a != b for a, b in zip(old, new, strict=False)) != 1
        ):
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


class UnknownPublication(Exception):
    """A remote write might have completed. Never automatically replay it."""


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

    def key(self, installed, number, sha):
        # Base branch churn must not cause repeated reviews on unchanged PRs.
        return json.dumps(
            [
                installed,
                self.repo,
                self.lang,
                number,
                sha,
                self.comments if number else self.drafts,
            ]
        )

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
                key = self.key(installed, number, expected)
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
                except UnknownPublication:
                    outcome = "check GitHub before retrying"
                except Exception:
                    with db:
                        db.execute("DELETE FROM jobs WHERE id=?", (key,))
                    raise
                with db:
                    if outcome == "stale":
                        db.execute("DELETE FROM jobs WHERE id=?", (key,))
                    else:
                        db.execute(
                            "UPDATE jobs SET result=? WHERE id=?", (outcome, key)
                        )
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
                    files = gh.api("GET", path + "/files", params={"per_page": 100})
                    evidence = lens.analyze(files)
                    if evidence["findings"]:
                        evidence["limited"] |= len(files) == 100
                        payload["body"] += "\n\n" + lens.markdown(evidence)
                    if (
                        verdict == "BLOCK"
                        and after["verdict"] == "FAIL"
                        and not report["proposed"]
                    ):
                        poly.repair(head, self.lang, verified=changes)
                        if changes:
                            notes = inline(changes, files)
                            if (
                                notes
                                and len(notes) == len(changes)
                                and len({n["path"] for n in notes}) == len(changes)
                            ):
                                payload["comments"] = notes
                    if current() != rev:
                        return "stale"
                    try:
                        gh.api("POST", path + "/reviews", json=payload)
                    except (httpx.HTTPError, Problem, ValueError) as error:
                        raise UnknownPublication from error
                return verdict
            if not self.drafts:
                return poly.run(head, self.lang, poly.image_for(self.lang))["verdict"]
            result = poly.repair(head, self.lang, verified=changes)
            if not changes or result["verdict"] != "PASS":
                if result["before"]["verdict"] == "PASS":
                    return "PASS"
                if result["before"]["verdict"] != "FAIL":
                    return "INCONCLUSIVE"
                return "no verified fix"
            patched = {**head, **{k: v[1] for k, v in changes.items()}}
            check = poly.judge(head, patched, self.lang)
            if check["verdict"] != "CHECKS_PASSED" or current() != rev:
                return "withheld"
            try:
                return gh.draft(
                    {"name": self.repo, "branch": branch, "push": True},
                    sha,
                    tree,
                    changes,
                    sha,
                    f"AKUMA reproduced {result['before']['failed']} failing checks on `{sha}`. The candidate passed {result['after']['passed']} checks and a separate comparison against the original suite. Review this automated {self.lang} patch before merging.",
                )

            except (httpx.HTTPError, Problem, ValueError) as error:
                raise UnknownPublication from error

    def safe(self, *args):
        try:
            outcome = self.process(*args)
            print("AKUMA", args[0], args[1][:12], outcome, flush=True)
            return outcome
        except Exception as exc:  # noqa: BLE001 - redact transport errors at worker boundary
            print("AKUMA job failed", type(exc).__name__, flush=True)
            return "worker error"

    def poll(self):
        gh, installed = self.connect()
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
        # Filter completed heads before requesting a new installation token per job.
        with sqlite3.connect(self.db) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, result TEXT)"
            )
            previous = {}
            for job in jobs:
                row = db.execute(
                    "SELECT result FROM jobs WHERE id=?", (self.key(installed, *job),)
                ).fetchone()
                if row:
                    previous[job] = row[0]
        # Complete the cycle even after a failed check. Cached failures must
        # also fail subsequent one-shot invocations without remote writes.
        code = 0
        for job in jobs:
            if job in previous:
                outcome = previous[job]
                print("AKUMA cached", job[0], job[1][:12], outcome, flush=True)
            else:
                outcome = self.safe(*job, installed)
            if outcome in {"BLOCK", "FAIL", "no verified fix", "withheld"}:
                code = max(code, 1)
            elif outcome not in {"PASS", "CHECKS_PASSED", "REVIEW"} and not (
                isinstance(outcome, str)
                and outcome.startswith(f"https://github.com/{self.repo}/pull/")
            ):
                code = 2
        return code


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


def check_access(gh, repo):
    """Check the same metadata, contents and pull reads used by polling."""
    base = "/repos/" + repo
    metadata = gh.api("GET", base)
    if metadata["full_name"] != repo:
        raise Problem("Use the exact owner/repository spelling from GitHub.")
    branch = metadata["default_branch"]
    sha, _ = gh.head(repo, branch)
    pulls = gh.api("GET", base + "/pulls", params={"state": "open", "per_page": 1})
    if not isinstance(pulls, list):
        raise Problem("Unexpected pull request response.")
    return {
        "repository": repo,
        "default_branch": branch,
        "sha": sha,
        "pulls_read": True,
    }


def github_app(
    repo: str,
    language: str = "python",
    comments: bool = False,
    drafts: bool = False,
    webhook: bool = False,
    port: int = typer.Option(8791, min=1024, max=65535),
    once: bool = False,
    check: bool = False,
):
    """Monitor one installed repository. Writes require explicit flags."""
    import uvicorn

    from akuma.interfaces.app_setup import home_dir

    if check and (once or webhook or drafts or comments):
        raise typer.BadParameter(
            "--check runs alone without polling or publication flags"
        )
    if once and webhook:
        raise typer.BadParameter("--once applies only to polling")
    home = home_dir()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = os.environ.get("AKUMA_APP_ID")
    pem = os.environ.get("AKUMA_APP_KEY_FILE")
    secret = os.environ.get("AKUMA_WEBHOOK_SECRET", "")
    try:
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
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise typer.BadParameter(
            "Cannot read GitHub App credentials. Check the local profile or key file."
        ) from None
    if webhook and len(secret.encode()) < 32:
        raise typer.BadParameter("A webhook secret of at least 32 bytes is required")

    def connect():
        return installation(repo, identity, key, comments, drafts)

    listener = Listener(repo, language, connect, home / "app.sqlite", comments, drafts)
    if check:
        try:
            gh, _ = connect()
            try:
                typer.echo(json.dumps(check_access(gh, repo)))
            finally:
                gh.close()
        except httpx.HTTPStatusError as exc:
            typer.echo(
                f"GitHub App authentication failed (HTTP {exc.response.status_code}). Check installation and permissions.",
                err=True,
            )
            raise typer.Exit(2) from None
        except Problem as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(2) from None
        except Exception as exc:  # noqa: BLE001 - redact transport and key details
            typer.echo("GitHub App check failed " + type(exc).__name__, err=True)
            raise typer.Exit(2) from None
        return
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
                code = listener.poll()
            except Exception as exc:  # noqa: BLE001 - redact transport errors at worker boundary
                typer.echo("GitHub App polling failed " + type(exc).__name__, err=True)
                if once:
                    raise typer.Exit(2) from None
            if once:
                if code:
                    raise typer.Exit(code)
                break
            time.sleep(90)


def activity(repo):
    """Read only the selected project's recent outcomes. Never parse key files."""
    from akuma.interfaces.app_setup import home_dir

    home = home_dir()
    db = home / "app.sqlite"
    result = {
        "configured": (home / "github-app.json").is_file()
        or bool(
            os.environ.get("AKUMA_APP_ID") and os.environ.get("AKUMA_APP_KEY_FILE")
        ),
        "activity": [],
    }
    if not db.is_file() or db.is_symlink():
        return result
    try:
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1) as conn:
            for key, outcome in conn.execute(
                "SELECT id,result FROM jobs WHERE json_extract(id,'$[1]')=? ORDER BY rowid DESC LIMIT 10",
                (repo,),
            ):
                data = json.loads(key)
                if len(data) != 6:
                    continue
                _, name, lang, num, sha, _ = data
                if name == repo and SHA.fullmatch(sha):
                    result["activity"].append(
                        {
                            "target": f"PR #{num}" if num else "Default branch",
                            "lang": lang,
                            "sha": sha[:12],
                            "result": outcome[:150],
                        }
                    )
    except (sqlite3.Error, TypeError, ValueError):
        pass
    return result
