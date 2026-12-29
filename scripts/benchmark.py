"""Small offline regression benchmark. Run from a clean Git clone with Akuma installed."""

import argparse
import json
import os
import platform
import tempfile
import time
from pathlib import Path

from akuma import run_project
from akuma.evidence.capsule import export, replay
from akuma.evidence.store import Store


def benchmark(folder, proof=None):
    root = Path("examples/python")
    good = Path("examples/inclusive.diff")
    cases = {
        "reviewed": good.read_text(),
        "wrong_bound": good.read_text().replace(">= 500", ">= 499"),
        "skip_test": "--- a/test_pricing.py\n+++ b/test_pricing.py\n+pytest.skip()\n",
        "edit_config": "--- a/pytest.ini\n+++ b/pytest.ini\n+addopts = -k other\n",
    }
    data = {
        "python": platform.python_version(),
        "system": platform.system(),
        "runs": [],
    }
    for name, patch in cases.items():
        candidate = folder / (name + ".diff")
        candidate.write_text(patch)
        run = run_project(root, True, mode="repair", candidate=candidate)
        stages = [e for e in run.events if "exit_code" in e]
        row = {
            "case": name,
            "verdict": run.verdict,
            "reproduction": run.diagnosis.get("result"),
            "exit_codes": [e["exit_code"] for e in stages],
            "duration_ms": run.events[-1]["duration_ms"],
        }
        data["runs"].append(row)
        if run.verdict != ("VERIFIED" if name == "reviewed" else "REJECTED"):
            raise RuntimeError(row)
        if name == "reviewed":
            data.update(
                commit=run.commit, run_id=run.run_id, environment=run.environment
            )
            archive = folder / "proof.zip"
            start = time.monotonic()
            export(run.run_id, archive)
            fresh = replay(archive, root, True)
            data["export_replay_ms"] = round(1000 * (time.monotonic() - start))
            data["replay"] = fresh.verdict
            if Store().get(fresh.run_id).verdict != "VERIFIED":
                raise RuntimeError("replay failed")
    if proof is not None:
        # Use the original run and exclusive creation after every control passes.
        export(data["run_id"], proof)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--proof",
        type=Path,
        help="Write a new replay capsule for the bundled shipping fixture.",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AKUMA_HOME"] = str(Path(tmp) / "runs")
        print(json.dumps(benchmark(Path(tmp), args.proof), indent=2))
