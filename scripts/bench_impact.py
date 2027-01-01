"""Run only fixed, reviewed controls in fresh temporary directories."""

import argparse
import json
import platform
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from akuma.core.models import digest
from akuma.intelligence import graph, native
from akuma.intelligence.check import junit
from akuma.runtime.runner import execute
from akuma.testing.adapters import parse_tap

PACKAGE_SHA = "e20bbc86912139e978cc9d58e73951a7c95e7b604a689e901473c6df349bef93"
ROOT = Path(__file__).resolve().parents[1]
JS = {
    "src/fee.js": "module.exports = n => n >= 500;",
    "tests/fee.test.js": """const free = require('../src/fee.js');
const test = require('node:test');
const assert = require('node:assert/strict');
test('threshold', () => assert.equal(free(500), true));
""",
    "tests/other.test.js": "require('node:test')('other', () => {});",
}


def snapshot(files):
    return digest(json.dumps(files, sort_keys=True).encode())


def controls():
    package = ROOT / "examples/package-impact"
    py = {
        p.relative_to(package).as_posix(): p.read_text(encoding="utf-8")
        for p in package.rglob("*.py")
    }
    if snapshot(py) != PACKAGE_SHA:
        raise ValueError("Package fixture changed. Review before updating its digest.")
    yield "python", py, "libs/rates/tax.py", "// 10", "// 20", "test_total"
    yield "javascript", JS, "src/fee.js", ">= 500", "> 500", "threshold"


def run(language, files, paths):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        if language == "python":
            argv = [
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-q",
                "--junitxml=out.xml",
                *paths,
            ]
        else:
            argv = ["node", "--test", "--test-reporter=tap", *paths]
        meta, output = execute(argv, root, 45)
        if meta["timeout"] or meta["exit_code"] not in (0, 1):
            raise RuntimeError(meta)
        if language == "python":
            cases = junit((root / "out.xml").read_bytes())
            states = [(x.id, x.state) for x in cases]
        else:
            cases = parse_tap(output.replace("\r\n", "\n"))
            states = [(x.id, x.status) for x in cases]
        if len(states) != len(paths) or len(dict(states)) != len(states):
            raise ValueError("Expected one unique case per control file")
        if any(s not in ("pass", "passed", "failure", "fail") for _, s in states):
            raise ValueError("Unexpected case outcome")
        failed = sorted(k for k, s in states if s in ("failure", "fail"))
        if bool(failed) != bool(meta["exit_code"]):
            raise ValueError("Exit status disagrees with case results")
        return {
            "ms": meta["duration_ms"],
            "cases": sorted(dict(states)),
            "failed": failed,
        }


def compare(full, selected, expected):
    for run_result in (full, selected):
        if not set(run_result["failed"]).issubset(run_result["cases"]):
            raise ValueError("Unknown failing case")
    if not set(selected["cases"]).issubset(full["cases"]):
        raise ValueError("Unknown selected case")
    if [key.split("::")[-1] for key in full["failed"]] != expected:
        raise ValueError("Full suite missed its expected control outcome")
    if full["failed"] != selected["failed"]:
        raise ValueError(
            f"Failure mismatch: full={full['failed']} selected={selected['failed']}"
        )


def audit(language, files, changed, old, new, case, repeats):
    if files[changed].count(old) != 1:
        raise ValueError("Unexpected control source")
    broken = {**files, changed: files[changed].replace(old, new)}
    tests = sorted(k for k in files if graph.test_path(k) or k.endswith(".test.js"))
    rows = []
    identities = None
    for phase, source in (("clean", files), ("broken", broken), ("restored", files)):
        data = {k: v.encode() for k, v in source.items()}
        plan = (
            graph.analyze(data, [changed], package_scope=True)
            if language == "python"
            else native.analyze(data, [changed], language)
        )
        targets = plan["selection"]
        if plan["scope"] != "targeted" or not set(targets) < set(tests) or not targets:
            raise ValueError(f"Expected a reduced plan: {plan['fallback']}")
        paths = {"full": tests, "selected": targets}
        samples = []
        for index in range(repeats):
            order = list(paths) if index % 2 == 0 else list(reversed(paths))
            pair = {k: run(language, source, paths[k]) for k in order}
            compare(pair["full"], pair["selected"], [case] if phase == "broken" else [])
            current = {k: pair[k]["cases"] for k in paths}
            if identities is None:
                identities = current
            elif current != identities:
                raise ValueError("Test identities changed between phases")
            samples.append(pair)
        rows.append(
            {
                "phase": phase,
                "snapshot": snapshot(source),
                "paths": paths,
                "median_ms": {
                    k: statistics.median(p[k]["ms"] for p in samples) for k in paths
                },
                "samples": samples,
            }
        )
    return {"language": language, "changed": changed, "phases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 11))
    args = parser.parse_args()
    result = {
        "python": platform.python_version(),
        "system": platform.system(),
        "repeats": args.repeats,
        "results": [audit(*control, args.repeats) for control in controls()],
    }
    print(json.dumps(result, indent=2))
