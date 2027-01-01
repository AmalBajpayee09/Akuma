"""Bounded static repository overview. Never load project modules or run tools."""

import ast
import json
import os
import posixpath
import re
import tomllib
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from akuma.core.models import digest
from akuma.intelligence import graph, native, packages
from akuma.intelligence.scan import EXCLUDE
from akuma.testing.adapters import clean

JS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
LANG = {
    **dict.fromkeys(JS[:4], "JavaScript"),
    **dict.fromkeys(JS[4:], "TypeScript"),
    ".py": "Python",
    ".go": "Go",
    ".java": "Java",
}
MANAGERS = {
    "package-lock.json": "npm",
    "yarn.lock": "yarn",
    "pnpm-lock.yaml": "pnpm",
    "pnpm-workspace.yaml": "pnpm",
    "bun.lock": "bun",
    "bun.lockb": "bun",
    "requirements.txt": "pip",
    "poetry.lock": "poetry",
    "uv.lock": "uv",
    "go.mod": "Go modules",
    "pom.xml": "Maven",
    "build.gradle": "Gradle",
    "build.gradle.kts": "Gradle",
}
BOUNDARIES = {
    "package.json",
    "pyproject.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "setup.py",
    "setup.cfg",
}
CONFIG = {"tsconfig.json", "jsconfig.json", "pytest.ini"}
FRAMEWORKS = {
    "react": "React",
    "next": "Next.js",
    "express": "Express",
    "@nestjs/core": "NestJS",
    "vue": "Vue",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "pytest": "pytest",
    "vitest": "Vitest",
    "jest": "Jest",
    "playwright": "Playwright",
    "@playwright/test": "Playwright",
    "node:test": "node:test",
    "unittest": "unittest",
}
TEST = re.compile(
    r"\.(?:spec|test)\.[cm]?[jt]sx?$|_test\.go$|(?:^Test.*|.*Tests?)\.java$"
)
ROUTE = re.compile(
    r"""\b(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*(['"])(/[^'"\r\n]{0,159})\2"""
)
SAFE = re.compile(r"[a-zA-Z0-9_@.+ /-]{1,300}")


def scan(root, warnings):
    root = root.resolve(strict=True)
    if not root.is_dir() or root in (Path.home(), root.parent):
        raise ValueError("invalid project")
    files = {}
    total = seen = 0

    def fail(error):
        raise error

    for base, dirs, names in os.walk(root, onerror=fail):
        here = Path(base)
        seen += len(dirs) + len(names)
        if seen > 100000:
            raise ValueError("directory limit")
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and d not in EXCLUDE | {"coverage", "out"}
            and not (here / d).is_symlink()
            and (here / d).resolve().is_relative_to(root)
        )
        for name in sorted(names):
            path = here / name
            if name.startswith(".") or (
                path.suffix not in LANG
                and name not in BOUNDARIES | CONFIG | MANAGERS.keys()
            ):
                continue
            key = path.relative_to(root).as_posix()
            if (
                not SAFE.fullmatch(key)
                or re.search(
                    "secret|credential|password|token|private_key", key, re.IGNORECASE
                )
                or path.is_symlink()
                or not path.is_file()
                or not path.resolve().is_relative_to(root)
            ):
                warnings.add("Some paths were excluded")
                continue
            if len(files) >= 5000:
                raise ValueError("file limit")
            if name in MANAGERS and name not in BOUNDARIES | {"requirements.txt"}:
                files[key] = ""
                continue
            with path.open("rb") as stream:
                data = stream.read(500001)
            total += len(data)
            if total > 20_000_000:
                raise ValueError("byte limit")
            if len(data) > 500000 or b"\0" in data:
                warnings.add("Oversized or binary input skipped")
                continue
            try:
                files[key] = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                warnings.add("Non-UTF-8 input skipped")
    return files


def nearest(key, roots):
    return next((str(p) for p in PurePosixPath(key).parents if str(p) in roots), None)


def parse_config(name, text):
    obj = tomllib.loads(text) if name == "pyproject.toml" else json.loads(text)
    if not isinstance(obj, dict):
        raise TypeError("configuration")
    return obj


def declarations(files, warnings):
    tools = set()
    managers = set()
    aliases = {}
    names = defaultdict(set)
    workspaces = set()
    for key, text in files.items():
        path = PurePosixPath(key)
        name = path.name
        base = str(path.parent)
        if name in MANAGERS:
            managers.add(MANAGERS[name])
        if name == "pytest.ini":
            tools.add("pytest")
        try:
            if name == "package.json":
                obj = parse_config(name, text)
                if key == "package.json":
                    patterns = obj.get("workspaces", [])
                    if isinstance(patterns, dict):
                        patterns = patterns.get("packages", [])
                    if not isinstance(patterns, list) or len(patterns) > 64:
                        raise ValueError
                    for pattern in patterns:
                        if not isinstance(pattern, str) or not re.fullmatch(
                            r"[\w.-]+(?:/[\w.-]+)*(?:/\*)?", pattern
                        ):
                            warnings.add("Unsupported workspace glob")
                            continue
                        for manifest in files:
                            folder = posixpath.dirname(manifest)
                            if posixpath.basename(manifest) == "package.json" and (
                                folder == pattern
                                or (
                                    pattern.endswith("/*")
                                    and posixpath.dirname(folder) == pattern[:-2]
                                )
                            ):
                                workspaces.add(folder)
                mgr = str(obj.get("packageManager", "")).split("@")[0]
                if mgr in ("npm", "pnpm", "yarn", "bun"):
                    managers.add(mgr)
                if isinstance(obj.get("name"), str) and obj["name"]:
                    names[obj["name"]].add(base)
                for field in (
                    "dependencies",
                    "devDependencies",
                    "peerDependencies",
                    "optionalDependencies",
                ):
                    deps = obj.get(field, {})
                    if not isinstance(deps, dict):
                        raise TypeError
                    tools.update(deps.keys() & FRAMEWORKS.keys())
                script = obj.get("scripts", {}).get("test", "")
                if isinstance(script, str):
                    tools.update(re.findall(r"\b(?:vitest|jest|playwright)\b", script))
                    if re.search(r"\bnode\s+--test\b", script):
                        tools.add("node:test")
            elif name in ("pyproject.toml", "requirements.txt"):
                deps = text.splitlines()
                if name == "pyproject.toml":
                    obj = parse_config(name, text)
                    project = obj.get("project", {})
                    deps = list(project.get("dependencies", []))
                    for group in project.get("optional-dependencies", {}).values():
                        deps.extend(group)
                    if "pytest" in obj.get("tool", {}):
                        tools.add("pytest")
                for dep in deps:
                    match = re.match(r"\s*([\w.-]+)", str(dep).lower())
                    if match and match[1] in FRAMEWORKS:
                        tools.add(match[1])
            elif name in ("tsconfig.json", "jsconfig.json"):
                obj = parse_config(name, text)
                if "extends" in obj:
                    warnings.add("Inherited compiler options not expanded")
                options = obj.get("compilerOptions", {})
                prefix = options.get("baseUrl", ".")
                paths = options.get("paths", {})
                if (
                    not isinstance(paths, dict)
                    or len(paths) > 64
                    or not isinstance(prefix, str)
                    or len(prefix) > 300
                ):
                    raise ValueError
                rules = []
                for pattern, targets in paths.items():
                    if (
                        pattern.count("*") > 1
                        or len(pattern) > 160
                        or not isinstance(targets, list)
                        or not 1 <= len(targets) <= 8
                        or not all(
                            isinstance(t, str) and len(t) <= 200 and t.count("*") <= 1
                            for t in targets
                        )
                    ):
                        raise ValueError
                    rules.append((pattern, targets))
                if base not in aliases or name == "tsconfig.json":
                    aliases[base] = (prefix, rules)
        except (TypeError, ValueError, AttributeError, RecursionError):
            warnings.add("Unsupported or malformed manifest or compiler config")
    return tools, managers, aliases, names, workspaces


def web_links(text, aliases, names, reverse, warnings):
    count = 0

    def link(target, src):
        nonlocal count
        count += 1
        if count > 60000:
            raise ValueError("edge limit")
        reverse[target].add(src)

    resolutions = 0

    def resolve(src, ref):
        nonlocal resolutions
        resolutions += 1
        if resolutions > 20000 or len(ref) > 500:
            raise ValueError("import limit")
        base = nearest(src, aliases)
        choices = []
        if base is not None:
            prefix, rules = aliases[base]
            for pattern, targets in rules:
                left, star, right = pattern.partition("*")
                if ref == pattern or (
                    star
                    and ref.startswith(left)
                    and ref.endswith(right)
                    and len(ref) >= len(left) + len(right)
                ):
                    middle = ref[len(left) : len(ref) - len(right)]
                    choices.extend(
                        posixpath.join(base, prefix, t.replace("*", middle))
                        for t in targets
                    )
        if len(choices) > 32:
            raise ValueError("alias limit")
        parts = ref.split("/")
        n = 2 if ref.startswith("@") else 1
        package = "/".join(parts[:n])
        if not choices and package in names:
            if len(names[package]) != 1:
                warnings.add("Ambiguous workspace package")
                return False
            root = next(iter(names[package]))
            sub = "/".join(parts[n:]) or "index"
            choices = [posixpath.join(root, p, sub) for p in (".", "src")]
        if not choices:
            return False
        hits = set()
        for candidate in choices:
            path = posixpath.normpath(candidate)
            if path.startswith(("../", "/")) or path == "..":
                warnings.add("Alias outside checkout")
                continue
            for suffix in ("", *JS):
                for option in (path + suffix, path + "/index" + suffix):
                    if option in text:
                        hits.add(option)
        if len(hits) != 1:
            warnings.add("Missing or ambiguous alias target")
        for target in hits:
            link(target, src)
        return True

    native.node(text, JS, link, warnings, resolve=resolve)


def routes(files, tools, warnings):
    result = set()

    def add(key, method, path, line):
        if len(result) >= 250:
            warnings.add("Route list truncated")
            return
        if (
            re.fullmatch(r"/[\w./:{}<>-]{0,159}", path, re.ASCII)
            and clean(path) == path
        ):
            result.add((key, line, method.upper(), path))

    for key, text in files.items():
        if key.endswith(".py"):
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    tools.add((node.module or "").split(".")[0])
                elif isinstance(node, ast.Import):
                    tools.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        if (
                            isinstance(dec, ast.Call)
                            and isinstance(dec.func, ast.Attribute)
                            and dec.func.attr
                            in ("get", "post", "put", "patch", "delete", "route")
                            and dec.args
                            and isinstance(dec.args[0], ast.Constant)
                            and isinstance(dec.args[0].value, str)
                        ):
                            add(key, dec.func.attr, dec.args[0].value, dec.lineno)
        elif key.endswith(JS):
            for dep in re.findall(
                r"""\b(?:from\s*|import\s*|require\s*\(\s*)['"]([@\w:/.-]{1,100})['"]""",
                text,
            ):
                if dep in FRAMEWORKS:
                    tools.add(dep)
            for line, body in enumerate(text.splitlines(), 1):
                for m in ROUTE.finditer(body):
                    add(key, m[1], m[3], line)
    return [
        {"file": clean(k), "line": n, "method": m, "path": p}
        for k, n, m, p in sorted(result)
    ]


def understand(repo, changed=()):
    warnings = set()
    files = scan(repo, warnings)
    if len(changed) > 128 or any(
        not SAFE.fullmatch(k) or ".." in k.split("/") or k.startswith("/")
        for k in changed
    ):
        raise ValueError("invalid relative paths")
    roots = {
        str(PurePosixPath(k).parent)
        for k in files
        if PurePosixPath(k).name in BOUNDARIES
    }
    tools, managers, aliases, names, workspaces = declarations(files, warnings)
    sources = {k for k in files if PurePosixPath(k).suffix in LANG}
    py = {k for k in sources if k.endswith(".py")}
    web = {k: files[k] for k in sorted(sources) if k.endswith(JS)}
    tests = {
        k for k in sources if graph.test_path(k) or TEST.search(PurePosixPath(k).name)
    }
    if len(roots) > 512:
        raise ValueError("manifest limit")
    reverse, _ = graph.python_links(files, py, warnings)
    web_links(web, aliases, names, reverse, warnings)
    owners = {k: nearest(k, roots) or packages.owner(k) for k in sources}
    if any(graph.test_path(k) for k in py):
        tools.add("pytest")
    if set(changed) - py - web.keys():
        warnings.add("Missing, configuration or unsupported change")
    if any(
        PurePosixPath(k).name in ("__init__.py", "setup.py", "conftest.py")
        for k in changed
    ):
        warnings.add("Shared Python setup changed")
    if changed and set(changed) - graph.covered_sources(tests, reverse):
        warnings.add("At least one change has no known test path")
    info = packages.impact(sources, tests, changed, reverse, owners=owners)
    endpoints = routes(files, tools, warnings)
    if any(k.endswith((".go", ".java")) for k in sources):
        warnings.add("Go and Java are inventory only in this map")
    if not sources:
        warnings.add("No supported source files")
    counts = Counter(LANG[PurePosixPath(k).suffix] for k in sources)
    if changed and not info["tests"]:
        warnings.add("No linked test files")

    def labels(items):
        return sorted(clean(k) for k in items)

    return {
        "schema_version": 1,
        "executed": False,
        "indexed": len(files),
        "languages": dict(sorted(counts.items())),
        "frameworks": sorted({FRAMEWORKS[k] for k in tools if k in FRAMEWORKS}),
        "package_managers": sorted(managers),
        "test_files": labels(tests),
        "manifest_roots": labels(roots),
        "workspace_members": labels(workspaces),
        "packages": labels(info["packages"]),
        "consumers": {clean(k): labels(v) for k, v in info["consumers"].items()},
        "endpoints": endpoints,
        "changed": labels(changed),
        "affected": labels(info["affected"]),
        "linked_tests": labels(info["tests"]),
        "warnings": sorted(warnings),
        "recommendation": "overview"
        if not changed
        else ("full" if warnings else "review linked tests"),
        "snapshot": digest(
            json.dumps(
                {k: digest(v.encode()) for k, v in files.items()}, sort_keys=True
            ).encode()
        ),
    }
