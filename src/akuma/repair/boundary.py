"""Accept a single canonical comparison edit. Never interpret external diff paths."""

import difflib
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operator: Literal[">=", ">", "<=", "<", "=="]


def candidate(contract, operator):
    lines = contract.original.decode().splitlines(keepends=True)
    changed = lines.copy()
    i = contract.line - 1
    changed[i] = lines[i].replace(" > ", f" {operator} ")
    patch = "".join(
        difflib.unified_diff(
            lines, changed, "a/" + contract.path, "b/" + contract.path, n=0
        )
    )
    return patch, "".join(changed).encode()


def approved(contract, patch):
    expected, updated = candidate(contract, ">=")
    if not patch or patch != expected:
        return None
    return updated


def propose(chat, contract, timeout):
    choice = chat.complete(
        {
            "messages": [
                dict(
                    role="system",
                    content='Return JSON with one field "operator". Choose the Python comparison implementing the lower bound.',
                ),
                dict(
                    role="user",
                    content=f"Current predicate x > {contract.threshold}. True from {contract.threshold} inclusive.",
                ),
            ]
        },
        timeout,
        Choice,
    )
    return candidate(contract, choice.operator)[0]
