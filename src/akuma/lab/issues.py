"""Extract literal examples from issue text. Only generated tests enter Docker."""

import ast
import difflib
import os
import re
import tempfile
from pathlib import Path

import httpx

from akuma.core.models import digest
from akuma.interfaces.github import SHA, GitHub, Problem
from akuma.lab import behavior, engine, english, links, poly
from akuma.lab.patch import apply

ADDRESS = re.compile(
    r"https://github\.com/([A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100})/issues/([1-9][0-9]{0,9})/?"
)
SAMPLE = """```python
from pricing import ships_free
assert ships_free(499) == False
assert ships_free(500) == True
assert ships_free(501) == True
```"""
HELP = "Supply a Python code block with one from-import and literal assertions such as assert ships_free(500) == True."


def literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (
        int,
        str,
        float,
        bool,
        type(None),
    ):
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) in (int, float)
    ):
        return -node.operand.value
    if isinstance(node, ast.List):
        return [literal(value) for value in node.elts]
    if isinstance(node, ast.Dict) and all(
        isinstance(k, ast.Constant) and isinstance(k.value, str) for k in node.keys
    ):
        return {
            k.value: literal(v) for k, v in zip(node.keys, node.values, strict=True)
        }
    raise ValueError("unsupported example")


def extract(body):
    if not isinstance(body, str) or len(body) > 65536:
        raise Problem(HELP)
    blocks = re.findall(
        r"^```(?:python|py)?[ \t]*\n(.*?)^```[ \t]*$",
        body.replace("\r\n", "\n"),
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    calls = []
    targets = set()
    try:
        for block in blocks:
            if not re.search(r"(?m)^\s*assert\s", block):
                continue
            tree = ast.parse(block.strip())
            first = tree.body[0]
            if (
                not isinstance(first, ast.ImportFrom)
                or first.level
                or not first.module
                or len(first.names) != 1
            ):
                raise ValueError
            fn = first.names[0]
            targets.add(first.module + "." + fn.name)
            for stmt in tree.body[1:]:
                if not isinstance(stmt, ast.Assert) or not isinstance(
                    stmt.test, ast.Compare
                ):
                    raise TypeError
                expr = stmt.test
                call = expr.left
                if not (
                    len(expr.ops) == 1
                    and isinstance(expr.ops[0], ast.Eq)
                    and isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                    and call.func.id == (fn.asname or fn.name)
                    and not call.keywords
                ):
                    raise ValueError
                calls.append(
                    ([literal(a) for a in call.args], literal(expr.comparators[0]))
                )
        if len(targets) != 1 or not 1 <= len(calls) <= 32:
            raise ValueError
        return engine.Rule(target=targets.pop(), kind="calls", calls=calls)
    except (
        ValueError,
        IndexError,
        SyntaxError,
        RecursionError,
        TypeError,
        OverflowError,
    ) as exc:
        raise Problem(HELP) from exc


def proposals(files, path, fn):
    """Try one operator at a time in this function scope."""
    old = files[path].decode()
    if not old.endswith("\n"):
        return
    # AST offsets are bytes. Splice only a real, simple numerical comparison.
    lines = files[path].splitlines(keepends=True)
    flip = {b"<": b"<=", b"<=": b"<", b">": b">=", b">=": b">"}
    for node in links.body_nodes(fn):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            continue
        left, right = node.left, node.comparators[0]
        if left.end_lineno != right.lineno:
            continue
        index = right.lineno - 1
        line = lines[index]
        gap = line[left.end_col_offset : right.col_offset]
        op = gap.strip()
        if op not in flip:
            continue
        updated = lines.copy()
        updated[index] = (
            line[: left.end_col_offset]
            + gap.replace(op, flip[op])
            + line[right.col_offset :]
        )
        new = b"".join(updated).decode()
        yield (
            "".join(
                difflib.unified_diff(
                    old.splitlines(True), new.splitlines(True), "a/" + path, "b/" + path
                )
            ),
            index + 1,
        )


def reproduce(
    files, rule, source, *, repair=True, candidate=None, model=None, repository=None
):
    if model is not None and (not repair or candidate is not None):
        raise Problem(
            "Choose local inference, a supplied candidate or reproduction only."
        )
    module, _ = rule.target.rsplit(".", 1)
    path = module.replace(".", "/") + ".py"
    if path not in files or poly.locked(path) or engine.PROBE in files:
        raise Problem(
            "Check that the imported source file is in scope and no reserved probe file exists."
        )
    test, points = rule.generate(files)
    image = engine.image_id()
    before = engine.trial(files, image, rule)
    result = {
        "feature": "issue",
        "source": source,
        "target": rule.target,
        "image": image,
        "pytest": test.decode(),
        "before": before,
        "attempts": [],
        "verdict": "INCONCLUSIVE",
    }
    if before["verdict"] == "INCONCLUSIVE":
        result["reason"] = before.get("reason", "Could not repeat the issue checks.")
        return result
    if not before.get("counterexample"):
        result.update(
            verdict="NOT_REPRODUCED",
            reason="The reported assertions passed on this snapshot. Check the revision.",
        )
        return result
    result.update(verdict="REPRODUCED", counterexample=before["counterexample"])
    if not repair:
        return result
    if not (before["cases"].keys() - points.keys()):
        result["reason"] = "No independent repository tests ran. Withholding a fix."
        return result
    plans = []
    memory = None
    if repository and model:
        from akuma.lab.memory import History

        memory = History(repository, rule, image, before)
        plans = memory.recall(files, rule, before)
        result["memory"] = memory.report
    if model is None:
        plans = (
            [(candidate, [])]
            if candidate is not None
            else [
                (patch, [site])
                for patch, site in links.choices(files, rule.target, proposals)
            ]
        )
    result["experiments"] = []
    singles = []
    rounds = []
    seen = set()
    while len(result["attempts"]) < 4:
        if not plans:
            if model is None or len(rounds) >= 3:
                break
            from akuma.lab import context

            history = context.feedback(result["experiments"], points)
            if memory and not history:
                history = memory.failures[:3]
            plans, info = context.propose(files, rule, before, model, history)
            rounds.append(info)
            result["inference"] = {**info, "rounds": rounds}
            singles = []
            if memory and len(plans) == 1 and plans[0][0] in memory.failed:
                memory.report["skipped"] += 1
                result["reason"] = (
                    "This edit previously failed on the same snapshot. Disable memory to retry it."
                )
                return result
            if not plans:
                result["reason"] = (
                    "No usable local proposal. Check context, model availability and expression limits."
                )
                return result
        patch, sites = plans.pop(0)
        if patch in seen:
            result["reason"] = "Stopped because the model repeated a tested edit."
            return result
        seen.add(patch)
        try:
            changed = apply(files, patch.encode())
        except ValueError:
            result["attempts"].append("REJECTED")
            if model is not None:
                result["reason"] = "Model patch failed the snapshot checks."
                return result
            continue
        after = engine.trial(changed, image, rule)
        stable = after["cases"].keys() == before["cases"].keys() and after[
            "verdict"
        ] in ("PASS", "FAIL")
        status = after["verdict"] if stable else "INCONCLUSIVE"
        result["attempts"].append(status)
        comparison = engine.compare(before, after)
        result["experiments"].append(
            {
                "sites": sites,
                "round": len(rounds) or None,
                "verdict": status,
                "snapshot": after["snapshot"],
                "runs": after["runs"],
                "fixed": comparison["fixed"] if stable else [],
                "regressions": comparison["regressions"] if stable else [],
                "failed": sorted(k for k, v in after["cases"].items() if v == "fail")
                if stable
                else [],
            }
        )
        if memory and stable:
            memory.save(sites, status == "PASS")
        if memory and not rounds:
            result["experiments"][-1]["recalled"] = True
        if model is not None and not stable:
            result["reason"] = (
                "Stopped local retries because the suite or results changed unexpectedly."
            )
            return result
        if status != "PASS":
            # Only join two stable failing controls with no newly broken checks.
            if len(sites) == 1 and status == "FAIL" and not comparison["regressions"]:
                if singles and singles[0][1]["path"] != sites[0]["path"]:
                    first, site = singles[0]
                    plans.insert(0, (first + patch, [site, sites[0]]))
                singles.append((patch, sites[0]))
            continue
        result.update(
            verdict="PASS",
            patch=patch,
            after=after,
            behavior=behavior.build(before, {"Fix": after}, points),
        )
        return result
    result["reason"] = (
        "Reproduced twice. No tested patch passed the full selected suite."
    )
    return result


def describe(files, body, **options):
    rule, location = english.resolve(files, body)
    return reproduce(
        files, rule, {"issue_digest": digest(body.encode()), **location}, **options
    )


def remote(
    url,
    revision="",
    include=(),
    *,
    repair=True,
    allow_token=False,
    candidate=None,
    model=None,
    remember=False,
):
    match = ADDRESS.fullmatch(url)
    if (
        not match
        or match[1].split("/")[1] in {".", ".."}
        or (revision and not SHA.fullmatch(revision))
    ):
        raise Problem("Enter a GitHub issue URL and optionally a full commit SHA.")
    repo, num = match.groups()
    headers = {"Accept": "application/vnd.github+json"}
    if allow_token and (token := os.environ.get("GH_TOKEN")):
        headers["Authorization"] = "Bearer " + token
    with (
        httpx.Client(
            base_url="https://api.github.com",
            headers=headers,
            timeout=30,
            trust_env=False,
            follow_redirects=False,
        ) as client,
        tempfile.TemporaryDirectory() as tmp,
    ):
        gh = GitHub()
        gh.client = client
        issue = gh.api("GET", f"/repos/{repo}/issues/{num}")
        if "pull_request" in issue:
            raise Problem("Use PR Judge for pull requests.")
        body = issue.get("body") or ""
        rule = extract(body) if "```" in body else None
        if rule is None:
            english.examples(body)
        branch = revision or gh.api("GET", f"/repos/{repo}")["default_branch"]
        dest = Path(tmp) / "tree"
        sha, _, _ = gh.download({"name": repo, "branch": branch}, dest)
        if revision and revision != sha:
            raise Problem("Downloaded revision differs from the requested SHA.")
        files = engine.read(dest, include)
    location = {"format": "assertions"}
    if rule is None:
        rule, location = english.resolve(files, body)
    return reproduce(
        files,
        rule,
        {
            **location,
            "url": url,
            "sha": sha,
            "issue_digest": digest(body.encode()),
            "scope": list(include) or "indexed Python snapshot",
        },
        repair=repair,
        candidate=candidate,
        model=model,
        repository="github:" + repo.lower() if remember else None,
    )
