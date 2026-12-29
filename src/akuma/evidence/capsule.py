"""Portable failure evidence. No extraction, command deserialization or source checkout."""

import json
import re
import tempfile
from pathlib import Path
from typing import Literal
from zipfile import ZIP_STORED, ZipFile

from pydantic import BaseModel, ConfigDict

from akuma.core.models import Run, digest
from akuma.core.service import config, run_project
from akuma.debugging.reproduce import classify, environment, localize, outcomes, pinned
from akuma.evidence.store import Store
from akuma.intelligence.scan import baseline, inventory
from akuma.verification.oracle import evaluate, freeze


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal[1]
    hashes: dict[str, str]


class ReplayBlocked(Exception):
    pass


def validate(run):
    if (
        run.schema_version != 1
        or run.version != Run.model_fields["version"].default
        or not run.commit
        or run.runner not in ("docker", "trusted-local")
        or (run.runner == "trusted-local" and run.dirty is not False)
        or (
            run.runner == "docker"
            and (
                run.mode != "repair"
                or run.environment.get("source") != "manifest"
                or run.environment.get("probe_count") not in (3, 6, 9)
            )
        )
        or (
            run.runner == "trusted-local" and run.environment.get("probe_count", 3) != 3
        )
        or not run.finished_at
        or classify(run.cases, run.reproduction) != "REPRODUCED"
    ):
        raise ValueError("requires a pinned reproduced failure")
    repair = run.mode == "repair"
    if repair:
        if (
            run.status != "PASSED"
            or run.verdict != "VERIFIED"
            or not run.candidate_diff
            or evaluate(
                run.cases,
                run.reproduction,
                run.regression,
                run.challenger,
                run.environment.get("probe_count", 3),
            )
            != "VERIFIED"
        ):
            raise ValueError
    elif run.status != "FAILED" or run.candidate_diff or run.verdict:
        raise ValueError
    records = [e for e in run.events if "exit_code" in e]
    expected = [("EXECUTE", 1), ("REPRODUCE", 1)] + (
        [("VERIFY", 0), ("CHALLENGE", 0)] if repair else []
    )
    observed = [(e["stage"], e["exit_code"]) for e in records]
    if run.runner == "docker":
        if observed[:2] != expected[:2] or observed[-2:] != expected[-2:]:
            raise ValueError
        middle = observed[2:-2]
        attempts = 1
        while middle:
            attempts += 1
            if middle[:1] == [("VERIFY", 1)]:
                middle = middle[1:]
            elif middle[:2] == [("VERIFY", 0), ("CHALLENGE", 1)]:
                middle = middle[2:]
            else:
                raise ValueError
        if attempts > run.budget.max_attempts:
            raise ValueError
    elif observed != expected:
        raise ValueError
    if any(e["timeout"] or e["adapter"] != "pytest" for e in records):
        raise ValueError


def members(run):
    names = {"inventory.json", "results.json"}
    if run.mode == "repair":
        names.update({"oracle.json", "verification.json"})
    if {a["path"] for a in run.artifacts} != names or len(run.artifacts) != len(names):
        raise ValueError
    return names


def stored_evidence(run_id):
    store = Store()
    run = store.get(run_id)
    validate(run)
    contents = {
        name: (store.home / run_id / name).read_bytes() for name in members(run)
    }
    check_artifacts(run, contents)
    return run, contents


def export(run_id, out):
    run, contents = stored_evidence(run_id)
    contents["run.json"] = run.model_dump_json().encode()
    contents["README.txt"] = (
        b"Use akuma capsule replay ARCHIVE --repo PATH --docker --spec EXTERNAL.json"
        if run.runner == "docker"
        else b"Use akuma capsule replay ARCHIVE --repo PATH --trusted-local only on trusted code at the recorded revision."
    )
    if run.candidate_diff:
        contents["candidate.diff"] = run.candidate_diff.encode()
    manifest = Manifest(
        schema_version=1, hashes={k: digest(v) for k, v in contents.items()}
    )
    contents["manifest.json"] = manifest.model_dump_json().encode()
    if sum(map(len, contents.values())) > 8000000 or any(
        len(data) > 2000000 for data in contents.values()
    ):
        raise ValueError
    with ZipFile(out, "x", compression=ZIP_STORED) as z:
        for k, v in contents.items():
            z.writestr(k, v)


def _load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8100000:
        raise ValueError
    with ZipFile(path) as z:
        infos = z.infolist()
        if len(infos) > 8 or len(set(z.namelist())) != len(infos):
            raise ValueError
        allowed = {
            "manifest.json",
            "run.json",
            "README.txt",
            "inventory.json",
            "results.json",
            "candidate.diff",
            "oracle.json",
            "verification.json",
        }
        for info in infos:
            if (
                info.filename not in allowed
                or info.orig_filename != info.filename
                or info.file_size > 2000000
                or info.compress_type != ZIP_STORED
                or info.flag_bits & 1
                or (info.external_attr >> 16) & 0o170000 not in (0, 0o100000)
            ):
                raise ValueError
        manifest = Manifest.model_validate_json(z.read("manifest.json"))
        contents = {
            i.filename: z.read(i) for i in infos if i.filename != "manifest.json"
        }
    if manifest.hashes != {k: digest(v) for k, v in contents.items()}:
        raise ValueError
    run = Run.model_validate_json(contents["run.json"])
    validate(run)
    names = members(run) | {"run.json", "README.txt"}
    if run.candidate_diff:
        names.add("candidate.diff")
        if contents["candidate.diff"] != run.candidate_diff.encode():
            raise ValueError
    if names != set(contents):
        raise ValueError
    hashes, probe = check_artifacts(run, contents)
    return run, hashes, probe


def load(path):
    run, hashes, _ = _load(path)
    return run, hashes


def check_artifacts(run, contents):
    """Cross-check independently recorded facts before trusting a verdict."""
    for a in run.artifacts:
        data = contents[a["path"]]
        if digest(data) != a["sha256"] or len(data) != a["size"]:
            raise ValueError
    if json.loads(contents["results.json"]) != [c.model_dump() for c in run.cases]:
        raise ValueError
    if run.candidate_diff:
        if json.loads(contents["verification.json"]) != dict(
            diff=run.candidate_diff,
            verdict=run.verdict,
            regression=[c.model_dump() for c in run.regression],
            challenger=[c.model_dump() for c in run.challenger],
        ):
            raise ValueError
    hashes = json.loads(contents["inventory.json"])
    if (
        not isinstance(hashes, dict)
        or not hashes
        or any(
            not isinstance(v, str) or not re.fullmatch("[a-f0-9]{64}", v)
            for pair in hashes.items()
            for v in pair
        )
    ):
        raise ValueError("invalid inventory")
    probe = None
    if run.mode == "repair":
        oracle = json.loads(contents["oracle.json"])
        if not isinstance(oracle, dict):
            raise ValueError("invalid oracle")
        probe = oracle.get("probe_hash")
        if (
            not isinstance(probe, str)
            or not re.fullmatch("[a-f0-9]{64}", probe)
            or oracle
            != {
                "commit": run.commit,
                "environment": run.environment,
                "files": hashes,
                "baseline": [c.model_dump() for c in run.cases],
                "probe_hash": probe,
            }
        ):
            raise ValueError("oracle differs from run")
    return hashes, probe


def replay(path, repo, trusted_local=False, docker=False, spec=None):
    expected, hashes, probe = _load(path)
    root = repo.resolve(strict=True)
    if docker and not trusted_local and spec and expected.runner == "docker":
        from akuma.repair.isolated import image_id, read_spec

        frozen = read_spec(spec, inventory(root)["files"])
        if (
            frozen.revision != expected.commit
            or digest(frozen.model_dump_json().encode())
            != expected.environment["spec_sha256"]
            or image_id() != expected.environment["image"]
            or config(root) != expected.budget
        ):
            raise ReplayBlocked("snapshot, oracle, budget or image mismatch")
    elif not trusted_local or docker or spec or expected.runner != "trusted-local":
        raise ReplayBlocked("explicit matching runner required")
    elif (
        baseline(root) != (expected.commit, False)
        or environment() != expected.environment
        or config(root) != expected.budget
    ):
        raise ReplayBlocked("revision, budget or environment mismatch")
    index = inventory(root)
    if (
        index["plan"] != ["pytest"]
        or {digest(k.encode()): v["sha256"] for k, v in index["files"].items()}
        != hashes
        or (not docker and not pinned(root, expected.commit, index["files"]))
    ):
        raise ReplayBlocked("source mismatch")
    if expected.mode == "repair":
        locations = localize(root, index["files"], expected.cases)
        if docker:
            from akuma.repair.isolated import freeze_external

            contract = freeze_external(root, frozen, locations)
        else:
            contract = freeze(root, index["files"], locations)
        if not contract or digest(contract.probes()) != probe:
            raise ReplayBlocked("challenger contract differs from recorded oracle")
    with tempfile.TemporaryDirectory() as tmp:
        patch = None
        if expected.candidate_diff:
            patch = Path(tmp) / "input.diff"
            patch.write_bytes(expected.candidate_diff.encode())
        fresh = run_project(
            root,
            trusted_local,
            docker=docker,
            spec=spec,
            mode=expected.mode,
            reproduce=True,
            candidate=patch,
        )
    if (
        fresh.environment != expected.environment
        or fresh.candidate_diff != expected.candidate_diff
        or fresh.commit != expected.commit
        or fresh.status != expected.status
        or fresh.verdict != expected.verdict
        or any(
            outcomes(getattr(expected, k)) != outcomes(getattr(fresh, k))
            for k in ("cases", "reproduction", "regression", "challenger")
        )
    ):
        raise ReplayBlocked("recorded outcome did not reproduce")
    return fresh
