"""Compare immutable Python snapshots. Only the isolated runner executes source."""

import json
import keyword
import math
import re
import tempfile
from itertools import product
from math import prod
from pathlib import Path
from statistics import median
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from akuma.core.models import digest
from akuma.core.service import run_project
from akuma.intelligence.scan import inventory
from akuma.lab import behavior
from akuma.repair.isolated import image_id
from akuma.testing.adapters import clean

PROBE = "test_akuma_generated.py"
CONFIG = {"pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini"}


def fingerprint(files):
    return digest(
        json.dumps({k: digest(v) for k, v in files.items()}, sort_keys=True).encode()
    )


def protected(name):
    p = Path(name)
    return (
        name in CONFIG
        or p.name in {"conftest.py", "tests.py", "test.py"}
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
        or bool(set(p.parts) & {"tests", "test"})
    )


def read(root, include=()):
    root = Path(root).resolve(strict=True)
    found = {}
    for key, item in inventory(root)["files"].items():
        if include and key not in include:
            continue
        if not (key.endswith(".py") or key in CONFIG):
            continue
        path = root / key
        if not path.resolve().is_relative_to(root) or path.is_symlink() or key == PROBE:
            raise ValueError("unsafe or reserved path")
        data = path.read_bytes()
        if digest(data) != item["sha256"]:
            raise ValueError("source changed during read")
        found[key] = data
    if not found or (include and set(include) != set(found)):
        raise ValueError("missing Python inputs")
    return found


def cost(v):
    if isinstance(v, list):
        return sum(map(cost, v))
    if isinstance(v, dict):
        return sum(len(k) + cost(x) for k, x in v.items())
    return len(v) if isinstance(v, str) else abs(v or 0)


def public(v, depth=0):
    if depth > 5:
        return False
    if isinstance(v, list):
        return len(v) <= 32 and all(public(x, depth + 1) for x in v)
    if isinstance(v, dict):
        return len(v) <= 32 and all(
            public(k, depth + 1) and public(x, depth + 1) for k, x in v.items()
        )
    if isinstance(v, float) and not math.isfinite(v):
        return False
    return len(str(v)) <= 100 and clean(str(v)) == str(v)


def weight(value):
    if isinstance(value, list):
        return (
            cost(value),
            json.dumps(value),
        )
    return (abs(value), value)


class Rule(BaseModel):
    """Finite independent oracle. No user-supplied code is evaluated by the host."""

    model_config = ConfigDict(extra="forbid", strict=True)
    target: str = Field(pattern=r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)+$", max_length=150)
    kind: Literal[
        "at_least",
        "at_most",
        "absolute",
        "identity",
        "examples",
        "calls",
        "sum",
        "maximum",
        "minimum",
    ]
    axes: list[list[int]] = Field(default_factory=list, max_length=4)
    calls: list[tuple[list[JsonValue], JsonValue]] = Field(
        default_factory=list, max_length=201
    )
    boundary: int | None = Field(None, ge=-(10**10), le=10**10)
    radius: int = Field(12, ge=1, le=100)
    examples: list[tuple[int, str | int | bool]] = Field(
        default_factory=list, max_length=201
    )

    @model_validator(mode="after")
    def validate_rule(self):
        if any(
            keyword.iskeyword(x) or x.startswith("__") for x in self.target.split(".")
        ):
            raise ValueError("invalid target")
        if self.kind in {"sum", "maximum", "minimum"}:
            if (
                self.calls
                or self.examples
                or len(self.axes) < 2
                or prod(map(len, self.axes)) > 201
                or any(
                    not axis
                    or len(set(axis)) != len(axis)
                    or any(abs(i) > 10**12 for i in axis)
                    for axis in self.axes
                )
            ):
                raise ValueError("choose 2–4 axes and up to 201 combinations")
            return self
        if self.kind == "calls":
            if (
                self.axes
                or self.examples
                or not self.calls
                or len({json.dumps(args, sort_keys=True) for args, _ in self.calls})
                != len(self.calls)
                or any(
                    not 1 <= len(args) <= 8
                    or any(not public(x) for x in [*args, expected])
                    for args, expected in self.calls
                )
            ):
                raise ValueError("provide distinct public argument lists")
            return self
        if self.axes or self.calls:
            raise ValueError("incompatible rule fields")
        if self.kind == "examples":
            if (
                not self.examples
                or len({k for k, v in self.examples}) != len(self.examples)
                or any(
                    abs(k) > 10**12 or len(str(v)) > 100 or clean(str(v)) != str(v)
                    for k, v in self.examples
                )
            ):
                raise ValueError("provide distinct, public examples")
        elif self.examples or (self.kind.startswith("at_") and self.boundary is None):
            raise ValueError("invalid property")
        return self

    def points(self):
        if self.kind == "calls":
            return self.calls
        if self.axes:
            oracle = {"sum": sum, "maximum": max, "minimum": min}[self.kind]
            return [
                (args, oracle(args))
                for args in sorted(
                    map(list, product(*self.axes)), key=weight, reverse=True
                )
            ]
        if self.kind == "examples":
            return self.examples
        b = self.boundary or 0
        xs = set(range(b - self.radius, b + self.radius + 1)) | {0, -1, 1}
        return [
            (
                x,
                {
                    "at_least": x >= b,
                    "at_most": x <= b,
                    "absolute": abs(x),
                    "identity": x,
                }[self.kind],
            )
            for x in sorted(xs, key=lambda v: (-abs(v), v))
        ]

    def generate(self, files):
        module, name = self.target.rsplit(".", 1)
        if module.replace(".", "/") + ".py" not in files:
            raise ValueError("target must be an indexed source module")
        lines = [f"from {module} import {name} as subject"]
        points = {}
        for i, (arg, want) in enumerate(self.points()):
            test = f"test_case_{i:03d}"
            params = ", ".join(map(repr, arg)) if isinstance(arg, list) else repr(arg)
            stmt = f"actual = subject({params})\n    assert type(actual) is {type(want).__name__} and actual == {want!r}"
            if self.kind == "calls":
                stmt = f"import json\n    actual = subject({params})\n    assert json.dumps(actual, sort_keys=True, allow_nan=False) == {json.dumps(want, sort_keys=True)!r}"
            lines.append(f"def {test}():\n    {stmt}")
            points[f"{PROBE}::{test}"] = {
                "input": arg,
                "expected": want,
                "pytest": lines[0] + "\n" + lines[-1] + "\n",
            }
        return ("\n".join(lines) + "\n").encode(), points


def load_rule(path):
    if path is None:
        return None
    if path.stat().st_size > 64000:
        raise ValueError("rule too large")
    return Rule.model_validate_json(path.read_bytes())


def trial(files, image, rule=None, repeats=2, *, targets=None):
    if rule and targets:
        raise ValueError("full suite required for rules")
    if not 2 <= repeats <= 5:
        raise ValueError("choose 2 to 5 repetitions")
    files = files.copy()
    points = {}
    if rule:
        files[PROBE], points = rule.generate(files)
    result = {
        "snapshot": fingerprint(files),
        "runs": [],
        "verdict": "INCONCLUSIVE",
        "cases": {},
    }
    previous = None
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve(strict=True)
        for name, data in files.items():
            path = root / name
            if not path.resolve().is_relative_to(root) or path == root:
                raise ValueError("invalid snapshot")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if read_index(root) != files:
            raise ValueError("incomplete snapshot")
        for _ in range(repeats):
            run = run_project(
                root,
                docker=True,
                _image=image,
                **({"_targets": targets} if targets else {}),
            )
            result["runs"].append(
                {
                    "id": run.run_id,
                    "ms": sum(
                        e.get("duration_ms", 0) for e in run.events if "exit_code" in e
                    ),
                    "status": run.status,
                }
            )
            if run.status not in {"PASSED", "FAILED"} or not run.cases:
                result["reason"] = run.reason or "incomplete execution"
                return result
            outcomes = {c.id: (c.status, c.signature, c.location) for c in run.cases}
            if len(outcomes) != len(run.cases):
                result["reason"] = "duplicate test IDs"
                return result
            if previous is not None and outcomes != previous:
                result["reason"] = "unstable outcomes"
                return result
            previous = outcomes
    cases = {k: v[0] for k, v in previous.items()}
    result.update(
        cases=cases,
        passed=list(cases.values()).count("pass"),
        total=len(cases),
        median_ms=median(x["ms"] for x in result["runs"]),
    )
    if not points.keys() <= cases.keys() or any(
        v not in ("pass", "fail") for v in cases.values()
    ):
        result["reason"] = "skipped, missing or errored checks"
        return result
    failures = [points[k] for k in points if cases[k] == "fail"]
    if failures:
        result["counterexample"] = {
            "first": failures[0]["input"],
            "smallest": min(failures, key=lambda x: weight(x["input"])),
            "failing_inputs": len(failures),
        }
    result["verdict"] = "FAIL" if "fail" in cases.values() else "PASS"
    return result


def read_index(root):
    return {k: (root / k).read_bytes() for k in inventory(root)["files"]}


def compare(before, after):
    b, a = before["cases"], after["cases"]
    fixed = sorted(k for k in b if b[k] == "fail" and a.get(k) == "pass")
    broken = sorted(k for k in b if b[k] == "pass" and a.get(k) != "pass")
    missing = sorted(b.keys() - a.keys())
    verdict = (
        "INCONCLUSIVE"
        if "INCONCLUSIVE" in (before["verdict"], after["verdict"]) or missing
        else "REGRESSION"
        if broken
        else "FAIL"
        if after["verdict"] == "FAIL"
        else "PASS"
    )
    return {
        "verdict": verdict,
        "fixed": fixed,
        "regressions": broken,
        "missing": missing,
    }


def arena(base, candidates, rule=None, repeats=2):
    if not 2 <= len(candidates) <= 8:
        raise ValueError("supply 2 to 8 distinct candidates")
    image = image_id()
    before = trial(base, image, rule, repeats)
    rows = []
    for label, files in candidates.items():
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}", label) or clean(label) != label:
            raise ValueError("invalid label")
        modified = [
            k
            for k in set(files) | set(base)
            if protected(k) and base.get(k) != files.get(k)
        ]
        if modified:
            rows.append(
                {
                    "label": label,
                    "verdict": "DISQUALIFIED",
                    "protected_changes": sorted(modified),
                }
            )
            continue
        run = trial(files, image, rule, repeats)
        rows.append({**run, **compare(before, run), "label": label})
    rows.sort(
        key=lambda row: (
            {
                "PASS": 0,
                "FAIL": 1,
                "REGRESSION": 2,
                "INCONCLUSIVE": 3,
                "DISQUALIFIED": 4,
            }[row["verdict"]],
            len(row.get("regressions", [])),
            -len(row.get("fixed", [])),
        )
    )
    return {
        "feature": "arena",
        "behavior": behavior.build(
            before,
            {r["label"]: r for r in rows},
            rule.generate(base)[1] if rule else None,
        ),
        "image": image,
        "baseline": before,
        "candidates": rows,
        "winners": [r["label"] for r in rows if r["verdict"] == "PASS"],
    }


def counterexample(files, rule):
    image = image_id()
    result = trial(files, image, rule)
    return dict(feature="counterexample", image=image, rule=rule.model_dump(), **result)


def impact(base, patch, rule=None):
    """Run a single proposed patch against unchanged tests and an optional rule."""
    from akuma.lab.patch import apply

    changed = apply(base, patch)
    image = image_id()
    before = trial(base, image, rule)
    after = trial(changed, image, rule)
    delta = compare(before, after)
    if before["cases"].keys() != after["cases"].keys():
        delta["verdict"] = "INCONCLUSIVE"
    return {
        "feature": "impact",
        "image": image,
        "patch_digest": digest(patch),
        "before": before,
        "after": after,
        "verdict": delta["verdict"],
        "behavior": behavior.build(
            before, {"Patch": after}, rule.generate(base)[1] if rule else None
        ),
    }
