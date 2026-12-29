"""Offline repair and comparison of isolated, self-contained modules."""

import difflib
import re
from pathlib import Path

from akuma.lab import engine, languages

LANGS = ("python", *languages.SUFFIXES)


def read(root, language, include=()):
    if language == "python":
        return engine.read(root, include)
    files = languages.snapshot(root, language)
    if include:
        if not set(include) <= files.keys():
            raise ValueError("missing selected source")
        return {name: files[name] for name in include}
    return files


def locked(name):
    return (
        engine.protected(name)
        or Path(name).name in {"go.mod", "package.json"}
        or bool(
            re.search(
                r"(?i)(?:^|/)(tests?|__tests__|fixtures?|specs?)/|(?:\.test|\.spec)\.[mc]?[jt]s$|_test\.go$|(?:Test[^/]*|IT)\.java$",
                name,
            )
        )
    )


def run(files, language, image):
    if language == "python":
        data = engine.trial(files, image)
        return {
            "verdict": data["verdict"],
            "snapshot": data["snapshot"],
            "passed": data.get("passed", 0),
            "failed": list(data["cases"].values()).count("fail"),
            "suite": sorted(data["cases"]),
        }
    data = languages.check(files, language, image)
    return {**data["runs"][0], "verdict": data["verdict"], "snapshot": data["snapshot"]}


def image_for(language):
    return engine.image_id() if language == "python" else languages.image_id()


def judge(base, head, language):
    image = image_for(language)
    changed = sorted(k for k in base.keys() | head.keys() if base.get(k) != head.get(k))
    tests = [k for k in changed if locked(k)]

    def overlay(src, suite):
        return {
            **{k: v for k, v in src.items() if not locked(k)},
            **{k: v for k, v in suite.items() if locked(k)},
        }

    before = run(base, language, image)
    after = run(overlay(head, base), language, image)
    review = {
        "feature": "judge",
        "language": language,
        "image": image,
        "changed": changed,
        "original": {"before": before, "after": after},
        "proposed": {},
        "flags": [],
    }
    flags = review["flags"]
    if not set(changed) - set(tests):
        flags.append("no changed production file")
    if any(t in base for t in tests):
        flags.append("existing tests or configuration changed")
    if any(Path(t).name in {"package.json", "go.mod"} for t in tests):
        flags.append("build settings changed")
    if not tests and before["verdict"] != "FAIL":
        flags.append("no regression test demonstrates a fix")
    if tests:
        old = run(overlay(base, head), language, image)
        new = run(head, language, image)
        review["proposed"] = {"before": old, "after": new}
        if old["verdict"] != "FAIL" or old.get("failed", 0) <= before.get("failed", 0):
            flags.append("no additional failing check on the original code")
    else:
        old, new = before, after
    if after["verdict"] == "FAIL" or new["verdict"] == "FAIL":
        verdict = "BLOCK"
    elif any(
        r["verdict"] == "INCONCLUSIVE" or r.get("skipped") or not r.get("suite")
        for r in (before, after, old, new)
    ):
        verdict = "INCONCLUSIVE"
    elif before["suite"] != after["suite"] or old["suite"] != new["suite"]:
        flags.append("test identities differ")
        verdict = "REVIEW"
    elif flags:
        verdict = "REVIEW"
    else:
        verdict = "CHECKS_PASSED"
    return {**review, "verdict": verdict}


TOKENS = re.compile(
    r"""(?s)//[^\n]*|/\*.*?\*/|\#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60[^\x60]*\x60|(?P<boolean>\b(?:true|false|True|False)\b)|(?<![!<>=+\-])(?P<op>===|!==|==|!=|>=|<=|>|<|\+|-)(?![=<>+\-])"""
)
FLIP = {
    "true": "false",
    "false": "true",
    "True": "False",
    "False": "True",
    ">": ">=",
    ">=": ">",
    "<": "<=",
    "<=": "<",
    "==": "!=",
    "!=": "==",
    "===": "!==",
    "!==": "===",
    "+": "-",
    "-": "+",
}


def candidates(files, source):
    for name in sorted(files):
        if locked(name) or (source and source != name):
            continue
        text = files[name].decode()
        for match in TOKENS.finditer(text):
            op = match["op"] or match["boolean"]
            if not op:
                continue
            start, end = match.span()
            line = text[text.rfind("\n", 0, start) + 1 : start]
            if not re.search(r"\b(?:if|return|while|case|for|else|yield)\b|=>|=", line):
                continue
            if match["boolean"] and not re.search(
                r"(?<![=!<>])=\s*$|\breturn\s+$", line
            ):
                continue
            if op in ("+", "-") and not (
                text[start - 1].isspace() and text[end : end + 1].isspace()
            ):
                continue
            new = text[:start] + FLIP[op] + text[end:]
            yield name, new


def repair(files, language, limit=8, source=None, model=None, *, verified=None):
    if (
        language not in LANGS
        or not 1 <= limit <= 20
        or (source and (source not in files or locked(source)))
    ):
        raise ValueError("choose a production source")
    image = image_for(language)
    before = run(files, language, image)
    result = {
        "feature": "repair-module",
        "language": language,
        "image": image,
        "before": before,
        "verdict": "INCONCLUSIVE",
        "attempts": [],
    }
    if before["verdict"] != "FAIL" or before.get("skipped") or not before.get("suite"):
        result["reason"] = "need a stable failing test suite"
        return result
    import hashlib
    import json
    from http.client import HTTPException
    from itertools import chain

    from akuma.lab.multi import plans, suggest

    sequence = plans(files, source, limit)
    if model:
        try:
            initial = suggest(files, source, model, before)
            sequence = chain([initial], sequence)
            result["model_proposal"] = "received"
        except (ValueError, KeyError, TypeError, OSError, HTTPException):
            result["model_proposal"] = "unavailable or rejected"
    tried = set()
    for edits in sequence:
        key = hashlib.sha256(json.dumps(edits, sort_keys=True).encode()).digest()
        if key in tried:
            continue
        tried.add(key)
        after = run(
            {**files, **{name: text.encode() for name, text in edits.items()}},
            language,
            image,
        )
        result["attempts"].append(
            {
                "files": sorted(edits),
                "verdict": after["verdict"],
                "failed": after.get("failed"),
            }
        )
        if (
            after["verdict"] == "PASS"
            and before["suite"] == after.get("suite")
            and after["passed"] == before["passed"] + before["failed"]
        ):
            parts = []
            for name, new in sorted(edits.items()):
                for line in difflib.unified_diff(
                    files[name].decode().splitlines(True),
                    new.splitlines(True),
                    "a/" + name,
                    "b/" + name,
                ):
                    parts.append(
                        line
                        if line.endswith("\n")
                        else line + "\n\\ No newline at end of file\n"
                    )
            result.update(
                verdict="PASS", patch="".join(parts), after=after, changed=sorted(edits)
            )
            if verified is not None:
                verified.update({k: (files[k], v.encode()) for k, v in edits.items()})
            return result
        if len(tried) >= limit:
            break
    result.update(verdict="FAIL", reason="no verified candidate within budget")
    return result
