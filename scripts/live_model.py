"""Smoke-check actual Ollama inference on the bundled, reviewed fixture."""

import json
from pathlib import Path

from akuma import run_project

if __name__ == "__main__":
    r = run_project(
        Path("examples/python"),
        trusted_local=True,
        mode="repair",
        provider="ollama",
        model="qwen2.5-coder:1.5b",
    )
    events = [e for e in r.events if e["stage"] == "PROPOSE"]
    print(
        json.dumps(
            dict(
                status=r.status,
                reason=r.reason,
                model=r.model,
                events=events,
                verdict=r.verdict,
                exits=[e["exit_code"] for e in r.events if "exit_code" in e],
            )
        )
    )
    assert r.verdict == "VERIFIED" and events[-1]["usage"]["eval_count"] > 0
