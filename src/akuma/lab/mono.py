"""Discover test-bearing packages and run every supported suite without checkout hooks."""

import os
import re
import subprocess
from pathlib import Path

from akuma.lab import engine, poly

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


def describe(root, folder, lang, tests):
    if lang == "node":
        lang = (
            "typescript"
            if any(t.endswith((".ts", ".mts", ".cts")) for t in tests)
            else "javascript"
        )
    path = folder.relative_to(root).as_posix()
    return {
        "id": f"{lang}:{path}",
        "path": path,
        "language": lang,
        "test_files": len(tests),
    }


class Session:
    """Keep evidence in memory for a single checkout and Studio process."""

    def __init__(self):
        self.results = {}
        self.tests = set()
        self.counts = {}

    def review(self, root, mode, selected=None):
        return verify(root, session=self, mode=mode, selected=selected)


def verify(repo, *, session=None, mode="all", selected=None):
    root = repo.resolve(strict=True)
    suites, count, unsupported = discover(root)
    if mode not in {"scan", "all", "selected", "changed", "watch", "fix"}:
        raise ValueError("invalid run mode")
    rows = [
        describe(root, folder, lang, tests)
        for (folder, lang), tests in sorted(suites.items())
    ]
    ids = {row["id"] for row in rows}
    if mode in ("selected", "fix") and (not selected or set(selected) - ids):
        raise ValueError("selection changed")
    if mode == "fix" and len(selected) != 1:
        raise ValueError("choose one failure")
    history = session or Session()
    tests_now = {
        (folder / t).relative_to(root).as_posix()
        for (folder, _), names in suites.items()
        for t in names
    }
    missing = sorted(history.tests - tests_now)
    results = []
    images = {}
    updated = {}
    counts = dict(history.counts)
    for ((folder, _), tests), row in zip(sorted(suites.items()), rows):
        lang = row["language"]
        key = row["id"]
        row.update(verdict="INCONCLUSIVE", execution="blocked")
        results.append(row)
        if mode == "scan" or (mode in ("selected", "fix") and key not in selected):
            row.update(verdict="NOT_RUN", execution="skipped")
            continue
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
            fingerprint = engine.fingerprint(files)
            image = images[lang]
            old = history.results.get(key)
            same = old and (old["fingerprint"], old["image"]) == (fingerprint, image)
            if mode == "fix":
                if not same or old["verdict"] != "FAIL":
                    row["reason"] = "No matching failed snapshot. Run the suite again."
                    continue
                repair = poly.repair(files, lang)
                if repair["image"] != image:
                    row["reason"] = "Runner changed. Run the suite again."
                    continue
                return {**repair, "path": row["path"], "fingerprint": fingerprint}
            if same and (
                mode == "watch" or (mode == "changed" and old["verdict"] == "PASS")
            ):
                row.update(old, execution="cached")
            else:
                outcome = poly.run(files, lang, image)
                row.update(
                    outcome, execution="ran", fingerprint=fingerprint, image=image
                )
                if old:
                    row["previous"] = old["verdict"]
                    if old["verdict"] == "PASS" and row["verdict"] == "FAIL":
                        row["transition"] = "regression"
                    elif (
                        old["verdict"] == "FAIL"
                        and row["verdict"] == "PASS"
                        and old.get("suite")
                        and old["suite"] == row.get("suite")
                    ):
                        row["transition"] = "recovered"
            total = row.get("passed", 0) + row.get("failed", 0)
            if total < counts.get(key, 0):
                row["missing_cases"] = counts[key] - total
            if row["verdict"] in ("PASS", "FAIL"):
                counts[key] = max(total, counts.get(key, 0))
            updated[key] = row.copy()
        except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
            row["reason"] = type(exc).__name__
    if mode == "fix":
        return {
            "feature": "repair-module",
            "verdict": "INCONCLUSIVE",
            "reason": next(r["reason"] for r in results if r["id"] in selected),
        }
    if mode != "scan":
        if len(history.tests | tests_now) > 200000:
            raise ValueError("test history limit")
        history.tests.update(tests_now)
        history.counts = {key: counts[key] for key in ids if key in counts}
        history.results = {
            **{
                k: v
                for k, v in history.results.items()
                if k in ids and mode == "selected" and k not in selected
            },
            **updated,
        }
    states = [r["verdict"] for r in results]
    verdict = (
        "FAIL"
        if "FAIL" in states
        else "PASS"
        if results
        and not unsupported
        and not any(r.get("missing_cases") for r in results)
        and not missing
        and all(s == "PASS" for s in states)
        else "INCONCLUSIVE"
    )
    return {
        "feature": "monorepo",
        "scanned": count,
        "mode": mode,
        "removed_tests": missing[:100],
        "removed_count": len(missing),
        "executed": sum(r["execution"] == "ran" for r in results),
        "cached": sum(r["execution"] == "cached" for r in results),
        "images": images,
        "modules": results,
        "unsupported": unsupported[:100],
        "unsupported_count": len(unsupported),
        "verdict": verdict,
    }
