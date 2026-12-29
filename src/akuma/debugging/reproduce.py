"""Pin a trusted, self-contained pytest project to tracked Git bytes."""

import ast
import hashlib
import platform
import subprocess
from importlib.metadata import version

from akuma.core.models import digest
from akuma.testing.adapters import PYTEST, clean


def environment():
    return dict(
        system=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        pytest=version("pytest"),
        recorder=digest(PYTEST.encode()),
        seed=0,
    )


def pinned(root, commit, files):
    if not commit:
        return False
    try:
        tree = subprocess.check_output(
            ["git", "ls-tree", "-rz", commit, "--", "."],
            cwd=root,
            timeout=5,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    tracked = set()
    for row in tree.split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, kind, oid = meta.split()
        key = name.decode()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            return False
        if key == "akuma.json":
            if (root / key).is_symlink():
                return False
        elif key not in files:
            return False
        data = (root / key).read_bytes()
        if key in files and digest(data) != files[key]["sha256"]:
            return False
        blob = b"blob " + str(len(data)).encode() + b"\0" + data
        if (
            hashlib.new("sha1" if len(oid) == 40 else "sha256", blob)
            .hexdigest()
            .encode()
            != oid
        ):
            return False
        tracked.add(key)
    return set(files) <= tracked


def outcomes(cases):
    return {c.id: (c.status, c.signature, c.location) for c in cases}


def classify(before, again):
    if any(c.status == "error" for c in before + again):
        return "ENVIRONMENT"
    if any(len(outcomes(cases)) != len(cases) for cases in (before, again)):
        return "UNKNOWN"
    if outcomes(before) != outcomes(again):
        return "FLAKY"
    failures = [c for c in before if c.status == "fail"]
    if failures and all((c.signature or "").startswith("assertion:") for c in failures):
        return "REPRODUCED"
    return "UNKNOWN"


def localize(root, files, cases):
    hits = []
    for case in cases:
        if case.status != "fail":
            continue
        path, _, line = (case.location or "").rpartition(":")
        if path not in files or not line.isdecimal():
            continue
        tree = ast.parse((root / path).read_bytes())
        names = {
            n.func.id
            for a in ast.walk(tree)
            if isinstance(a, ast.Assert) and a.lineno == int(line)
            for n in ast.walk(a)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            src = node.module.replace(".", "/") + ".py"
            if src not in files or clean(src) != src:
                continue
            imported = {a.name for a in node.names if (a.asname or a.name) in names}
            for name, start, end in files[src]["symbols"]:
                if name in imported and clean(name) == name:
                    hits.append(
                        dict(
                            path=src,
                            symbol=name,
                            start=start,
                            end=end,
                            assertion=case.location,
                        )
                    )
    return hits
