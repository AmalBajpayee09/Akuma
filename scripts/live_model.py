"""Smoke-check actual Ollama inference on the bundled, reviewed fixture."""

import json
import os
import tempfile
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
            {
                "status": r.status,
                "reason": r.reason,
                "model": r.model,
                "events": events,
                "verdict": r.verdict,
                "exits": [e["exit_code"] for e in r.events if "exit_code" in e],
            }
        )
    )
    assert r.verdict == "VERIFIED" and events[-1]["usage"]["eval_count"] > 0

    from akuma.lab import issues

    files = {
        "checkout.py": b"from pricing import double_price\ndef total(price):\n    return double_price(price)\n",
        "pricing.py": b"def double_price(price):\n    return price + 2\n",
        "test_checkout.py": b"from checkout import total\ndef test_zero(): assert total(0)==0\ndef test_other(): assert total(17)==34\n",
    }
    memory_dir = tempfile.TemporaryDirectory()
    os.environ["AKUMA_HOME"] = memory_dir.name
    evidence = issues.describe(
        files,
        "total should return 10 for 5.\ntotal should return 16 for 8.\ntotal should return 6 for 3.",
        model="qwen2.5-coder:1.5b",
        repository="fixture:checkout",
    )
    print(
        "Repository context live inference",
        evidence.get("inference"),
        evidence["attempts"],
        evidence.get("patch"),
        flush=True,
    )
    assert evidence["inference"]["usage"]["eval_count"] > 0
    assert evidence["inference"]["functions"] == [
        "checkout.total",
        "pricing.double_price",
    ]
    assert evidence["verdict"] == "PASS" and evidence["after"]["passed"] == 5
    print("Local AI repair across caller and helper verified 5/5", flush=True)

    # Force a known bad first answer so the retry path runs even when the
    # real model solves the example immediately. Only round two uses Ollama.
    from unittest.mock import patch

    from akuma.providers.http import Chat

    with patch.object(
        Chat, "complete", side_effect=AssertionError("unexpected inference")
    ):
        replay = issues.describe(
            files,
            "total should return 10 for 5.\ntotal should return 16 for 8.\ntotal should return 6 for 3.",
            model="qwen2.5-coder:1.5b",
            repository="fixture:checkout",
        )
    assert replay["memory"]["lookup"] == "candidate" and "inference" not in replay
    assert replay["verdict"] == "PASS" and replay["patch"] == evidence["patch"]
    assert replay["after"]["passed"] == 5
    for phase in ("before", "after"):
        assert (
            len(
                {
                    run["id"]
                    for result in (evidence, replay)
                    for run in result[phase]["runs"]
                }
            )
            == 4
        )
    print(
        "Memory replay 5/5, fresh Docker baseline and verification, zero inference",
        flush=True,
    )

    # Change module names, function names, parameter names and repository checks.
    renamed = {
        "cart.py": b"from amounts import twice\ndef subtotal(cost): return twice(cost)\n",
        "amounts.py": b"def twice(value):\n    return value + 2\n",
        "test_cart.py": b"from cart import subtotal\ndef test_new(): assert subtotal(19)==38\ndef test_free(): assert subtotal(0)==0\ndef test_negative(): assert subtotal(-4)==-8\n",
    }
    with patch.object(
        Chat, "complete", side_effect=AssertionError("unexpected inference")
    ):
        adapted = issues.describe(
            renamed,
            "subtotal should return 10 for 5.\nsubtotal should return 16 for 8.\nsubtotal should return 6 for 3.",
            model="qwen2.5-coder:1.5b",
            repository="fixture:checkout",
        )
    assert adapted["memory"]["lookup"] == "structural" and "inference" not in adapted
    assert adapted["verdict"] == "PASS" and "value * 2" in adapted["patch"]
    assert adapted["after"]["passed"] == adapted["after"]["total"] == 6
    assert adapted["before"]["snapshot"] != evidence["before"]["snapshot"]
    print(
        "Structural replay on renamed caller and helper, 6/6 checks, zero inference",
        flush=True,
    )

    original = Chat.complete
    requests = []

    def inject_failure(self, request, timeout, schema):
        data = json.loads(request["messages"][1]["content"])
        requests.append(data)
        if len(requests) == 1:
            return schema(expression="price - 2")
        assert "price - 2" not in data["choices"]
        assert data["previous_attempts"][0]["failed_examples"] == [1, 2, 3]
        return original(self, request, timeout, schema=schema)

    with patch.object(Chat, "complete", inject_failure):
        retry = issues.describe(
            files,
            "total should return 10 for 5.\ntotal should return 16 for 8.\ntotal should return 6 for 3.",
            model="qwen2.5-coder:1.5b",
        )
    print(
        "Injected first error, live Qwen retry",
        retry["attempts"],
        retry["inference"]["rounds"],
        flush=True,
    )
    assert retry["attempts"] == ["FAIL", "PASS"]
    assert retry["inference"]["rounds"][1]["usage"]["eval_count"] > 0
    assert retry["after"]["passed"] == retry["after"]["total"] == 5
