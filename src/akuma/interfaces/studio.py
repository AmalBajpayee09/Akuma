"""Single-operator, loopback Studio. Repository code always uses Docker."""

import subprocess
import tempfile
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict

from akuma.core.models import Budget, Run, digest, now
from akuma.core.service import run_project
from akuma.core.workspace import Workspace
from akuma.evidence import capsule
from akuma.interfaces.github import GitHub, Problem
from akuma.repair.studio import prepare, reconstruct

DEMO = {
    "name": "akuma/shipping-demo",
    "branch": "main",
    "private": False,
    "push": False,
}


def sample(folder):
    """Constant, bundled inputs only. No downloaded code or repository paths."""
    root = folder / "shipping"
    root.mkdir()
    (root / "pricing.py").write_bytes(
        b'def ships_free(total):\n    """Shipping is free from 500 inclusive."""\n    return total > 500\n'
    )
    (root / "test_pricing.py").write_bytes(
        b"from pricing import ships_free\n\ndef test_boundary():\n    assert ships_free(500)\n\ndef test_below():\n    assert not ships_free(499)\n\ndef test_above():\n    assert ships_free(501)\n"
    )
    patch = folder / "reviewed.diff"
    patch.write_bytes(
        b"--- a/pricing.py\n+++ b/pricing.py\n@@ -3 +3 @@\n-    return total > 500\n+    return total >= 500\n"
    )
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "pricing.py", "test_pricing.py"],
        ["commit", "-qm", "Shipping example"],
    ):
        subprocess.run(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "-c",
                "user.name=Akuma",
                "-c",
                "user.email=demo@example.invalid",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            cwd=root,
            timeout=10,
            capture_output=True,
            check=True,
        )
    return Workspace(root, True, patch)


class Project:
    def __init__(self, folder, repo, gh):
        self.repo = repo
        self.id = uuid4().hex
        self.spec = None
        self.sha = self.tree = None
        self.demo = repo is DEMO
        if self.demo:
            self.workspace = sample(folder)
        else:
            root = folder / "snapshot"
            self.sha, self.tree, oracle = gh.download(repo, root)
            self.spec = prepare(root, self.sha, oracle)
            self.workspace = Workspace(root)
        self.replays = {}
        self.prs = {}
        self.folder = folder

    def details(self):
        return dict(
            **self.repo,
            id=self.id,
            demo=self.demo,
            sha=self.sha,
            repair=self.demo or bool(self.spec),
        )

    def result(self, rid):
        run = self.workspace.get(rid)
        if (
            run.status != "PASSED"
            or run.verdict != "VERIFIED"
            or not run.finished_at
            or not run.candidate_diff
        ):
            raise Problem("Only verified repairs can be replayed.")
        return run

    def bundle(self, rid):
        self.result(rid)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "evidence.zip"
            capsule.export(rid, out)
            return out.read_bytes()

    def replay(self, rid):
        run = self.result(rid)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "proof.zip"
            capsule.export(rid, path)
            fresh = capsule.replay(
                path,
                self.workspace.root,
                trusted_local=self.demo,
                docker=not self.demo,
                spec=self.spec,
            )
        if self.sha and fresh.commit != self.sha:
            raise Problem("Source changed.")
        self.replays[rid] = dict(
            id=fresh.run_id, hash=digest(run.candidate_diff.encode())
        )

    def publish(self, gh, rid, approval):
        run = self.result(rid)
        proof = self.replays.get(rid)
        if (
            self.demo
            or not proof
            or not self.repo["push"]
            or rid in self.prs
            or run.commit != self.sha
            or not approval
            or approval != proof["hash"]
            or approval != digest(run.candidate_diff.encode())
        ):
            raise Problem("Review and replay the exact patch before publishing.")
        fresh = self.result(proof["id"])
        if fresh.candidate_diff != run.candidate_diff or fresh.commit != self.sha:
            raise Problem("Replay mismatch.")
        changes = reconstruct(self.workspace.root, self.spec, run)
        body = (
            f"## Akuma verification\n\nBase `{self.sha}`\n\n"
            f"- {sum(c.status == 'fail' for c in run.cases)} reproduced failures\n"
            f"- {len(run.regression)} regression checks passed\n"
            f"- {len(run.challenger) - len(run.regression)} extra checks passed\n"
            f"- Verified again in Docker without model inference\n\n"
            f"Patch SHA-256 `{approval}`\n\nSelected Python snapshot only. Please review and run project CI."
        )
        self.prs[rid] = gh.draft(self.repo, self.sha, self.tree, changes, rid, body)
        return self.prs[rid]


class Studio:
    def __init__(self, model="qwen2.5-coder:1.5b"):
        self.model = model
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.gh = GitHub()
        self.lock = Lock()
        self.allowed = {}
        self.projects = {}
        self.busy = None
        self.stop = Event()
        self.issue = None
        self.thread = None
        self.project = None

    def close(self):
        self.stop.set()
        self.gh.close()
        if self.thread:
            self.thread.join()
        self.temp.cleanup()

    def current(self, key):
        if not self.project or self.project.id != key:
            raise Problem("Project changed. Refresh Studio.")
        return self.project

    def start(self, action, project, rid=None):
        with self.lock:
            if self.busy:
                raise Problem("A job is already running.")
            self.stop = Event()
            self.issue = None
            ident = uuid4()
            if action == "select":
                repo = DEMO if project == "sample" else self.allowed.get(project)
                if not repo:
                    raise Problem("Choose a listed repository.")
            else:
                p = self.current(project)
                if action == "repair" and not (p.demo or p.spec):
                    raise Problem("This project needs repair examples.")
                if action == "replay":
                    p.result(rid)
                elif action not in ("analyze", "repair"):
                    raise Problem("Invalid action.")
            self.busy = dict(action=action, id=rid if action == "replay" else ident.hex)

            def worker():
                pending = None
                try:
                    if action == "select":
                        if project == "sample" and "sample" in self.projects:
                            self.project = self.projects["sample"]
                            return
                        folder = self.folder / ident.hex
                        folder.mkdir()
                        new = Project(folder, repo, self.gh)
                        if project == "sample":
                            self.projects["sample"] = new
                        self.project = new
                    elif action == "replay":
                        p.replay(rid)
                    else:
                        w = p.workspace
                        pending = Run(
                            run_id=ident.hex,
                            budget=Budget(),
                            repo_id=w.repo_id,
                            mode=action,
                            runner="trusted-local" if p.demo else "docker",
                            config_hash=digest(b"queued"),
                        )
                        w.store.save(pending, "QUEUED")
                        kwargs = {}
                        if action == "repair":
                            kwargs = (
                                dict(candidate=w.candidate)
                                if p.demo
                                else dict(
                                    spec=p.spec, provider="ollama", model=self.model
                                )
                            )
                        run_project(
                            w.root,
                            trusted_local=p.demo,
                            docker=not p.demo,
                            mode=action,
                            _id=ident,
                            _cancel=self.stop,
                            **kwargs,
                        )
                except Exception as e:
                    self.issue = (
                        str(e)
                        if isinstance(e, Problem)
                        else "Operation failed. Check Git, Docker, source and model availability."
                    )
                    if pending:
                        pending.status = "INCONCLUSIVE"
                        pending.finished_at = now()
                        pending.reason = self.issue
                        w.store.save(pending, "REPORT")
                finally:
                    with self.lock:
                        self.busy = None

            self.thread = Thread(target=worker)
            self.thread.start()
            return ident.hex


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["analyze", "repair", "replay", "select", "cancel"]
    project: str
    run: str | None = None


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project: str
    run: str
    patch_hash: str
    confirm: Literal["CREATE_DRAFT"]


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project: str
    mode: Literal["arena", "counterexample", "judge"]
    rule: str = ""
    left: str = ""
    right: str = ""
    url: str = ""
    include: str = ""


def routes(app, studio):
    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return Path(__file__).with_name("studio.html").read_text(encoding="utf8")

    @app.get("/session")
    def session():
        g = studio.gh
        p = studio.project
        return dict(
            login=g.login,
            code=g.code,
            connecting=g.connecting,
            issue=studio.issue or g.error,
            busy=studio.busy,
            project=p.details() if p else None,
            runs=p.workspace.recent() if p else [],
            model=studio.model,
        )

    @app.post("/lab")
    def lab(job: Experiment):
        from akuma.lab import engine, judge
        from akuma.lab.patch import apply

        with studio.lock:
            if studio.busy:
                raise Problem("Another run is active.")
            project = studio.current(job.project)
            studio.busy = dict(action=job.mode, id=uuid4().hex)
        try:
            if job.mode == "judge":
                a, b, source = judge.remote(
                    job.url, job.include.split(), allow_token=False
                )
                return dict(judge.judge(a, b), source=source)
            base = engine.read(project.workspace.root)
            rule = (
                engine.Rule.model_validate_json(job.rule) if job.rule.strip() else None
            )
            if job.mode == "arena":
                return engine.arena(
                    base,
                    {
                        key: apply(base, (text.rstrip("\n") + "\n").encode())
                        for key, text in (("A", job.left), ("B", job.right))
                    },
                    rule,
                )
            if rule is None:
                raise Problem("Enter a JSON rule for this function.")
            return engine.counterexample(base, rule)
        except Problem:
            raise
        except ValueError as exc:
            raise Problem(
                "Check the rule, patch context, PR URL and selected Python paths."
            ) from exc
        except Exception as exc:
            raise Problem(
                "Check Docker, the runner image and GitHub availability."
            ) from exc
        finally:
            with studio.lock:
                studio.busy = None

    @app.post("/connect")
    def connect():
        studio.gh.connect()
        return {"started": True}

    @app.get("/repos")
    def repos(page: int = Query(1, ge=1, le=100)):
        try:
            items = studio.gh.repos(page)
        except Problem:
            raise
        except Exception:
            raise Problem("Cannot list repositories.") from None
        for item in items:
            studio.allowed[item["name"]] = item
        return items

    @app.post("/action")
    def action(job: Action):
        if job.action == "cancel":
            with studio.lock:
                studio.current(job.project)
                if (
                    studio.busy
                    and studio.busy["action"] in ("analyze", "repair")
                    and studio.busy["id"] == job.run
                ):
                    studio.stop.set()
            return {}
        return {"id": studio.start(job.action, job.project, job.run)}

    @app.get("/report/{key}/{rid}")
    def report(key: str, rid: str):
        p = studio.current(key)
        try:
            r = p.workspace.get(rid)
        except (ValueError, OSError):
            raise HTTPException(404, "Report unavailable")
        return dict(run=r.model_dump(), replay=p.replays.get(rid), pr=p.prs.get(rid))

    @app.get("/capsule/{key}/{rid}")
    def archive(key: str, rid: str):
        return Response(studio.current(key).bundle(rid), media_type="application/zip")

    @app.post("/draft")
    def draft(approval: Approval):
        with studio.lock:
            if studio.busy:
                raise Problem("Wait for the current job.")
            try:
                return {
                    "url": studio.current(approval.project).publish(
                        studio.gh, approval.run, approval.patch_hash
                    )
                }
            except Problem:
                raise
            except Exception:
                raise Problem(
                    "Draft status uncertain. Check GitHub before retrying."
                ) from None
