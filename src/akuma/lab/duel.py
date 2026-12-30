# ruff: noqa: B008 -- Typer command declarations.
"""Compare complete Python source files or same-base PRs on frozen tests."""

from pathlib import Path
from typing import Literal

import typer
from pydantic import BaseModel, ConfigDict, Field

from akuma.interfaces.github import Problem
from akuma.lab import battle, engine, english, judge, poly


class Bundle(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["akuma-source-1"]
    path: str = Field(min_length=4, max_length=240)
    requirement: str = Field(min_length=1, max_length=40000)
    candidates: list[str] = Field(min_length=2, max_length=8)


def source(base, path, text):
    if (
        path not in base
        or not path.endswith(".py")
        or poly.locked(path)
        or path == engine.PROBE
    ):
        raise Problem(
            "Select an existing Python source file. Tests and configuration are frozen."
        )
    raw = text.replace("\r\n", "\n").encode()
    if not raw.strip() or len(raw) > 128000 or b"\0" in raw:
        raise Problem("Provide a nonempty UTF-8 Python file up to 128 KB.")
    return {**base, path: raw}


def compare(base, heads, requirement):
    if not 2 <= len(heads) <= 8:
        raise Problem("Choose two to eight candidates.")
    rule = (
        engine.Rule.model_validate_json(requirement)
        if requirement.lstrip().startswith("{")
        else english.resolve(base, requirement)[0]
    )
    _, points = rule.generate(base)
    rows = []
    snapshots = {}
    for i, head in enumerate(heads):
        label = chr(65 + i)
        changes = judge.changes(base, head)
        ignored = [p for p in changes if poly.locked(p)]
        paths = [p for p in changes if p not in ignored]
        if not paths or any(
            p not in base or p not in head or not p.endswith(".py") or p == engine.PROBE
            for p in paths
        ):
            raise Problem(
                "Each candidate must change existing source. New, removed or renamed modules are unsupported."
            )
        snapshots[label] = {**base, **{k: head[k] for k in paths}}
        rows.append(
            {
                "label": label,
                "score": None,
                "source_files": paths,
                "ignored_test_changes": ignored,
            }
        )
    result = battle.evaluate(base, snapshots, rows, rule, 2, points)
    result["feature"] = "source-duel"
    result["target"] = rule.target
    return result


def evaluate_bundle(base, bundle):
    return compare(
        base,
        [source(base, bundle.path, text) for text in bundle.candidates],
        bundle.requirement,
    )


def pull_requests(urls, requirement, include=(), alternative=None, allow_token=False):
    if (len(urls), alternative is not None) not in {(2, False), (1, True)}:
        raise Problem("Use two PR URLs or one PR URL and one full source file.")
    if len({u.rstrip("/") for u in urls}) != len(urls):
        raise Problem("Choose distinct PRs.")
    heads = []
    refs = []
    for url in urls:
        original, head, ref = judge.remote(url, include, allow_token=allow_token)
        if not refs:
            base = original
        elif (
            ref["base_sha"] != refs[0]["base_sha"]
            or base != original
            or url.split("/pull/")[0].lower() != urls[0].split("/pull/")[0].lower()
        ):
            raise Problem(
                "PRs must share the repository, base commit and indexed files."
            )
        heads.append(head)
        refs.append(ref)
    if alternative is not None:
        heads.append(source(base, *alternative))
    result = compare(base, heads, requirement)
    result["pull_requests"] = refs
    return result


def duel(
    bundle: Path | None = typer.Argument(None),
    base: Path | None = None,
    pr: list[str] = typer.Option(None),
    alternative: Path | None = None,
    source_path: str = "",
    requirement: str = "",
    include: list[str] = typer.Option(None),
    out: Path | None = None,
):
    """Test a source bundle with --base, two --pr URLs, or one PR and --alternative."""
    from akuma.lab.cli import emit

    def run():
        if bundle and base and not (pr or alternative or source_path or requirement):
            if bundle.stat().st_size > 300000:
                raise Problem("Bundle exceeds 300 KB.")
            data = Bundle.model_validate_json(bundle.read_bytes())
            return evaluate_bundle(engine.read(base, include or ()), data)
        if (
            not pr
            or bundle
            or base
            or not requirement
            or bool(source_path) != bool(alternative)
        ):
            raise Problem(
                "Choose a bundle and --base, or PRs with --requirement. See akuma duel --help."
            )
        other = None
        if alternative:
            if alternative.stat().st_size > 128000:
                raise Problem("Alternative exceeds 128 KB.")
            other = (source_path, alternative.read_text(encoding="utf8"))
        return pull_requests(pr, requirement, include or (), other, allow_token=True)

    emit(run, out)
