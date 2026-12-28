"""Run SHA-pinned original upstream modules in Docker with external oracles."""

import json
import tempfile
import urllib.request
from pathlib import Path

from akuma import run_project
from akuma.core.models import digest

CASES = [
    (
        "mahmoud/boltons",
        "8a2a93d8213e1fa4da30c8167ab1a18caad17a17",
        {
            "boltons/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "boltons/strutils.py": "48adba7e3a92d7a79270238759f9a1ecc669d21b3ce789be2777f7e32d9b27ae",
            "tests/test_strutils.py": "a62d2bb411facdcb4d59c3faa3371fe49fab327365e1b4ced1d2afd5a5207b07",
        },
        "boltons.strutils",
        "bytes2human",
        [(1024, "1K"), (1023, "1023B"), (2048, "2K")],
        [(0, "0B"), (-1024, "-1K"), (1048576, "1M")],
    ),
    (
        "python-humanize/humanize",
        "b95a05e9dcc3e75213e00468aff47c7aa9a8a00a",
        {
            "humanize/__init__.py": "d1e5ca1e8e6ce923257cc2ed225ba72c8ce33f461d173fd9f650ce1513b91887",
            "humanize/number.py": "446eabd750ddad6954fd4e05422209c9b3480733235bb390a32f42e49c5f59a4",
            "humanize/filesize.py": "d15460f83776c6dd49b1c50fc7bd10025ddba9253ce6baaced381cbc1d868fa8",
            "humanize/time.py": "cf5f23e01bd2589df06d098174410994b747da02eaf9f4e23d65ef108c4844ec",
        },
        "humanize.time",
        "naturaltime",
        [(3600, "an hour ago"), (3599, "59 minutes ago"), (3601, "an hour ago")],
        [(7200, "2 hours ago"), (-3600, "an hour from now"), (60, "a minute ago")],
    ),
]


def fetch(repo, sha, name):
    url = f"https://raw.githubusercontent.com/{repo}/{sha}/{name}"
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read(500001)


def prepare(folder, case, reader=fetch):
    repo, revision, files, module, symbol, examples, held = case
    root = folder / "input"
    root.mkdir()
    hashes = files.copy()
    for name, expected in files.items():
        data = reader(repo, revision, name)
        if digest(data) != expected:
            raise ValueError("upstream hash mismatch")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    tests = f"from {module} import {symbol}\n" + "".join(
        f"def test_example_{i}():\n    assert {symbol}({x}) == {y!r}\n"
        for i, (x, y) in enumerate(examples)
    )
    (root / "test_examples.py").write_bytes(tests.encode())
    hashes["test_examples.py"] = digest(tests.encode())
    spec = folder / "spec.json"
    spec.write_text(
        json.dumps(
            dict(
                revision=revision,
                hashes=hashes,
                reproduction=dict(argument=examples[0][0], expected=examples[0][1]),
                held_out=[dict(argument=x, expected=y) for x, y in held],
            )
        )
    )
    return root, spec


def main():
    success = True
    for case in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            root, spec = prepare(Path(tmp), case)
            r = run_project(
                root,
                docker=True,
                mode="repair",
                spec=spec,
                provider="ollama",
                model="qwen2.5-coder:1.5b",
            )
            proof = dict(
                repo=case[0],
                revision=r.commit,
                verdict=r.verdict,
                reason=r.reason,
                status=r.status,
                diagnosis=r.diagnosis,
                image=r.environment.get("image"),
                model=r.model,
                executions=[
                    (e["stage"], e["exit_code"]) for e in r.events if "exit_code" in e
                ],
                proposals=[e for e in r.events if e["stage"] == "PROPOSE"],
                lines=[e["line"] for e in r.events if e["stage"] == "EVALUATE"],
                baseline=len(r.cases),
                regression=len(r.regression),
                challenge=len(r.challenger),
                failures=[c.id for c in r.cases if c.status != "pass"],
            )
            print(json.dumps(proof), flush=True)
            success &= (
                r.verdict == "VERIFIED"
                and bool(proof["proposals"])
                and all(p["usage"].get("eval_count", 0) > 0 for p in proof["proposals"])
            )
    if not success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
