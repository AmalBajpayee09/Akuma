"""Discover test-bearing packages and run every supported suite without checkout hooks."""

import os
import re
import subprocess
from pathlib import Path

from akuma.lab import poly

MARKERS = {
    "go": ("go.mod",),
    "python": ("pyproject.toml", "pytest.ini", "setup.py", "setup.cfg"),
    "java": ("pom.xml", "build.gradle", "build.gradle.kts"),
    "node": ("package.json",),
}
PATTERNS = {
    "go": r".+_test\.go",
    "python": r"(test_.*|.*_test)\.py",
    "node": r".+\.(spec|test)\.[mc]?[jt]s",
    "java": r"(Test.*|.*Test|.*Tests|.*TestCase)\.java",
}
IGNORE = {
    "node_modules",
    "vendor",
    "build",
    "dist",
    "target",
    "__pycache__",
    "venv",
    "out",
}


def discover(repo):
    root = repo.resolve(strict=True)
    if not root.is_dir() or root in (Path.home(), root.parent):
        raise ValueError("select a repository")
    suites = {}
    seen = 0
    unsupported = []

    def fail(exc):
        raise exc

    for base, dirs, names in os.walk(root, onerror=fail):
        here = Path(base)
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in IGNORE and not d.startswith(".") and not (here / d).is_symlink()
        )
        seen += len(names)
        if seen > 200000:
            raise ValueError("repository scan limit")
        for name in sorted(names):
            path = here / name
            lang = next((k for k, v in PATTERNS.items() if re.fullmatch(v, name)), None)
            if not lang:
                if re.search(
                    r"(?i)(?:^test_|_test\.|\.spec\.|\.test\.|Test\.(?:kt|scala|cs|rb))",
                    name,
                ):
                    unsupported.append(path.relative_to(root).as_posix())
                continue
            if path.is_symlink():
                raise ValueError("symlink test")
            folder = here
            while folder != root and not any(
                (folder / m).is_file() for m in MARKERS[lang]
            ):
                folder = folder.parent
            suites.setdefault((folder, lang), []).append(
                path.relative_to(folder).as_posix()
            )
    if len(suites) > 64:
        raise ValueError("suite count limit")
    return suites, seen, unsupported


def verify(repo):
    root = repo.resolve(strict=True)
    suites, count, unsupported = discover(root)
    results = []
    images = {}
    for (folder, lang), tests in sorted(suites.items()):
        if lang == "node":
            lang = (
                "typescript"
                if any(t.endswith((".ts", ".mts", ".cts")) for t in tests)
                else "javascript"
            )
        row = {
            "path": folder.relative_to(root).as_posix(),
            "language": lang,
            "test_files": len(tests),
            "verdict": "INCONCLUSIVE",
        }
        results.append(row)
        try:
            files = poly.read(folder, lang)
            if set(tests) - files.keys():
                row["reason"] = "test inputs omitted by snapshot"
                continue
            for other, kind in suites:
                if (
                    other != folder
                    and other.is_relative_to(folder)
                    and (kind == lang or (kind == "node" and lang.endswith("script")))
                ):
                    files = {
                        k: v
                        for k, v in files.items()
                        if not (folder / k).is_relative_to(other)
                    }
            if lang not in images:
                images[lang] = poly.image_for(lang)
            row.update(poly.run(files, lang, images[lang]))
        except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
            row["reason"] = type(exc).__name__
    states = [r["verdict"] for r in results]
    verdict = (
        "FAIL"
        if "FAIL" in states
        else "PASS"
        if results and not unsupported and all(s == "PASS" for s in states)
        else "INCONCLUSIVE"
    )
    return {
        "feature": "monorepo",
        "scanned": count,
        "images": images,
        "modules": results,
        "unsupported": unsupported[:100],
        "unsupported_count": len(unsupported),
        "verdict": verdict,
    }
