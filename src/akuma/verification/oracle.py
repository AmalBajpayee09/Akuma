"""Derive held-out integer probes from an explicit inclusive lower-bound contract."""

import ast
import re
from dataclasses import dataclass

from akuma.core.models import digest
from akuma.debugging.reproduce import classify
from akuma.testing.adapters import clean

PROBE = "test_akuma_contract.py"


@dataclass(frozen=True)
class Contract:
    path: str
    symbol: str
    line: int
    threshold: int
    original: bytes
    frozen: tuple

    def probes(self):
        return (
            f"from {self.path[:-3]} import {self.symbol}\n"
            + "".join(
                f"def test_edge_{i}():\n    assert {self.symbol}({x}) is {expected}\n"
                for i, (x, expected) in enumerate(
                    [
                        (self.threshold - 1, False),
                        (self.threshold, True),
                        (self.threshold + 1, True),
                    ]
                )
            )
        ).encode()


def freeze(root, files, locations):
    if len(locations) != 1 or PROBE in files:
        return None
    hit = locations[0]
    path = hit["path"]
    if not re.fullmatch(r"[a-zA-Z]\w*\.py", path) or re.search(
        "test|config|setup|conftest", path, re.I
    ):
        return None
    data = (root / path).read_bytes()
    if digest(data) != files[path]["sha256"]:
        return None
    tree = ast.parse(data)
    functions = [
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == hit["symbol"]
    ]
    if len(functions) != 1:
        return None
    func = functions[0]
    doc = ast.get_docstring(func) or ""
    match = re.fullmatch(r"[A-Za-z ]+ from ([0-9]{1,9}) inclusive\.?", doc)
    if (
        not match
        or func.decorator_list
        or len(func.body) != 2
        or len(func.args.args) != 1
    ):
        return None
    n = int(match[1])
    stmt = func.body[1]
    line = data.decode().splitlines()[stmt.lineno - 1]
    if (
        clean(line) != line
        or line != f"    return {func.args.args[0].arg} > {n}"
        or stmt.end_lineno != stmt.lineno
    ):
        return None
    return Contract(
        path,
        func.name,
        stmt.lineno,
        n,
        data,
        tuple((k, v["sha256"]) for k, v in files.items()),
    )


def unchanged(root, contract, expected, challenge):
    changes = expected if isinstance(expected, dict) else {contract.path: expected}
    for name, sha in contract.frozen:
        p = root / name
        if (
            p.is_symlink()
            or not p.is_file()
            or not p.resolve().is_relative_to(root.resolve(strict=True))
            or digest(p.read_bytes())
            != (digest(changes[name]) if name in changes else sha)
        ):
            return False
    if challenge:
        p = root / PROBE
        if p.is_symlink() or not p.is_file() or p.read_bytes() != contract.probes():
            return False
    return True


def evaluate(before, repeated, after, challenge, probe_count=3):
    if probe_count not in (3, 6, 9):
        return "INCONCLUSIVE"
    if classify(before, repeated) != "REPRODUCED":
        return "INCONCLUSIVE"
    expected = {c.id for c in before}
    if (
        len(expected) != len(before)
        or len(after) != len(expected)
        or {c.id for c in after} != expected
    ):
        return "REJECTED"
    if any(c.status not in {"pass", "fail"} for c in before):
        return "INCONCLUSIVE"
    if any(c.status != "pass" for c in after):
        return "REJECTED"
    probes = {f"{PROBE}::test_edge_{i}" for i in range(probe_count)}
    if (
        len(challenge) != len(expected) + probe_count
        or {c.id for c in challenge} != expected | probes
    ):
        return "REJECTED"
    return "VERIFIED" if all(c.status == "pass" for c in challenge) else "REJECTED"
