"""Read-only pull request comparison. Never check out or execute a Git ref on the host."""

import ast
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

import httpx

from akuma.interfaces.github import SHA, GitHub
from akuma.lab import behavior
from akuma.lab.engine import (
    CONFIG,
    compare,
    fingerprint,
    image_id,
    protected,
    trial,
)


def changes(base, head):
    return sorted(k for k in base.keys() | head.keys() if base.get(k) != head.get(k))


def assertions(files):
    return Counter(
        (path, ast.dump(n))
        for path, data in files.items()
        if protected(path) and path.endswith(".py")
        for n in ast.walk(ast.parse(data))
        if isinstance(n, ast.Assert)
    )


def judge(base, head, rule=None):
    image = image_id()
    changed = changes(base, head)
    tests = [k for k in changed if protected(k)]
    code = [k for k in changed if k not in tests]
    # Keep the original check set intact even if a candidate removes tests.
    frozen = {
        **{k: v for k, v in head.items() if not protected(k)},
        **{k: v for k, v in base.items() if protected(k)},
    }
    baseline = trial(base, image, rule)
    candidate = trial(frozen, image, rule)
    delta = compare(baseline, candidate)
    points = rule.generate(base)[1] if rule else None
    flags = []
    if not code:
        flags.append("no source change in scope")
    if not tests:
        flags.append("no changed tests")
    if any(t in CONFIG or Path(t).name == "conftest.py" for t in tests):
        flags.append("test configuration changed")
    if any(t not in head for t in tests):
        flags.append("tests removed")
    try:
        if assertions(base) - assertions(head):
            flags.append("assertions removed or rewritten")
    except (SyntaxError, ValueError, RecursionError):
        flags.append("cannot inspect assertions")
    proposed = {}
    if tests:
        backport = {
            **{k: v for k, v in base.items() if not protected(k)},
            **{k: v for k, v in head.items() if protected(k)},
        }
        old = trial(backport, image, rule)
        new = trial(head, image, rule)
        proposed = dict(before=old, after=new, **compare(old, new))
        proposed["behavior"] = behavior.build(old, {"PR": new}, points)
        if baseline["cases"].keys() - new["cases"].keys():
            flags.append("original test identities missing")
        if not any(
            case not in baseline["cases"] or case.split("::")[0] in tests
            for case in proposed["fixed"]
        ):
            flags.append("changed tests do not demonstrate a fix")
    else:
        new = candidate
    if (
        delta["verdict"] == "REGRESSION"
        or proposed.get("verdict") == "REGRESSION"
        or new["verdict"] == "FAIL"
    ):
        verdict = "BLOCK"
    elif "INCONCLUSIVE" in (delta["verdict"], proposed.get("verdict")):
        verdict = "INCONCLUSIVE"
    elif flags or candidate["verdict"] != "PASS":
        verdict = "REVIEW"
    else:
        verdict = "CHECKS_PASSED"
    return {
        "feature": "judge",
        "behavior": behavior.build(baseline, {"PR": candidate}, points),
        "image": image,
        "verdict": verdict,
        "flags": flags,
        "changed": changed,
        "base": fingerprint(base),
        "head": fingerprint(head),
        "original": dict(before=baseline, after=candidate, **delta),
        "proposed": proposed,
        "median_delta_ms": round(candidate["median_ms"] - baseline["median_ms"], 2)
        if "median_ms" in candidate and "median_ms" in baseline
        else None,
    }


def remote(url, include=(), pins=None, *, allow_token=True, language="python"):
    from akuma.lab import poly

    if language not in poly.LANGS:
        raise ValueError("unknown language")
    match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100})/pull/([1-9][0-9]{0,9})/?",
        url,
    )
    if not match or match[1].split("/")[1] in {".", ".."}:
        raise ValueError("expected GitHub pull request URL")
    name, number = match.groups()
    gh = GitHub()
    headers = {"Accept": "application/vnd.github+json"}
    if allow_token and (token := os.getenv("GH_TOKEN")):
        headers["Authorization"] = "Bearer " + token
    with (
        httpx.Client(
            base_url="https://api.github.com",
            headers=headers,
            timeout=30,
            follow_redirects=False,
            trust_env=False,
        ) as client,
        tempfile.TemporaryDirectory() as tmp,
    ):
        gh.client = client
        meta = gh.api("GET", f"/repos/{name}/pulls/{number}")
        pair = tuple(meta[side]["sha"] for side in ("base", "head"))
        if not all(SHA.fullmatch(v) for v in pair) or (pins and pair != pins):
            raise ValueError("unexpected PR revision")
        snapshots = []
        for sha in pair:
            dest = Path(tmp) / str(len(snapshots))
            actual, _, _ = gh.download({"name": name, "branch": sha}, dest, language)
            if actual != sha:
                raise ValueError("unexpected archive revision")
            snapshots.append(poly.read(dest, language, include))
    return (
        *snapshots,
        {
            "url": url,
            "base_sha": pair[0],
            "head_sha": pair[1],
            "pr_files": meta["changed_files"],
            "scope": list(include) or f"indexed {language} snapshot",
        },
    )
