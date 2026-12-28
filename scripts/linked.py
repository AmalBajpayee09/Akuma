"""A controlled two-defect integration test. Neither partial repair is sufficient."""

import json
import tempfile
from pathlib import Path

from akuma import run_project
from akuma.core.models import digest
from akuma.evidence.capsule import export, replay

SOURCES = {
    "shipping.py": """from rules import classify

def shipping(quantity):
    return classify(10, quantity)
""",
    "rules.py": """def classify(quantity, minimum):
    if quantity <= minimum:
        return 'wait'
    return 'ready'
""",
    "test_shipping.py": """from shipping import shipping

def test_at():
    assert shipping(10) == 'ready'

def test_below():
    assert shipping(9) == 'wait'

def test_above():
    assert shipping(11) == 'ready'
""",
}


def prepare(tmp, revision):
    root = tmp / "snapshot"
    root.mkdir()
    for path, text in SOURCES.items():
        (root / path).write_bytes(text.encode())
    hashes = {k: digest(v.encode()) for k, v in SOURCES.items()}
    spec = tmp / "spec.json"
    spec.write_text(
        json.dumps(
            dict(
                revision=revision,
                follow_call=True,
                hashes=hashes,
                reproduction=dict(argument=10, expected="ready"),
                held_out=[
                    dict(argument=k, expected=v)
                    for k, v in [(0, "wait"), (8, "wait"), (12, "ready")]
                ],
            )
        )
    )
    return root, spec


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        import subprocess

        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[1],
            text=True,
        ).strip()
        root, spec = prepare(tmp, revision)
        r = run_project(
            root,
            docker=True,
            spec=spec,
            mode="repair",
            provider="ollama",
            model="qwen2.5-coder:1.5b",
        )
        print(
            "Linked call and condition",
            r.verdict,
            r.reason,
            len(r.cases),
            len(r.challenger),
            flush=True,
        )
        assert r.verdict == "VERIFIED" and len(r.challenger) == 6
        assert "+    return classify(quantity, 10)" in r.candidate_diff
        assert "+    if quantity < minimum:" in r.candidate_diff
        archive = tmp / "linked.zip"
        export(r.run_id, archive)
        assert replay(archive, root, docker=True, spec=spec).verdict == "VERIFIED"


if __name__ == "__main__":
    main()
