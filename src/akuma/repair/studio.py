"""Build an external specification only from documented expectations."""

import ast
import json
import re

from akuma.repair import isolated
from akuma.intelligence.scan import inventory


def prepare(root, sha, oracle):
    files = inventory(root)["files"]
    spec = root.parent / "oracle.json"
    if oracle is not None:
        try:
            config = json.loads(oracle)
            allowed = {
                "reproduction",
                "held_out",
                "observe",
                "additional",
                "follow_call",
            }
            if not isinstance(config, dict) or set(config) - allowed:
                return None
        except (ValueError, TypeError):
            return None
    else:
        targets = []
        for path, info in files.items():
            if not path.endswith(".py") or info.get("invalid") or "test" in path:
                continue
            for func in ast.parse((root / path).read_bytes()).body:
                if not isinstance(func, ast.FunctionDef) or len(func.body) != 2:
                    continue
                match = re.fullmatch(
                    r"[A-Za-z ]+ from ([0-9]{1,9}) inclusive\.?",
                    ast.get_docstring(func) or "",
                )
                if not match:
                    continue
                n = int(match[1])
                targets.append(
                    dict(
                        observe="boolean",
                        reproduction=dict(argument=n, expected="True"),
                        held_out=[
                            dict(argument=x, expected=str(x >= n))
                            for x in (n - 1, n + 1, n + 2)
                        ],
                    )
                )
        if len(targets) != 1:
            return None
        config = targets[0]
    spec.write_text(
        json.dumps(
            dict(
                config, revision=sha, hashes={k: v["sha256"] for k, v in files.items()}
            )
        )
    )
    try:
        isolated.read_spec(spec, files)
    except ValueError:
        return None
    return spec


def reconstruct(root, spec, run):
    frozen = isolated.read_spec(spec, inventory(root)["files"])
    bundle = isolated.freeze_external(root, frozen, run.diagnosis["locations"])
    if bundle:
        for group in isolated.combinations(bundle):
            if "".join(e.diff for e in group) == run.candidate_diff:
                return {
                    p.path: (p.original, e.data)
                    for p, e in zip(bundle.parts, group, strict=True)
                }
    raise ValueError("candidate changed")
