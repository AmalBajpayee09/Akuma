"""Explicit single-request checks against a developer's loopback test app."""

import asyncio
import json
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from akuma.lab.ghost import target


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    feature: Literal["api"]
    expected: int = Field(ge=200, le=599)
    observed: int = Field(ge=200, le=599)
    json_matches: bool | None
    verdict: Literal["PASS", "FAIL"]

    def passed(self):
        return self.observed == self.expected and self.json_matches is not False


def canonical(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate JSON keys")
        return dict(pairs)

    return json.dumps(
        json.loads(raw, object_pairs_hook=unique), sort_keys=True, allow_nan=False
    )


async def probe(port, path, status, expected_json):
    origin = target(port)
    if (
        not origin
        or not re.fullmatch(r"/[A-Za-z0-9_/-]{0,199}", path)
        or "//" in path
        or not 200 <= status <= 599
    ):
        raise ValueError("invalid endpoint")
    expected = None
    if expected_json is not None:
        if len(expected_json) > 8192:
            raise ValueError("oversized expectation")
        expected = canonical(expected_json)
    matches = None
    async with (
        asyncio.timeout(5),
        httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=3,
            headers={"Accept-Encoding": "identity"},
        ) as client,
        client.stream("GET", origin + path[1:]) as response,
    ):
        if expected is not None:
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("encoded response")
            body = bytearray()
            async for block in response.aiter_raw(8192):
                if len(body) + len(block) > 65536:
                    raise ValueError("oversized response")
                body.extend(block)
            try:
                matches = canonical(body.decode("utf-8")) == expected
            except (ValueError, RecursionError):
                matches = False
        code = response.status_code
    return Observation(
        feature="api",
        expected=status,
        observed=code,
        json_matches=matches,
        verdict="PASS" if code == status and matches is not False else "FAIL",
    )
