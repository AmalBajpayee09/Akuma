import ast
import json
import os
import re
import subprocess
from pathlib import Path

from akuma.core.models import digest

EXCLUDE = {"node_modules", "venv", "build", "dist", "__pycache__", "vendor", "target"}
MANIFEST = {
    "package.json",
    "pyproject.toml",
    "setup.cfg",
    "requirements.txt",
    "pytest.ini",
    "tox.ini",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
    "README.md",
}


def inventory(root: Path):
    root = root.resolve(strict=True)
    if not root.is_dir() or root in (Path.home(), root.parent):
        raise ValueError("invalid project")
    files = {}
    plans = []
    total = 0
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and d not in EXCLUDE
            and not (Path(base) / d).is_symlink()
        )
        for name in sorted(names):
            p = Path(base) / name
            if name.startswith(".") or (
                name not in MANIFEST
                and p.suffix not in (".py", ".js", ".ts", ".tsx", ".jsx")
            ):
                continue
            if re.search("secret|password|credential|token|private_key", name, re.I):
                continue
            if (
                p.is_symlink()
                or not p.is_file()
                or not p.resolve().is_relative_to(root)
                or p.stat().st_size > 500000
            ):
                continue
            data = p.read_bytes()
            total += len(data)
            if total > 20000000 or len(files) >= 5000:
                raise ValueError("index limit")
            if b"\0" in data:
                continue
            path = p.relative_to(root).as_posix()
            item = files[path] = {"sha256": digest(data), "symbols": [], "imports": []}
            if p.suffix == ".py":
                try:
                    for n in ast.walk(ast.parse(data)):
                        if isinstance(
                            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                        ):
                            item["symbols"].append([n.name, n.lineno, n.end_lineno])
                        elif isinstance(n, ast.ImportFrom):
                            item["imports"].append(n.module)
                        elif isinstance(n, ast.Import):
                            item["imports"].extend(a.name for a in n.names)
                except (SyntaxError, ValueError, RecursionError):
                    item["invalid"] = True
                if name.startswith("test_") or name.endswith("_test.py"):
                    plans.append("pytest")
            if path == "package.json":
                try:
                    script = json.loads(data)["scripts"]["test"]
                    if isinstance(script, str) and script.strip():
                        plans.append("npm")
                except (KeyError, ValueError, TypeError):
                    item["missing_test"] = True
    return {"files": files, "plan": sorted(set(plans))}


def baseline(root):
    # Git may invoke user-defined filters. Only called after explicit trust.
    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=/dev/null",
                *args,
            ],
            cwd=root,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()

    try:
        if not root.resolve().is_relative_to(
            Path(os.fsdecode(git("rev-parse", "--show-toplevel"))).resolve()
        ):
            return None, None
        return git("rev-parse", "HEAD").decode(), bool(
            git("status", "--porcelain", "--", ".")
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
