"""Heuristics for self-contained native runner snapshots. No project execution."""

import posixpath
import re
from collections import defaultdict
from pathlib import PurePosixPath

from akuma.intelligence.graph import summarize
from akuma.lab.languages import SUFFIXES, TESTS


def analyze(files, changed, language, *, package_scope=False):
    if not changed or len(changed) > 128 or any(not k or len(k) > 300 for k in changed):
        raise ValueError("supply 1–128 relative paths")
    sources = {k for k in files if k.endswith(SUFFIXES[language])}
    tests = {k for k in sources if re.search(TESTS[language], PurePosixPath(k).name)}
    reasons = set()
    if not tests:
        reasons.add("No standard test files detected")
    if set(changed) - sources:
        reasons.add("Missing, deleted or configuration input")
    reverse = defaultdict(set)
    edges = 0

    def link(target, user):
        nonlocal edges
        if user != target and user not in reverse[target]:
            reverse[target].add(user)
            edges += 1
            if edges > 60000:
                raise ValueError("edge limit")

    try:
        text = {k: files[k].decode("utf8") for k in sorted(sources)}
    except UnicodeDecodeError:
        reasons.add("Unsupported source encoding")
        text = {}
    if language == "go":
        go(text, tests, files.get("go.mod", b""), link, reasons)
    elif language == "java":
        java(text, tests, link, reasons)
    else:
        node(text, SUFFIXES[language], link, reasons)
    return summarize(
        sources, tests, sorted(set(changed)), reverse, reasons, edges, package_scope
    )


def node(text, suffixes, link, reasons, *, resolve=None):
    for src, body in text.items():
        if re.search(
            r"""\b(?:import\s*\(|require\s*\(\s*(?![\s'"])|require\.resolve|eval\s*\()""",
            body,
        ):
            reasons.add("Dynamic module loading")
        for match in re.finditer(
            r"""\b(from\s*|import\s*|require\s*\(\s*)['"]([^'"\n]+)['"]""", body
        ):
            ref = match[2]
            if match[1].startswith("require") and not re.match(
                r"\s*\)", body[match.end() : match.end() + 256]
            ):
                reasons.add("Computed require")
            if ref.startswith("node:"):
                continue
            if not ref.startswith(("./", "../")):
                if resolve is not None and resolve(src, ref):
                    continue
                reasons.add("Package or alias outside relative graph")
                continue
            base = posixpath.normpath(posixpath.join(posixpath.dirname(src), ref))
            options = {base}
            for suffix in suffixes:
                options.update((base + suffix, posixpath.join(base, "index" + suffix)))
            if base.endswith((".js", ".mjs", ".cjs")):
                options.add(base[:-2] + "ts")
            hits = {path for path in options if path in text}
            if len(hits) != 1:
                reasons.add("Ambiguous or missing relative import")
            for path in hits:
                link(path, src)


def go(text, tests, manifest, link, reasons):
    match = re.search(rb"(?m)^module[ \t]+([^\s]+)", manifest)
    module = match[1].decode(errors="replace") if match else ""
    groups = defaultdict(set)
    for path in text:
        groups[posixpath.dirname(path)].add(path)
    for src, body in text.items():
        folder = posixpath.dirname(src)
        for path in groups[folder]:
            if path not in tests or src in tests:
                link(path, src)
        if "//go:embed" in body or 'import "C"' in body:
            reasons.add("External build inputs")
        for clause in re.finditer(r"\bimport\s*(?:\(([^)]*)\)|([^\n;]+))", body):
            refs = re.findall(r'["`]([^"`\n]+)["`]', clause[1] or clause[2] or "")
            if not refs:
                reasons.add("Unresolved Go import")
            for ref in refs:
                if module and (ref == module or ref.startswith(module + "/")):
                    package = groups.get(ref[len(module) :].lstrip("/"), set()) - tests
                    if not package:
                        reasons.add("Missing local package")
                    for path in package:
                        link(path, src)
                elif "." in ref.split("/")[0]:
                    reasons.add("External Go module")


def java(text, tests, link, reasons):
    classes = defaultdict(set)
    for path, body in text.items():
        classes[PurePosixPath(path).stem].add(path)
        for name in re.findall(r"\b(?:class|record|interface|enum)\s+([\w$]+)", body):
            classes[name].add(path)
        if re.search(r"\b(?:forName|loadClass|ServiceLoader)\b", body):
            reasons.add("Dynamic Java class lookup")
        if path in tests and not re.fullmatch(
            r"[A-Za-z_$][\w$]*", PurePosixPath(path).stem
        ):
            reasons.add("Unsupported class name")
    if any(len(paths) > 1 for paths in classes.values()):
        reasons.add("Ambiguous Java type")
    for src, body in text.items():
        seen = set()
        for token in re.finditer(r"[\w$]+", body):
            if token[0] not in classes or token[0] in seen:
                continue
            seen.add(token[0])
            for path in classes[token[0]]:
                link(path, src)
