"""Bounded, offline experiments over selected snapshots."""

import json
import os
import re
import subprocess
from io import BytesIO
from pathlib import Path
from tokenize import OP, tokenize

from akuma.core.models import digest
from akuma.lab import engine as e
from akuma.lab.patch import apply

SWAP = {">": ">=", ">=": ">", "<": "<=", "<=": "<", "==": "!=", "!=": "=="}


def mutate(files, source, limit=5, rule=None):
    if (
        source not in files
        or not source.endswith(".py")
        or e.protected(source)
        or not 1 <= limit <= 20
    ):
        raise ValueError("choose a source file")
    image = e.image_id()
    baseline = e.trial(files, image, rule)
    result = {
        "feature": "mutation",
        "verdict": "INCONCLUSIVE",
        "image": image,
        "baseline": baseline,
        "mutations": [],
    }
    if baseline["verdict"] != "PASS":
        return result
    data = files[source]
    lines = data.decode("utf8").splitlines(keepends=True)
    for t in tokenize(BytesIO(data).readline):
        if t.type != OP or t.string not in SWAP:
            continue
        n, col = t.start
        variant = lines.copy()
        variant[n - 1] = t.line[:col] + SWAP[t.string] + t.line[t.end[1] :]
        run = e.trial({**files, source: "".join(variant).encode()}, image, rule)
        status = {"PASS": "SURVIVED", "FAIL": "KILLED"}.get(
            run["verdict"], "INCONCLUSIVE"
        )
        if set(run["cases"]) != set(baseline["cases"]):
            status = "INCONCLUSIVE"
        result["mutations"].append(
            {
                "source": source,
                "line": n,
                "column": col + 1,
                "original": t.string,
                "replacement": SWAP[t.string],
                "status": status,
                "run": run,
            }
        )
        if len(result["mutations"]) == limit:
            break
    statuses = [row["status"] for row in result["mutations"]]
    killed = statuses.count("KILLED")
    valid = killed + statuses.count("SURVIVED")
    result["score"] = killed / valid if valid else None
    if valid and valid == len(statuses):
        result["verdict"] = "PASS" if valid == killed else "FAIL"
    return result


def seal(files, rule, diff):
    image = e.image_id()
    before = e.trial(files, image, rule)
    if before["verdict"] != "FAIL" or not before.get("counterexample"):
        raise ValueError("need a reproducible rule failure")
    after = e.trial(apply(files, diff), image, rule)
    if e.compare(before, after)["verdict"] != "PASS":
        raise ValueError("need a verified fix")
    payload = {
        "schema": 1,
        "source": e.fingerprint(files),
        "image": image,
        "rule": rule.model_dump(mode="json"),
        "patch": diff.decode(),
        "witness": before["counterexample"]["smallest"],
        "before": before["cases"],
        "after": after["cases"],
    }
    return {
        "feature": "passport",
        "verdict": "PASS",
        "payload": payload,
        "checksum": checksum(payload),
    }


def checksum(record):
    return digest(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())


def replay(files, record):
    payload = record["payload"]
    if (
        record["checksum"] != checksum(payload)
        or payload["source"] != e.fingerprint(files)
        or payload["image"] != e.image_id()
    ):
        raise ValueError("passport mismatch")
    actual = seal(
        files,
        e.Rule.model_validate_json(json.dumps(payload["rule"])),
        payload["patch"].encode(),
    )
    if actual != record:
        raise ValueError("different replay")
    return {
        "feature": "passport-replay",
        "verdict": "PASS",
        "checksum": actual["checksum"],
        "witness": payload["witness"],
    }


def timeline(repo: Path, good, bad, test, paths):
    """Trusted Git metadata only. Read named blobs, never invoke checkout or filters."""
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (good, bad)):
        raise ValueError("use full commit hashes")
    if (
        not paths
        or len(paths) > 40
        or any(
            not re.fullmatch(r"[\w./-]+\.py", k)
            or any(p in ("", ".", "..") or p.startswith(".") for p in k.split("/"))
            or k == e.PROBE
            for k in paths
        )
    ):
        raise ValueError("select relative Python paths")

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "-C",
                str(repo.resolve(strict=True)),
                *args,
            ],
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
            timeout=10,
            stderr=subprocess.DEVNULL,
        )

    history = (
        git("rev-list", "--first-parent", "--max-count=12", bad).decode().splitlines()
    )
    history = list(reversed(history[: history.index(good) + 1]))

    def blob(sha, k):
        key = sha + ":" + k
        if int(git("cat-file", "-s", key)) > 500000:
            raise ValueError("oversize blob")
        return git("cat-file", "blob", key)

    checks = {k: blob(bad, k) for k in paths if e.protected(k)}
    image = e.image_id()
    rows = []
    for sha in history:
        files = {**checks, **{k: blob(sha, k) for k in paths if k not in checks}}
        run = e.trial(files, image)
        rows.append(
            {
                "commit": sha,
                "status": run["cases"].get(test)
                if run["verdict"] != "INCONCLUSIVE"
                else None,
                "run": run,
            }
        )
    states = [r["status"] for r in rows]
    result = {
        "feature": "time-machine",
        "verdict": "INCONCLUSIVE",
        "test": test,
        "image": image,
        "history": rows,
    }
    if states[0] == "pass" and states[-1] == "fail" and all(states):
        result.update(
            verdict="PASS",
            first_failure=history[states.index("fail")],
            transitions=[
                history[i] for i in range(1, len(rows)) if states[i] != states[i - 1]
            ],
        )
    return result
