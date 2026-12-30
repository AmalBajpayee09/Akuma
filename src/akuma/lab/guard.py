"""Local workspace diagnosis. All project execution goes through the Docker runner."""

import difflib
import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import typer

from akuma.core.models import digest
from akuma.lab import affected, engine, memory, mono, multi, poly

ERRORS = (ValueError, OSError, RuntimeError, subprocess.SubprocessError, sqlite3.Error)


@contextmanager
def store(root, language):
    home = Path(os.getenv("AKUMA_HOME", Path.home() / ".akuma")).resolve()
    if home.is_relative_to(root) or language not in poly.LANGS:
        raise ValueError("Check language and keep AKUMA_HOME outside the project")
    key = digest(json.dumps([os.path.normcase(str(root)), language]).encode())
    with memory.database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS guard_log(scope TEXT, entry TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS guard_worker(scope TEXT PRIMARY KEY, token TEXT, state TEXT, updated REAL)"
        )
        yield db, key


def history(root, language):
    with store(root, language) as (db, key):
        rows = db.execute(
            "SELECT entry FROM guard_log WHERE scope=? ORDER BY rowid DESC LIMIT 20",
            (key,),
        )
        return [json.loads(r[0]) for r in rows]


def remember(root, language, report, token=None):
    with store(root, language) as (db, key):
        db.execute("BEGIN IMMEDIATE")
        if (
            token
            and not db.execute(
                "SELECT 1 FROM guard_worker WHERE scope=? AND token=?", (key, token)
            ).fetchone()
        ):
            return
        entry = {k: v for k, v in report.items() if k not in {"patch", "attempts"}}
        db.execute("INSERT INTO guard_log VALUES (?,?)", (key, json.dumps(entry)))
        db.execute(
            "DELETE FROM guard_log WHERE scope=? AND rowid NOT IN (SELECT rowid FROM guard_log WHERE scope=? ORDER BY rowid DESC LIMIT 20)",
            (key, key),
        )


def inspect_tree(root, language):
    suites, _, unsupported = mono.discover(root)
    files = poly.read(root, language)
    kinds = {"node"} if language in ("javascript", "typescript") else {language}
    modules = {}
    for (folder, kind), tests in suites.items():
        if kind in kinds:
            names = [(folder / t).relative_to(root).as_posix() for t in tests]
            if set(names) - files.keys():
                raise ValueError(
                    "Missing test inputs. Use TypeScript for mixed Node sources"
                )
            modules[folder.relative_to(root).as_posix()] = names
    if not modules:
        raise ValueError("No supported tests for the chosen language")
    if language == "go" and any(
        (root / k / "go.mod").exists() for k in modules if k != "."
    ):
        raise ValueError("Choose one Go module")
    return files, modules, len(unsupported) + len(suites) - len(modules)


def patch(files, edits):
    lines = []
    for name, new in sorted(edits.items()):
        for line in difflib.unified_diff(
            files[name].decode().splitlines(True),
            new.splitlines(True),
            "a/" + name,
            "b/" + name,
        ):
            lines.append(
                line
                if line.endswith("\n")
                else line + "\n\\ No newline at end of file\n"
            )
    return "".join(lines)


def investigate(files, language, modules, image, report, limit, active):
    def run(snapshot):
        if not active():
            raise ValueError("Worker stopped")
        return affected.trial(snapshot, language, image, [])

    before = run(files)
    cases = before["cases"]
    failed = {k for k, v in cases.items() if v == "fail"}
    report.update(
        verdict=before["verdict"],
        failed=len(failed),
        tests=len(cases),
        attempts=[],
        causes=[],
    )
    if (
        not cases
        or before["verdict"] == "INCONCLUSIVE"
        or any(v not in ("fail", "pass") for v in cases.values())
    ):
        report.update(
            verdict="INCONCLUSIVE", reason="Need stable test identities and outcomes"
        )
        return
    protected = {path for names in modules.values() for path in names}
    if language == "python" and protected - {case.split("::")[0] for case in cases}:
        report.update(
            verdict="INCONCLUSIVE", reason="Some discovered test files did not run"
        )
        return
    if not failed or before["verdict"] != "FAIL" or not limit:
        return
    for edits in multi.plans(files, None, limit):
        if not edits or any(
            k in protected or poly.locked(k) or k not in files for k in edits
        ):
            continue
        candidate = {**files, **{k: v.encode() for k, v in edits.items()}}
        after = run(candidate)
        report["attempts"].append({"paths": sorted(edits), "verdict": after["verdict"]})
        if after["verdict"] == "PASS" and after["cases"] == dict.fromkeys(
            cases, "pass"
        ):
            evidence = []
            for name in sorted(edits):
                rollback = (
                    before if len(edits) == 1 else run({**candidate, name: files[name]})
                )
                returned = {k for k, v in rollback["cases"].items() if v == "fail"}
                if (
                    rollback["verdict"] != "FAIL"
                    or rollback["cases"].keys() != cases.keys()
                    or not returned
                    or not returned <= failed
                    or any(
                        v not in ("pass", "fail") for v in rollback["cases"].values()
                    )
                ):
                    break
                lines = [
                    i
                    for i, (a, b) in enumerate(
                        zip(
                            files[name].decode().splitlines(), edits[name].splitlines()
                        ),
                        1,
                    )
                    if a != b
                ]
                evidence.append(
                    {
                        "path": name,
                        "lines": lines[:20],
                        "reproduced": len(returned),
                        "case_ids": sorted(digest(k.encode())[:16] for k in returned)[
                            :20
                        ],
                    }
                )
            if len(evidence) == len(edits):
                report.update(
                    causes=evidence,
                    patch=patch(files, edits),
                    candidate="VERIFIED",
                    after_passed=len(cases),
                )
                return
        if len(report["attempts"]) >= limit:
            break
    report["reason"] = "No verified repair within search budget"


def check(root, language, limit=8, token=None):
    root = root.resolve(strict=True)
    if not 0 <= limit <= 20:
        raise ValueError("Invalid search budget")
    past = history(root, language)
    files, modules, excluded = inspect_tree(root, language)
    image = poly.image_for(language)
    snapshot = engine.fingerprint(files)
    hashes = {k: digest(v) for k, v in files.items()}
    previous = past[0] if past else {}
    old = previous.get("hashes", {})
    changes = (
        sorted(k for k in hashes.keys() | old.keys() if hashes.get(k) != old.get(k))
        if old
        else []
    )
    report = {
        "feature": "guard",
        "language": language,
        "time": datetime.now(UTC).isoformat(),
        "snapshot": snapshot,
        "image": image,
        "modules": sorted(modules),
        "outside_scope": excluded,
        "changed": changes[:100],
        "change_count": len(changes),
        "previous": previous.get("verdict"),
    }

    def active():
        return not token or heartbeat(root, language, token, "testing")

    investigate(files, language, modules, image, report, limit, active)
    if inspect_tree(root, language) != (
        files,
        modules,
        excluded,
    ) or image != poly.image_for(language):
        raise ValueError("Checkout or runner changed during verification")
    if any(row["tests"] > report["tests"] and row["verdict"] == "PASS" for row in past):
        for field in ("candidate", "patch", "after_passed"):
            report.pop(field, None)
        report["causes"] = []
        report.update(
            verdict="INCONCLUSIVE", reason="Test count below a previous passing run"
        )
    if previous.get("verdict") == "PASS" and report["verdict"] == "FAIL":
        report["transition"] = "regression"
    elif previous.get("verdict") == "FAIL" and report["verdict"] == "PASS":
        report["transition"] = "recovered"
    for cause in report["causes"]:
        cause["prior_matches"] = sum(
            any(
                c["path"] == cause["path"] and c["case_ids"] == cause["case_ids"]
                for c in row["causes"]
            )
            for row in past
        )
    remember(root, language, {**report, "hashes": hashes}, token)
    return report


def heartbeat(root, language, token, state):
    with store(root, language) as (db, key):
        return (
            db.execute(
                "UPDATE guard_worker SET state=?,updated=? WHERE scope=? AND token=?",
                (state, time.time(), key, token),
            ).rowcount
            == 1
        )


def worker(root, language, token, interval, limit):
    done = pending = None
    state = "watching"
    while heartbeat(root, language, token, state):
        try:
            files, modules, excluded = inspect_tree(root, language)
            current = (engine.fingerprint(files), sorted(modules), excluded)
            if current == pending and current != done:
                if not heartbeat(root, language, token, "testing"):
                    break
                result = check(root, language, limit, token)
                state = "watching"
                if result["snapshot"] == current[0]:
                    done = current
            pending = current
        except ERRORS as exc:
            state = "retrying · " + type(exc).__name__
            pending = None
        if not heartbeat(root, language, token, state):
            break
        time.sleep(interval)


def manage(root, language, action, interval=5, limit=8):
    root = root.resolve(strict=True)
    if not root.is_dir() or root in (Path.home(), root.parent):
        raise ValueError("Choose a workspace")
    if action == "check":
        return check(root, language, limit)
    if action == "history":
        return {
            "history": [
                {k: v for k, v in row.items() if k != "hashes"}
                for row in history(root, language)
            ]
        }
    if action == "start":
        inspect_tree(root, language)
        poly.image_for(language)
    with store(root, language) as (db, key):
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT state,updated FROM guard_worker WHERE scope=?", (key,)
        ).fetchone()
        if action == "status":
            return {
                "state": row[0] if row else "stopped",
                "last_contact_seconds": round(time.time() - row[1], 1) if row else None,
            }
        if action == "stop":
            db.execute("DELETE FROM guard_worker WHERE scope=?", (key,))
            return {"state": "stop requested" if row else "stopped"}
        if action == "forget":
            if row:
                raise ValueError("Stop the worker first")
            return {
                "cleared": db.execute(
                    "DELETE FROM guard_log WHERE scope=?", (key,)
                ).rowcount
            }
        if action != "start":
            raise ValueError("Use check, start, status, stop, history or forget")
        if row:
            raise ValueError("Already registered. Check status or stop first")
        token = uuid4().hex
        db.execute(
            "INSERT INTO guard_worker VALUES (?,?,?,?)",
            (key, token, "starting", time.time()),
        )
        flags = (
            {
                "creationflags": subprocess.DETACHED_PROCESS
                | subprocess.CREATE_NEW_PROCESS_GROUP
            }
            if os.name == "nt"
            else {"start_new_session": True}
        )
        subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-m",
                "akuma.lab.guard",
                str(root),
                language,
                token,
                str(interval),
                str(limit),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            **flags,
        )
    return {"state": "starting"}


def guard(
    repo: Path,
    action: str = "check",
    language: str = "python",
    interval: int = typer.Option(5, min=2, max=300),
    limit: int = typer.Option(8, min=0, max=20),
):
    """Diagnose a joint Docker snapshot. --action start/status/history/stop/forget manages local monitoring."""
    try:
        result = manage(repo, language, action, interval, limit)
    except ERRORS as exc:
        raise typer.BadParameter(
            str(exc)
            if isinstance(exc, ValueError)
            else "Check module, local storage and Docker images"
        ) from exc
    typer.echo(json.dumps(result, indent=2))
    if result.get("verdict", "PASS") != "PASS":
        raise typer.Exit(1)


if __name__ == "__main__":
    worker(
        Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    )
