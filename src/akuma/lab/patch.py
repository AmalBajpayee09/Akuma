"""Exact-context unified diffs for existing Python files. No shell, no filesystem writes."""

import re

from akuma.lab.engine import protected


def apply(base, raw):
    if not 0 < len(raw) <= 128000 or not raw.endswith(b"\n"):
        raise ValueError("patch size")
    lines = raw.decode().splitlines(keepends=True)
    result = base.copy()
    seen = set()
    i = 0
    while i < len(lines):
        if lines[i].startswith(("diff --git ", "index ")):
            i += 1
            if i == len(lines):
                raise ValueError("trailing metadata")
            continue
        match = re.fullmatch(r"--- a/([\w./-]+\.py)\n", lines[i])
        if not match:
            raise ValueError("expected a Python file diff")
        name = match[1]
        if (
            name not in base
            or name in seen
            or protected(name)
            or i + 1 >= len(lines)
            or lines[i + 1] != "+++ b/" + name + "\n"
        ):
            raise ValueError("unknown, renamed, protected or repeated path")
        seen.add(name)
        i += 2
        old = base[name].decode().splitlines(keepends=True)
        pos = 0
        out = []
        hunks = 0
        while i < len(lines) and lines[i].startswith("@@ "):
            h = re.fullmatch(
                r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@[^\n]*\n", lines[i]
            )
            if not h:
                raise ValueError("invalid hunk")
            start, count, new, size = (
                int(x if x is not None else 1) for x in h.groups()
            )
            start -= int(count > 0)
            if not pos <= start <= len(old):
                raise ValueError("hunk offset")
            out += old[pos:start]
            pos = start
            if new - int(size > 0) != len(out):
                raise ValueError("new line offset")
            i += 1
            hunks += 1
            while count or size:
                if i >= len(lines) or min(count, size) < 0:
                    raise ValueError("short hunk")
                sign, value = lines[i][0], lines[i][1:]
                if sign not in " +-":
                    raise ValueError("invalid operation")
                if sign != "+":
                    if pos >= len(old) or old[pos] != value:
                        raise ValueError("context mismatch")
                    pos += 1
                    count -= 1
                if sign != "-":
                    out.append(value)
                    size -= 1
                i += 1
        if not hunks:
            raise ValueError("empty patch")
        result[name] = "".join(out + old[pos:]).encode()
    if result == base:
        raise ValueError("no source changes")
    return result
