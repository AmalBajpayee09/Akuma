"""Compile explicit English expectations into finite, inspectable call rules."""

import ast
import json
import re

from akuma.interfaces.github import Problem
from akuma.lab import engine, poly

SAMPLE = "Shipping should be free for orders of ₹500 or more."
HELP = (
    "Give an explicit example, e.g. eligible should return true for 3 "
    'or singularize should return "box" for "boxes".'
)
VALUE = r'"(?:[^"\\\n]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?|true|false|null'
NAME = r"[a-z_]\w*(?:\.[a-z_]\w*)*(?: [a-z_]\w*){0,5}"
EXPECT = re.compile(
    rf"(?P<name>{NAME}) (?:should|must) return (?P<out>{VALUE}) (?:for|when given|with input) (?P<arg>{VALUE})",
    re.IGNORECASE | re.ASCII,
)
CALL = re.compile(
    rf"(?P<name>[a-z_][\w.]*)\((?P<arg>{VALUE})\) (?:should|must) return (?P<out>{VALUE})",
    re.IGNORECASE | re.ASCII,
)
LIMIT = re.compile(
    r"(?P<name>[a-z_]\w*(?: [a-z_]\w*){0,3}) should be (?P<attr>free|enabled|available|eligible) "
    r"(?:for|on|at) (?:orders (?:of |worth )?)?[₹$]?(?P<n>[0-9]{1,10}) or (?P<direction>more|less)",
    re.IGNORECASE | re.ASCII,
)


def scalar(text):
    value = json.loads(text if text.startswith('"') else text.lower())
    if isinstance(value, str):
        value.encode("utf8")
    return value


def examples(body):
    if not isinstance(body, str) or len(body) > 65536 or "```" in body or "~~~" in body:
        raise Problem(HELP)
    name, calls = None, []
    for line in body.splitlines():
        if not re.search(r"\b(should|must)\b", line, re.IGNORECASE):
            continue
        line = re.sub(
            r"^(?:[-*] |expected(?: behavior)?: )",
            "",
            line.strip(),
            flags=re.IGNORECASE,
        ).removesuffix(".")
        if len(line) > 512 or "`" in line:
            raise Problem(HELP)
        match = EXPECT.fullmatch(line) or CALL.fullmatch(line)
        if match:
            subject = match["name"]
            calls.append(([scalar(match["arg"])], scalar(match["out"])))
        elif limit := LIMIT.fullmatch(line):
            subject = limit["name"] + " " + limit["attr"]
            n = int(limit["n"])
            step = 1 if limit["direction"].lower() == "more" else -1
            # The opposite side is unspecified. Do not invent a negative case.
            calls.extend([([n], True), ([n + step], True)])
        else:
            raise Problem(HELP)
        if (name and subject != name) or len(calls) > 32:
            raise Problem("Use one function and at most 32 examples.")
        name = subject
    if not name:
        raise Problem(HELP)
    return name, calls


def words(name):
    return sorted(
        {"shipping": "ship", "ships": "ship"}.get(w, w)
        for w in re.findall("[a-z0-9]+", name.lower())
    )


def resolve(files, body):
    """Find one matching top-level function without importing the project."""
    try:
        name, calls = examples(body)
        options = []
        for path, content in files.items():
            if not path.endswith(".py") or "." in path[:-3] or poly.locked(path):
                continue
            try:
                nodes = ast.parse(content.decode("utf-8-sig")).body
            except (SyntaxError, UnicodeError, ValueError, RecursionError):
                continue
            for fn in nodes:
                if not isinstance(fn, ast.FunctionDef):
                    continue
                target = path[:-3].replace("/", ".") + "." + fn.name
                if "." in name:
                    if target != name:
                        continue
                elif fn.name != name and (
                    " " not in name or words(name) != words(fn.name)
                ):
                    continue
                args = fn.args
                count = len(args.posonlyargs) + len(args.args)
                if (
                    count < 1
                    or count - len(args.defaults) > 1
                    or None in args.kw_defaults
                ):
                    continue
                options.append((target, path, fn.lineno))
        if len(options) != 1:
            if options:
                raise Problem(
                    "Multiple functions match. Use a qualified name like pricing.ships_free or narrow the scope."
                )
            raise Problem(
                "No matching Python function found. Check its name, positional input and selected paths."
            )
        target, path, line = options[0]
        rule = engine.Rule(target=target, kind="calls", calls=calls)
        return rule, {
            "format": "english",
            "path": path,
            "line": line,
            "examples": len(calls),
        }
    except (ValueError, OverflowError) as exc:
        raise Problem(HELP) from exc
