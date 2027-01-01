"""Single-operator, loopback Studio. Repository code always uses Docker."""

import json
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
    def __init__(
        self,
        model="qwen2.5-coder:1.5b",
        history_repo=None,
        app_port=None,
        app_origin=None,
        ghost_auth="none",
        module_root=None,
        allow_action=None,
    ):
        self.allow_action = allow_action or []
        self.checks = None
        self.marked_files = {}
        self.module_root = module_root.resolve(strict=True) if module_root else None
        self.app_origin = app_origin
        self.ghost_auth = ghost_auth
        self.history_repo = history_repo.resolve(strict=True) if history_repo else None
        self.app_port = app_port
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

    def check_head(self, key):
        with self.lock:
            p = self.current(key)
            if self.busy or p.demo:
                raise Problem("Choose an idle GitHub snapshot.")
        try:
            sha, _ = self.gh.head(p.repo["name"], p.repo["branch"])
        except Exception as exc:
            raise Problem("Could not refresh the connected branch.") from exc
        if sha == p.sha:
            return {"changed": False}
        return {"changed": True, "run": self.start("analyze", key, refresh=True)}

    def start(self, action, project, rid=None, *, refresh=False):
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
                nonlocal p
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
                        if refresh:
                            folder = self.folder / ident.hex
                            folder.mkdir()
                            p = Project(folder, p.repo, self.gh)
                            self.project = p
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
    mode: Literal[
        "arena",
        "impact",
        "issue",
        "battle",
        "source-duel",
        "counterexample",
        "judge",
        "timeline",
        "repair-module",
        "check-suites",
        "dependencies",
        "understand",
        "guard",
        "monorepo",
        "mutation",
        "passport",
        "replay-passport",
        "ghost",
    ]
    language: Literal["python", "javascript", "typescript", "go", "java"] = "python"
    guard_action: Literal["check", "status", "history", "start", "stop"] = "status"
    package_scope: bool = False
    dependency_action: Literal["mark", "diff", "plan", "run", "compare"] = "plan"
    check_mode: Literal["scan", "all", "changed", "selected", "watch", "fix"] = "scan"
    selected: list[str] | None = None
    local_model: bool = False
    source: str = ""
    good: str = ""
    bad: str = ""
    test: str = ""
    record: str = ""
    journey: str = ""
    rule: str = ""
    submissions: list[str] | None = None
    left: str = ""
    right: str = ""
    url: str = ""
    expectation: str = ""
    booking_sample: bool = False
    remember: bool = False
    include: str = ""


def routes(app, studio):
    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.get("/", response_class=HTMLResponse)
    def index(lens: bool = False):
        if lens:
            return Path(__file__).with_name("lens.html").read_text(encoding="utf8")
        return Path(__file__).with_name("studio.html").read_text(encoding="utf8")

    @app.get("/session")
    def session():
        g = studio.gh
        p = studio.project
        return dict(
            history_repo=studio.history_repo.name if studio.history_repo else None,
            module_root=studio.module_root.name if studio.module_root else None,
            app_port=studio.app_port,
            app_origin=studio.app_origin,
            ghost_auth=studio.ghost_auth,
            actions=studio.allow_action,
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
        from akuma.lab import engine, judge, tools
        from akuma.lab.patch import apply

        with studio.lock:
            if studio.busy:
                raise Problem("Another run is active.")
            project = studio.current(job.project)
            studio.busy = dict(action=job.mode, id=uuid4().hex)
        try:
            if job.mode == "guard":
                from akuma.lab.guard import ERRORS, manage

                if not studio.module_root:
                    raise Problem("Start Studio with --module-root PATH.")
                try:
                    return manage(studio.module_root, job.language, job.guard_action)
                except ERRORS as exc:
                    raise Problem(
                        "Check the selected language, module layout, worker status and Docker image."
                    ) from exc
            if job.mode == "understand":
                from akuma.intelligence.understand import understand

                try:
                    return understand(studio.module_root or project.workspace.root, job.selected or [])
                except (OSError, ValueError, RuntimeError, OverflowError) as exc:
                    raise Problem("Check repository paths, permissions and map limits.") from exc
            if job.mode == "dependencies":
                from akuma.core.models import digest
                from akuma.lab.affected import review
                from akuma.lab.poly import read

                root = studio.module_root or project.workspace.root
                action = job.dependency_action
                try:
                    files = read(root, job.language)
                    changed = job.selected or []
                    if action in ("mark", "diff"):
                        if not studio.module_root:
                            raise Problem("Start Studio with --module-root PATH.")
                        now = {k: digest(v) for k, v in files.items()}
                        if action == "mark":
                            studio.marked_files[job.language] = now
                            return {
                                "message": f"Remembered {len(now)} indexed files. Save an edit and choose Find saved edits."
                            }
                        before = studio.marked_files.get(job.language)
                        if before is None:
                            raise Problem("Remember current files before editing.")
                        changed = sorted(
                            k
                            for k in now.keys() | before.keys()
                            if now.get(k) != before.get(k)
                        )
                        if not changed:
                            return {
                                "message": "No indexed changes since the last baseline."
                            }
                    execute = action in ("run", "compare")
                    if execute and job.source != engine.fingerprint(files):
                        raise Problem(
                            "Files changed. Trace impact again before running."
                        )
                    return review(
                        root,
                        changed,
                        run=execute,
                        compare=action == "compare",
                        package_scope=job.package_scope,
                        language=job.language,
                        files=files,
                    )
                except (ValueError, OSError, RecursionError) as exc:
                    raise Problem(
                        "Check the module, graph limits and Docker image. Use 1–128 relative changes."
                    ) from exc
            if job.mode == "check-suites":
                from akuma.lab.mono import Session

                root = studio.module_root or project.workspace.root
                if not studio.checks or studio.checks[0] != root:
                    studio.checks = (root, Session())
                try:
                    return studio.checks[1].review(root, job.check_mode, job.selected)
                except (ValueError, OSError) as exc:
                    raise Problem(
                        "Rescan the checkout. Check the selection, links and limits of 64 suites and 200,000 files."
                    ) from exc
            if job.mode in ("monorepo", "repair-module"):
                from akuma.lab import mono, poly

                if not studio.module_root:
                    raise Problem("Choose a local checkout with --module-root.")
                if job.mode == "monorepo":
                    return mono.verify(studio.module_root)
                return poly.repair(
                    poly.read(studio.module_root, job.language),
                    job.language,
                    source=job.source.strip() or None,
                    model=studio.model if job.local_model else None,
                )
            if job.mode == "timeline":
                if not studio.history_repo:
                    raise Problem(
                        "Start Studio with --history-repo pointing to your trusted Git checkout."
                    )
                return tools.timeline(
                    studio.history_repo,
                    job.good.strip(),
                    job.bad.strip(),
                    job.test.strip(),
                    job.include.split(),
                )
            if job.mode == "ghost":
                from akuma.lab.ghost import ghost

                with tempfile.TemporaryDirectory() as folder:
                    spec = Path(folder) / "journey.json"
                    spec.write_text(job.journey, encoding="utf8")
                    sample = Path(folder) / "checkout.html"
                    sample.write_bytes(
                        b'<!doctype html><html lang="en"><meta charset="utf-8"><title>Shipping check</title>\n<label>Total <input type="number" id="total"></label>\n<button id="quote">Check shipping</button><output id="result"></output>\n<script>\ndocument.querySelector(\'#quote\').onclick = () => {\n  document.querySelector(\'#result\').textContent =\n    Number(document.querySelector(\'#total\').value) >= 500 ? \'Free shipping\' : \'Standard shipping\';\n};\n</script></html>\n'
                    )
                    return ghost(
                        sample,
                        spec,
                        True,
                        port=studio.app_port,
                        site=studio.app_origin,
                        auth=studio.ghost_auth,
                        actions=studio.allow_action,
                    )
            if job.mode == "issue":
                from akuma.lab import issues

                model = studio.model if job.local_model else None
                if job.remember and not model:
                    raise Problem("Enable local Ollama to use repair memory.")
                repository = None
                if job.remember and not job.url.strip():
                    repository = (
                        ("sample:booking" if job.booking_sample else "sample:shipping")
                        if project.demo
                        else "github:" + project.repo["name"].lower()
                    )
                if job.booking_sample:
                    if not project.demo or any(
                        (job.expectation, job.url, job.good, job.include)
                    ):
                        raise Problem(
                            "Open the sample project to try the booking example."
                        )
                    return issues.describe(
                        {
                            "booking.py": b"from policy import valid\n\ndef book(n):\n    return n > 1 and valid(n)\n",
                            "policy.py": b"def valid(n):\n    return n < 5\n",
                            "test_booking.py": (
                                b"from booking import book\n"
                                b"def test_outside(): assert not book(0) and not book(6)\n"
                                b"def test_inside(): assert book(3)\n"
                            ),
                        },
                        "book should return true for 1.\nbook should return true for 5.",
                        model=model,
                        repository=repository,
                    )
                if job.expectation.strip():
                    if job.url.strip() or job.good.strip():
                        raise Problem(
                            "Choose a GitHub issue or a local expectation without a revision."
                        )
                    return issues.describe(
                        engine.read(project.workspace.root, job.include.split()),
                        job.expectation.strip(),
                        model=model,
                        repository=repository,
                    )
                if not job.url.strip() and project.demo:
                    return issues.reproduce(
                        engine.read(project.workspace.root),
                        issues.extract(issues.SAMPLE),
                        {"sample": "shipping"},
                        model=model,
                        repository=repository,
                    )
                return issues.remote(
                    job.url.strip(),
                    job.good.strip(),
                    job.include.split(),
                    model=model,
                    remember=job.remember,
                )
            if job.mode == "judge":
                a, b, source = judge.remote(
                    job.url,
                    job.include.split(),
                    allow_token=False,
                    language=job.language,
                )
                if job.language != "python":
                    from akuma.lab import poly

                    return dict(poly.judge(a, b, job.language), source=source)
                return dict(judge.judge(a, b), source=source)
            base = engine.read(project.workspace.root)
            if job.mode == "source-duel":
                from akuma.lab.duel import Bundle, evaluate_bundle

                return evaluate_bundle(
                    base,
                    Bundle(
                        format="akuma-source-1",
                        path=job.source.strip(),
                        requirement=job.rule,
                        candidates=job.submissions or [],
                    ),
                )
            if job.mode == "replay-passport":
                return tools.replay(base, json.loads(job.record))
            rule = (
                engine.Rule.model_validate_json(job.rule) if job.rule.strip() else None
            )
            patch = (job.left.rstrip("\n") + "\n").encode()
            if job.mode == "impact":
                return engine.impact(base, patch, rule)
            if job.mode == "mutation":
                return tools.mutate(
                    apply(base, patch) if job.left.strip() else base,
                    job.source.strip(),
                    5,
                    rule,
                )
            if job.mode == "passport" and rule:
                return tools.seal(base, rule, patch)
            if job.mode == "battle":
                from akuma.lab.battle import compare

                if (
                    not job.submissions
                    or not 2 <= len(job.submissions) <= 8
                    or not rule
                ):
                    raise Problem("Enter a rule and two to eight Python patches.")
                entries = [
                    (
                        chr(65 + i),
                        (text.replace("\r\n", "\n").rstrip("\n") + "\n").encode(),
                    )
                    for i, text in enumerate(job.submissions)
                ]
                return compare(base, entries, rule)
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
        except (TypeError, KeyError, ValueError, AttributeError) as exc:
            if job.mode in ("monorepo", "repair-module"):
                raise Problem(
                    "Check module root, selected language and source path."
                ) from exc
            if job.mode == "timeline":
                raise Problem(
                    "Check full hashes, first-parent distance and Python paths."
                ) from exc
            if job.mode == "ghost":
                raise Problem(
                    "Check session settings, journey JSON and end with a visible text expectation."
                ) from exc
            if job.mode == "replay-passport":
                raise Problem("Check passport JSON, source and image match.") from exc
            raise Problem(
                "Check the rule, patch context, PR URL and selected Python paths."
            ) from exc
        except Exception as exc:
            if job.mode == "ghost":
                raise Problem(
                    "Check Playwright, Chromium and the configured local app."
                ) from exc
            raise Problem(
                "Check Docker, the runner image and GitHub availability."
            ) from exc
        finally:
            with studio.lock:
                studio.busy = None

    @app.get("/automation/{key}")
    def automation(key: str):
        from akuma.interfaces.bot import activity

        with studio.lock:
            project = studio.current(key)
            if project.demo:
                raise Problem("Select a connected repository.")
            name = project.repo["name"]
        return activity(name)

    @app.post("/watch/{key}")
    def watch_head(key: str):
        return studio.check_head(key)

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
