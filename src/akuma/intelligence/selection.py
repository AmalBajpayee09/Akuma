"""Opt-in quick check for flat Python projects. Never used for verification."""

import re
import subprocess
from pathlib import Path

from akuma.testing.adapters import clean


def affected(root, base, index):
    if not re.fullmatch("[0-9a-f]{7,40}", base):
        raise ValueError("expected Git commit ID")
    if index["plan"] != ["pytest"]:
        return []
    try:
        changed = (
            subprocess.check_output(
                [
                    "git",
                    "diff",
                    "--relative",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--no-renames",
                    "--name-only",
                    "-z",
                    base,
                    "HEAD",
                    "--",
                    ".",
                ],
                cwd=root,
                timeout=5,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .split("\0")[:-1]
        )
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return []
    files = index["files"]
    if any(
        k not in files or not k.endswith(".py") or k == "conftest.py" for k in changed
    ):
        return []
    if any(
        "/" in k
        or v.get("invalid")
        or not re.fullmatch(r"[a-zA-Z_]\w*\.py", k)
        or clean(k) != k
        for k, v in files.items()
        if k.endswith(".py")
    ):
        return []
    tests = {k for k in files if k.startswith("test_") or k.endswith("_test.py")}
    selected = set()
    for k in changed:
        if k in tests:
            selected.add(k)
            continue
        hits = {t for t in tests if Path(k).stem in files[t]["imports"]}
        if not hits:
            return []
        if any(Path(k).stem in files[p]["imports"] for p in files if p not in tests):
            return []
        selected.update(hits)
    return sorted(selected)
