"""Opt-in local proposal history. Stored edits are hints, never verdicts."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from akuma.core.models import digest
from akuma.lab import context


@contextmanager
def database():
    home = Path(os.getenv("AKUMA_HOME", Path.home() / ".akuma")).resolve()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = home / "repair-memory.sqlite3"
    if path.is_symlink():
        raise OSError("unsafe memory path")
    db = sqlite3.connect(path, timeout=2)
    try:
        with db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA secure_delete=ON")
            db.execute(
                "CREATE TABLE IF NOT EXISTS proposals (scope TEXT, recipe TEXT, passed INTEGER, PRIMARY KEY(scope, recipe))"
            )
            yield db
    finally:
        db.close()


def manage(clear=False):
    with database() as db:
        count = db.execute("SELECT count(*) FROM proposals").fetchone()[0]
        if clear:
            db.execute("DELETE FROM proposals")
        return {"cleared" if clear else "stored": count}


class History:
    def __init__(self, repository, rule, image, before):
        self.key = digest(
            json.dumps(
                [
                    "v1",
                    repository,
                    rule.model_dump(),
                    image,
                    before["snapshot"],
                    before["cases"],
                ],
                sort_keys=True,
            ).encode()
        )
        self.report = {"lookup": "miss", "saved": 0, "skipped": 0}
        self.failures = []
        self.failed = set()

    def recall(self, files, rule, before):
        try:
            with database() as db:
                rows = db.execute(
                    "SELECT recipe,passed FROM proposals WHERE scope=? AND length(recipe)<=3000 ORDER BY passed DESC,rowid DESC LIMIT 8",
                    (self.key,),
                ).fetchall()
            if not rows:
                return []
            _, scope = context.collect(files, rule, before)
        except (OSError, sqlite3.Error, ValueError, RecursionError):
            self.report["lookup"] = "unavailable"
            return []
        winner = []
        for raw, passed in rows:
            try:
                answer = context.Answer.model_validate_json(raw)
                plans = [context.patch(files, scope, e) for e in answer.edits]
                if len({sites[0]["path"] for _, sites in plans}) != len(plans):
                    continue
            except (
                TypeError,
                ValueError,
                KeyError,
                SyntaxError,
                RecursionError,
                OverflowError,
            ):
                continue
            if passed and not winner:
                winner = plans
            elif not passed and len(plans) == 1:
                self.failed.add(plans[0][0])
                self.failures.append(
                    {
                        "edits": [
                            {
                                "function": answer.edits[0].function,
                                "expression": plans[0][1][0]["expression"],
                            }
                        ],
                        "previously_failed": True,
                    }
                )
        self.report["lookup"] = (
            "candidate" if winner else "failures" if self.failed else "miss"
        )
        self.report["prior_failures"] = len(self.failed)
        return winner

    def save(self, sites, passed):
        try:
            recipe = context.Answer(
                edits=[
                    context.Edit(function=s["chain"][-1], expression=s["expression"])
                    for s in sites
                ]
            ).model_dump_json()
            with database() as db:
                db.execute(
                    "INSERT OR REPLACE INTO proposals VALUES(?,?,?)",
                    (self.key, recipe, int(passed)),
                )
                db.execute(
                    "DELETE FROM proposals WHERE rowid NOT IN (SELECT rowid FROM proposals ORDER BY rowid DESC LIMIT 256)"
                )
            self.report["saved"] += 1
        except (OSError, sqlite3.Error, ValueError):
            self.report["write_failed"] = True
