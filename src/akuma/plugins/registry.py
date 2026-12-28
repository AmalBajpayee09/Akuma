"""Versioned report extensions, registered explicitly by an embedding application."""

import json
import re
from typing import Protocol

from akuma.core.models import Run


class Reporter(Protocol):
    name: str
    api_version: int

    def summarize(self, run: Run) -> dict: ...


class Registry:
    def __init__(self):
        self._reporters = {}

    def register(self, reporter: Reporter):
        if (
            reporter.api_version != 1
            or not re.fullmatch("[a-z][a-z0-9_]{0,39}", reporter.name)
            or reporter.name in self._reporters
            or not callable(reporter.summarize)
        ):
            raise ValueError("unsupported or duplicate reporter")
        self._reporters[reporter.name] = reporter

    def reports(self, run: Run) -> dict:
        values = {
            key: plugin.summarize(run.model_copy(deep=True))
            for key, plugin in self._reporters.items()
        }
        if (
            any(not isinstance(x, dict) for x in values.values())
            or len(json.dumps(values, allow_nan=False)) > 65536
        ):
            raise ValueError("invalid report")
        return values


class Counts:
    api_version = 1
    name = "counts"

    def summarize(self, run):
        from collections import Counter

        return dict(Counter(c.status for c in run.cases))
