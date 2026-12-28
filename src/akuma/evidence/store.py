import html
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from akuma.core.models import Run, digest, now


class Store:
    def __init__(self):
        self.home = Path(os.getenv("AKUMA_HOME", Path.home() / ".akuma")).resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = self.home / "runs.db"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, data TEXT NOT NULL)"
            )

    def save(self, run, stage, **fields):
        directory = self.home / run.run_id
        directory.mkdir(mode=0o700, exist_ok=True)
        event = dict(
            stage=stage, time=now(), attempt=fields.pop("attempt", 1), **fields
        )
        run.events.append(event)
        # The baseline can fail while verification is still running.
        public = (
            run
            if run.finished_at
            else run.model_copy(update={"status": "RUNNING", "verdict": None})
        )
        with (directory / "events.jsonl").open("a", encoding="utf8") as f:
            f.write(json.dumps(event) + "\n")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute(
                "INSERT OR REPLACE INTO runs VALUES(?,?)",
                (run.run_id, public.model_dump_json()),
            )
            db.commit()

    def artifact(self, run, name, data):
        raw = json.dumps(data, sort_keys=True).encode()
        if len(raw) > 2000000 or not re.fullmatch(r"[a-z]+\.json", name):
            raise ValueError("artifact")
        with (self.home / run.run_id / name).open("xb") as f:
            f.write(raw)
        run.artifacts.append(
            dict(path=name, sha256=digest(raw), size=len(raw), mime="application/json")
        )

    def recent(self, repo_id):
        with closing(sqlite3.connect(self.db)) as db:
            rows = db.execute(
                "SELECT data FROM runs WHERE json_extract(data,'$.repo_id')=? ORDER BY json_extract(data,'$.created_at') DESC LIMIT 50",
                (repo_id,),
            ).fetchall()
        return [Run.model_validate_json(row[0]) for row in rows]

    def get(self, run_id):
        if not re.fullmatch("[0-9a-f]{32}", run_id):
            raise ValueError("bad ID")
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT data FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise ValueError("unknown ID")
        run = Run.model_validate_json(row[0])
        for ref in run.artifacts:
            path = self.home / run_id / ref["path"]
            if (
                path.resolve().parent != self.home / run_id
                or path.is_symlink()
                or digest(path.read_bytes()) != ref["sha256"]
            ):
                raise ValueError("integrity error")
        return run


def render(run, fmt):
    raw = run.model_dump_json(indent=2)
    if fmt == "json":
        return raw
    if fmt == "html":
        return (
            "<!doctype html><meta charset=utf-8><title>Akuma</title><h1>Akuma · "
            + run.status
            + "</h1><pre>"
            + html.escape(raw)
            + "</pre>"
        )
    if fmt == "markdown":
        return "# Akuma · " + run.status + "\n\n    " + raw.replace("\n", "\n    ")
    raise ValueError("invalid format")
