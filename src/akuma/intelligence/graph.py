"""Bounded Python import graph. Never import or execute the target project."""

import ast
import re
from collections import defaultdict, deque
from pathlib import PurePosixPath

from akuma.intelligence.packages import impact
from akuma.testing.adapters import clean


def test_path(path):
    name = PurePosixPath(path).name
    return name.endswith(".py") and (
        name.startswith("test_") or name.endswith("_test.py")
    )


def safe_target(path):
    return (
        bool(re.fullmatch(r"(?:[\w][\w.-]*/)*[\w][\w.-]*\.py", path, re.ASCII))
        and clean(path) == path
    )


def analyze(files, changed, *, package_scope=False):
    """Build reverse edges and one shortest witness per reachable test."""
    if not changed or len(changed) > 128 or any(not k or len(k) > 300 for k in changed):
        raise ValueError("supply 1–128 relative paths")
    sources = {k for k in files if k.endswith(".py")}
    tests = {k for k in sources if test_path(k)}
    changed = sorted(set(changed))
    reasons = set()
    if not tests:
        reasons.add("No standard Python test files detected")
    if not all(safe_target(k) for k in tests):
        reasons.add("Unsupported test path")
    if set(changed) - sources:
        reasons.add("Missing, deleted or non-Python input")
    if any(
        PurePosixPath(k).name in {"conftest.py", "__init__.py", "setup.py"}
        for k in changed
    ):
        reasons.add("Shared setup or package initialization changed")
    reverse, edges = python_links(files, sources, reasons)
    return summarize(sources, tests, changed, reverse, reasons, edges, package_scope)


def python_links(files, sources, reasons):
    """Share static Python edges with read-only architecture reports."""
    reverse = defaultdict(set)
    packages = {
        k[: -len("/__init__.py")]: k for k in sources if k.endswith("/__init__.py")
    }
    # Index nested src layouts without probing the filesystem or changing sys.path.
    layouts = defaultdict(set)
    for path in sources:
        if "/src/" in path:
            base, local = path.rsplit("/src/", 1)
            layouts[local.split("/")[0].removesuffix(".py")].add(base + "/src/")
    edges = 0
    for src in sorted(sources):
        if PurePosixPath(src).name == "conftest.py":
            reasons.add("Fixture hooks can affect other tests")
        try:
            tree = ast.parse(files[src])
        except (SyntaxError, ValueError, RecursionError):
            reasons.add("Incomplete Python parse")
            continue
        parent = src.split("/")[:-1]
        refs = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                refs.update(alias.name.replace(".", "/") for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                prefix = []
                if node.level:
                    if node.level > len(parent):
                        reasons.add("Unresolved relative import")
                        continue
                    prefix = parent[: len(parent) + 1 - node.level]
                base = "/".join(
                    prefix + (node.module.split(".") if node.module else [])
                )
                if base:
                    refs.add(base)
                for alias in node.names:
                    if alias.name == "*":
                        reasons.add("Wildcard import")
                    else:
                        refs.add((base + "/" if base else "") + alias.name)
                    if alias.name == "import_module":
                        reasons.add("Dynamic import")
            elif isinstance(node, ast.Call) and getattr(
                node.func, "id", getattr(node.func, "attr", "")
            ) in {
                "__import__",
                "import_module",
                "exec",
                "eval",
                "spec_from_file_location",
            }:
                reasons.add("Dynamic import or code execution")
        if len(refs) > 2048:
            raise ValueError("import limit")
        for ref in refs:
            bits = ref.split("/")
            if len(bits) > 48:
                raise ValueError("import depth limit")
            # Cover repository-root, src layout and module-local test imports.
            prefixes = {"", "src/", "/".join(parent) + "/" if parent else ""}
            nested = layouts.get(bits[0], set())
            if len(nested) > 32:
                reasons.add("Too many possible package roots")
                continue
            if len(nested) > 1:
                reasons.add("Ambiguous workspace package")
            for prefix in prefixes | nested:
                for i in range(1, len(bits) + 1):
                    key = prefix + "/".join(bits[:i])
                    for target in (key + ".py", packages.get(key)):
                        if (
                            target in sources
                            and target != src
                            and src not in reverse[target]
                        ):
                            reverse[target].add(src)
                            edges += 1
                            if edges > 60000:
                                raise ValueError("edge limit")
    return reverse, edges


def covered_sources(tests, reverse):
    """Find files reachable through test imports, including transitive paths."""
    covered = set(tests)
    forward = defaultdict(set)
    for target, users in reverse.items():
        for user in users:
            forward[user].add(target)
    queue = deque(tests)
    while queue:
        for dep in forward[queue.popleft()]:
            if dep not in covered:
                covered.add(dep)
                queue.append(dep)
    return covered


def summarize(sources, tests, changed, reverse, reasons, edges, package_scope=False):
    graph = impact(sources, tests, changed, reverse)
    previous = {k: None for k in changed if k in sources}
    queue = deque(sorted(previous))
    while queue:
        path = queue.popleft()
        for dependent in sorted(reverse[path]):
            if dependent not in previous:
                previous[dependent] = path
                queue.append(dependent)
    hits = sorted(tests.intersection(previous))
    chains = []
    for path in hits[:50]:
        chain = [path]
        while previous[chain[-1]] is not None:
            chain.append(previous[chain[-1]])
        chains.append(
            list(reversed(chain))
            if len(chain) <= 24
            else [chain[-1], "…", *reversed(chain[:22])]
        )
    # A second changed file without test coverage must not hide behind a hit.
    covered = covered_sources(tests, reverse)
    if set(changed) - covered:
        reasons.add("At least one change has no known test path")
    targets = graph["tests"] if package_scope else hits
    if len(targets) > 256 or sum(map(len, targets)) > 16000:
        reasons.add("Selection exceeds argument budget")
    selected = targets if not reasons and len(targets) < len(tests) else []
    return {
        "package_graph": graph,
        "package_scope": package_scope,
        "files": len(sources),
        "edges": edges,
        "changed": changed,
        "reachable": len(previous),
        "test_files": len(tests),
        "matched": len(hits),
        "chains": chains,
        "selection": selected,
        "scope": "targeted" if selected else "full",
        "fallback": sorted(reasons),
    }
