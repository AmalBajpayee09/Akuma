"""Opt-in quick check for Python projects. Never used for verification."""

import re
import subprocess

from akuma.core.models import digest
from akuma.intelligence.graph import analyze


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
    try:
        files = {}
        for k, item in index["files"].items():
            if k.endswith(".py"):
                data = (root / k).read_bytes()
                if digest(data) != item["sha256"]:
                    return []
                files[k] = data
        return analyze(files, changed)["selection"]
    except (OSError, ValueError, RecursionError):
        return []
