"""Bounded, text-only comparison witnesses for CLI and GitHub reviews."""

import operator
import re
from pathlib import Path

LIMIT = 500_000
MAX_ROWS = 5
OPS = {
    "<": operator.lt,
    ">": operator.gt,
    "<=": operator.le,
    ">=": operator.ge,
    "==": operator.eq,
    "===": operator.eq,
    "!=": operator.ne,
    "!==": operator.ne,
}
SOURCE = {".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".java"}
HEADER = re.compile(r"@@ -\d{1,9}(?:,(\d{1,9}))? \+(\d{1,9})(?:,(\d{1,9}))? @@")
EXPR = re.compile(
    r"((?:(?:if|while|return|elif)\b\s*\(?\s*|for\b[^;]*;\s*(?:[^;]*;\s*)?|\(\s*)?)"
    r"([a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*)\s*(===|!==|==|!=|<=|>=|<|>)\s*"
    r"(-?(?:0|[1-9]\d{0,11}))(\s*(?:\)\s*)?(?:[;?:{].*)?)",
    re.ASCII,
)


def parse(line):
    if len(line) > 1500 or any(x in line for x in ('"', "'", "`", "#", "//", "/*")):
        return None
    return EXPR.fullmatch(line.strip())


def witness(old, new):
    a, b = parse(old), parse(new)
    if not a or not b or any(a[i] != b[i] for i in (1, 2, 5)) or len(a[2]) > 100:
        return None
    left, right = int(a[4]), int(b[4])
    # A comparison is constant between consecutive thresholds.
    points = {0, left - 1, left, left + 1, right - 1, right, right + 1}
    for x in sorted(points, key=lambda n: (abs(n), n)):
        before, after = OPS[a[3]](x, left), OPS[b[3]](x, right)
        if before != after:
            return {
                "name": a[2],
                "input": x,
                "before": before,
                "after": after,
                "old": f"{a[2]} {a[3]} {left}",
                "new": f"{b[2]} {b[3]} {right}",
            }
    return None


def hunks(text, filename=None):
    """Only accept complete hunks, including when GitHub cut a patch short."""
    path = filename
    active = False
    for raw in text.split("\n"):
        row = raw.removesuffix("\r")
        header = HEADER.match(row)
        if header:
            active = True
            removed = int(header[1] or 1)
            line = int(header[2])
            added = int(header[3] or 1)
            body = []
            continue
        if row.startswith("diff --git "):
            path = filename
            active = False
        elif not active:
            if filename is None and row.startswith("+++ "):
                path = row[4:].split("\t")[0].removeprefix("b/")
        elif row.startswith("\\ No newline"):
            continue
        elif row.startswith(("+", "-", " ")):
            removed -= int(row[0] != "+")
            added -= int(row[0] != "-")
            body.append(row)
            if removed < 0 or added < 0:
                active = False
            elif removed == added == 0:
                active = False
                if (
                    path
                    and len(path) <= 240
                    and re.fullmatch(r"[\w./-]+", path, re.ASCII)
                    and Path(path).suffix in SOURCE
                ):
                    yield path, line, body
        else:
            active = False


def analyze(files):
    rows = []
    used = 0
    incomplete = False
    for file in files:
        patch = file.get("patch")
        if not isinstance(patch, str):
            incomplete = True
            continue
        used += len(patch.encode("utf8"))
        if used > LIMIT:
            incomplete = True
            break
        for path, line, body in hunks(patch, file.get("filename")):
            if file.get("filename") and path != file["filename"]:
                continue
            for i, row in enumerate(body):
                if (
                    row.startswith("-")
                    and (i == 0 or body[i - 1].startswith(" "))
                    and i + 1 < len(body)
                    and body[i + 1].startswith("+")
                    and (i + 2 == len(body) or body[i + 2].startswith(" "))
                ):
                    found = witness(row[1:], body[i + 1][1:])
                    if found:
                        if len(rows) == MAX_ROWS:
                            return {"findings": rows, "limited": True}
                        rows.append(dict(path=path, line=line, **found))
                if not row.startswith("-"):
                    line += 1
    return {"findings": rows, "limited": incomplete}


def markdown(report):
    lines = ["### AKUMA Diff Lens", ""]
    if report["findings"]:
        lines.extend(
            ["| Location | Try | Before | After |", "| --- | --- | --- | --- |"]
        )
        for r in report["findings"]:
            lines.append(
                f"| `{r['path']}:{r['line']}` | `{r['name']} = {r['input']}` | "
                f"`{r['old']}` → **{str(r['before']).lower()}** | `{r['new']}` → **{str(r['after']).lower()}** |"
            )
        lines.extend(
            ["", "Is this intentional? Cover the changed input in a regression test."]
        )
    else:
        lines.append(
            "No supported comparison flip found. Other changes may still affect behavior."
        )
    if report["limited"]:
        lines.append(
            "Partial results due to missing patches or a size or finding limit."
        )
    lines.extend(
        [
            "",
            "Integer comparisons only. Diff Lens does not execute code or determine correctness.",
        ]
    )
    return "\n".join(lines)
