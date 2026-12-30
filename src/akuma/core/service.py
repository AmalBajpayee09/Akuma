import base64
import http.client
import json
import platform
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path

from akuma.core.models import Budget, Run, digest, now
from akuma.debugging.reproduce import classify, environment, localize, pinned
from akuma.evidence.store import Store
from akuma.intelligence.scan import baseline, inventory
from akuma.intelligence.selection import affected
from akuma.providers.http import Chat
from akuma.repair import isolated
from akuma.repair.boundary import approved, propose
from akuma.runtime.runner import command, execute, read_result
from akuma.testing.adapters import clean, parse_pytest, parse_tap
from akuma.verification.oracle import PROBE, evaluate, freeze, unchanged


class Blocked(Exception):
    pass


def config(root):
    path = root / "akuma.json"
    if path.is_symlink():
        raise ValueError("config symlink")
    if not path.exists():
        return Budget()
    if not path.is_file() or path.stat().st_size > 4096:
        raise ValueError("config size")
    return Budget.model_validate_json(path.read_bytes())


def snapshot(root, dest, files):
    for path, info in files.items():
        src = root / path
        if src.is_symlink() or not src.resolve().is_relative_to(root):
            raise Blocked("unsafe input")
        data = src.read_bytes()
        if digest(data) != info["sha256"]:
            raise Blocked("source changed")
        target = dest / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)
        target.chmod(0o644)


def run_project(
    repo: Path,
    trusted_local=False,
    docker=False,
    suite="all",
    mode="analyze",
    goal="",
    reproduce=False,
    candidate: Path | None = None,
    provider=None,
    model=None,
    base=None,
    spec: Path | None = None,
    _id=None,
    _cancel=None,
    _image=None,
    _targets=None,
):
    started = time.monotonic()
    root = repo.resolve(strict=True)
    if _image is not None:
        import re

        if not docker or not re.fullmatch(r"sha256:[a-f0-9]{64}", _image):
            raise ValueError("invalid Docker image identity")
    if trusted_local and docker:
        raise ValueError("conflicting runners")
    if suite not in ("unit", "api", "browser", "all") or mode not in (
        "analyze",
        "repair",
    ):
        raise ValueError("unsupported suite or mode")
    if mode == "repair":
        reproduce = True
    elif candidate or provider or model:
        raise ValueError("repair only")
    if reproduce and suite != "all":
        raise ValueError("full suite required")
    if spec and (
        not docker
        or mode != "repair"
        or (not candidate and (provider not in ("ollama", "openai") or not model))
    ):
        raise ValueError(
            "isolated specification requires Docker and a provider or reviewed patch"
        )
    budget = config(root)
    runner = "trusted-local" if trusted_local else "docker" if docker else "none"
    settings = [
        budget.model_dump(),
        runner,
        suite,
        mode,
        goal,
        reproduce,
        provider,
        model,
        base,
    ]
    run = Run(
        repo_id=digest(str(root).encode()),
        budget=budget,
        runner=runner,
        mode=mode,
        config_hash=digest(json.dumps(settings).encode()),
    )
    if _id is not None:
        from uuid import UUID

        if not isinstance(_id, UUID):
            raise ValueError("invalid job")
        run.run_id = _id.hex
    store = Store()
    save = lambda stage, **kw: store.save(run, stage, **kw)
    try:
        save("DISCOVER")
        if _cancel and _cancel.is_set():
            raise KeyboardInterrupt
        index = inventory(root)
        save(
            "BASELINE",
            platform=platform.system(),
            python=platform.python_version(),
            seed=0,
        )
        run.environment = environment() if trusted_local else {}
        if _image:
            run.environment = {"image": _image}
        external = None
        if spec:
            external = isolated.read_spec(spec, index["files"])
            run.commit = external.revision
            run.config_hash = digest(
                (run.config_hash + external.model_dump_json()).encode()
            )
            run.environment = {
                "image": isolated.image_id(),
                "seed": 0,
                "source": "manifest",
                "spec_sha256": digest(external.model_dump_json().encode()),
                "probe_count": 3 * (1 + len(external.additional)),
            }
        if trusted_local:
            run.commit, run.dirty = baseline(root)

        def original():
            if external:
                return (
                    external.matches(inventory(root)["files"])
                    and isolated.image_id() == run.environment["image"]
                )
            return (
                baseline(root) == (run.commit, False)
                and pinned(root, run.commit, index["files"])
                and environment() == run.environment
            )

        store.artifact(
            run,
            "inventory.json",
            {digest(k.encode()): v["sha256"] for k, v in index["files"].items()},
        )
        selected = []
        if suite in {"api", "browser"}:
            if "pytest" not in index["plan"]:
                raise Blocked("requires marked pytest suite")
            index["plan"] = ["pytest"]
        filters = {
            "unit": ["-m", "not api and not browser"],
            "api": ["-m", "api"],
            "browser": ["-m", "browser"],
            "all": [],
        }[suite]
        if _targets:
            from akuma.intelligence.graph import safe_target, test_path

            if (
                not _image
                or reproduce
                or base
                or suite != "all"
                or index["plan"] != ["pytest"]
                or not all(
                    t in index["files"] and safe_target(t) and test_path(t)
                    for t in _targets
                )
            ):
                raise Blocked("invalid targeted analysis")
            selected = list(_targets)
            run.config_hash = digest(json.dumps([run.config_hash, selected]).encode())
        if base:
            if not trusted_local or reproduce or suite != "all":
                raise Blocked("selection requires trusted analysis")
            if run.dirty is False:
                selected = affected(root, base, index)
        save(
            "PLAN",
            adapters=index["plan"],
            commit=run.commit,
            dirty=run.dirty,
            selection=selected or "full",
            suite=suite,
        )
        if mode == "repair" and (
            not budget.max_attempts
            or not (candidate or (provider and model))
            or (candidate and (provider or model))
        ):
            raise Blocked(
                "requires one reviewed candidate or configured provider and an attempt budget"
            )
        if not index["plan"]:
            raise Blocked("no supported test suite")
        if not trusted_local and not docker:
            raise Blocked("choose --docker or explicitly --trusted-local")
        if docker and not shutil.which("docker"):
            raise Blocked("Docker unavailable")
        if reproduce and external and index["plan"] != ["pytest"]:
            raise Blocked("requires pytest snapshot")
        if (
            reproduce
            and not external
            and (
                not trusted_local
                or index["plan"] != ["pytest"]
                or run.dirty is not False
                or not pinned(root, run.commit, index["files"])
            )
        ):
            raise Blocked(
                "requires a clean, fully indexed and tracked trusted pytest fixture"
            )

        def check(
            adapter, stage, contract=None, updated=None, challenge=False, attempt=1
        ):
            with tempfile.TemporaryDirectory() as tmp:
                scratch = Path(tmp).resolve(strict=True) / "project"
                scratch.mkdir()
                snapshot(root, scratch, index["files"])
                if contract:
                    changes = updated if external else {contract.path: updated}
                    for path, data in changes.items():
                        (scratch / path).write_bytes(data)
                    if challenge:
                        (scratch / PROBE).write_bytes(contract.probes())
                    if not unchanged(scratch, contract, updated, challenge):
                        raise Blocked("oracle mismatch")
                argv = command(adapter, docker, scratch)
                if external or _image:
                    argv[argv.index("akuma-runner:local")] = run.environment["image"]
                if adapter == "pytest":
                    argv.extend(filters + selected)
                timeout = min(
                    budget.command_timeout_seconds,
                    budget.run_timeout_seconds - (time.monotonic() - started),
                )
                if timeout <= 0:
                    raise Blocked("run budget exhausted")
                if _cancel and _cancel.is_set():
                    raise KeyboardInterrupt
                meta, out = execute(
                    argv, scratch, timeout, *([_cancel] if _cancel else [])
                )
                if _cancel and _cancel.is_set():
                    raise KeyboardInterrupt
                save(
                    stage,
                    adapter=adapter,
                    attempt=attempt,
                    argv=[
                        "python",
                        "-B",
                        "-c",
                        "<pytest recorder>",
                        *filters,
                        *selected,
                    ]
                    if adapter == "pytest"
                    else argv[-4:],
                    **meta,
                )
                if meta["timeout"]:
                    raise Blocked("timeout")
                if meta["exit_code"] not in (0, 1):
                    raise Blocked("environment or collection error")
                if docker and adapter == "pytest":
                    payload = json.loads(out.rsplit("AKUMA_RESULT=", 1)[-1])
                    if not isinstance(payload, list) or len(payload) != 2:
                        raise Blocked("invalid container output")
                    for name, item in zip(
                        (".cases.json", ".result.xml"), payload, strict=True
                    ):
                        (scratch / name).write_bytes(
                            base64.b64decode(item, validate=True)
                        )
                cases = (
                    parse_pytest(
                        read_result(scratch, ".cases.json"),
                        read_result(scratch, ".result.xml"),
                    )
                    if adapter == "pytest"
                    else parse_tap(out)
                )
                if not cases or len(set(c.id for c in cases)) != len(cases):
                    raise Blocked("missing or duplicate cases")

                has_failure = any(c.status in ("fail", "error") for c in cases)
                if bool(meta["exit_code"]) != has_failure:
                    raise Blocked("inconsistent test evidence")
                if not any(c.status in ("pass", "fail", "error") for c in cases):
                    raise Blocked("no executed checks")
                if contract and not unchanged(scratch, contract, updated, challenge):
                    raise Blocked("protected files changed")
                return cases

        for adapter in index["plan"]:
            run.cases.extend(check(adapter, "EXECUTE"))
        failed = any(c.status in ("fail", "error") for c in run.cases)
        save(
            "TRIAGE",
            counts=dict(Counter(c.status for c in run.cases)),
            failures=[
                dict(
                    id=c.id,
                    classification="ENVIRONMENT" if c.status == "error" else "UNKNOWN",
                    location=c.location,
                )
                for c in run.cases
                if c.status in ("fail", "error")
            ],
        )
        run.status = "FAILED" if failed else "PASSED"
        if reproduce:
            run.reproduction = check("pytest", "REPRODUCE")
            result = classify(run.cases, run.reproduction)
            run.diagnosis = dict(
                result=result,
                locations=localize(root, index["files"], run.cases),
                selection="full regression",
            )
            save("DIAGNOSE", **run.diagnosis)
            if not original():
                raise Blocked("source changed during reproduction")
            if result != "REPRODUCED":
                run.status = "INCONCLUSIVE"
                run.reason = result
            elif mode == "repair":
                contract = (
                    isolated.freeze_external(root, external, run.diagnosis["locations"])
                    if external
                    else freeze(root, index["files"], run.diagnosis["locations"])
                )
                if not contract:
                    run.verdict = "NEEDS_REVIEW"
                    raise Blocked("no unambiguous supported contract")
                store.artifact(
                    run,
                    "oracle.json",
                    dict(
                        commit=run.commit,
                        environment=run.environment,
                        files={digest(k.encode()): v for k, v in contract.frozen},
                        baseline=[c.model_dump() for c in run.cases],
                        probe_hash=digest(contract.probes()),
                    ),
                )
                if external:
                    patch = None
                    if candidate:
                        if (
                            candidate.is_symlink()
                            or not candidate.is_file()
                            or candidate.stat().st_size > 8192
                        ):
                            raise Blocked("invalid reviewed diff")
                        patch = candidate.read_bytes().decode()
                        provider = "reviewed"
                    elif not budget.max_steps or clean(model) != model:
                        raise Blocked("invalid provider budget or model")
                    run.provider, run.model = provider, model

                    def remaining():
                        seconds = min(
                            budget.command_timeout_seconds,
                            budget.run_timeout_seconds - (time.monotonic() - started),
                        )
                        if seconds <= 0:
                            raise Blocked("run budget exhausted")
                        return seconds

                    run.verdict = isolated.attempt(
                        contract,
                        run,
                        None if candidate else Chat(provider, model),
                        check,
                        save,
                        remaining,
                        patch,
                    )
                    if not original():
                        raise Blocked("snapshot changed")
                    store.get(run.run_id)
                    if run.verdict == "VERIFIED":
                        run.status = "PASSED"
                        run.diagnosis["classification"] = "PRODUCT_DEFECT"
                    elif run.verdict == "REJECTED":
                        run.reason = "no candidate passed the frozen oracle"
                    else:
                        run.status = "INCONCLUSIVE"
                        run.reason = "unsupported expression or uncertain test oracle"
                else:
                    updated = None
                    if candidate:
                        if (
                            candidate.is_symlink()
                            or not candidate.is_file()
                            or candidate.stat().st_size > 8192
                        ):
                            raise Blocked("invalid patch input")
                        patch = candidate.read_text(encoding="utf8")
                        updated = approved(contract, patch)
                        save(
                            "PROPOSE",
                            source="reviewed input",
                            sha256=digest(patch.encode()),
                            accepted=updated is not None,
                        )
                    else:
                        if not budget.max_steps or clean(model) != model:
                            raise Blocked("invalid provider budget or model")
                        chat = Chat(provider, model)
                        run.provider, run.model = provider, model
                        for attempt in range(
                            1, min(budget.max_steps, budget.max_attempts) + 1
                        ):
                            remaining = budget.run_timeout_seconds - (
                                time.monotonic() - started
                            )
                            if remaining <= 0:
                                raise Blocked("run budget exhausted")
                            patch = propose(
                                chat,
                                contract,
                                min(budget.command_timeout_seconds, remaining),
                            )
                            updated = approved(contract, patch)
                            save(
                                "PROPOSE",
                                attempt=attempt,
                                source=provider,
                                usage=chat.usage,
                                accepted=updated is not None,
                            )
                            if updated:
                                break
                    if not updated:
                        run.verdict = "REJECTED"
                        run.reason = "diff outside allowed single comparison edit"
                    else:
                        run.candidate_diff = patch
                        run.regression = check("pytest", "VERIFY", contract, updated)
                        run.challenger = check(
                            "pytest", "CHALLENGE", contract, updated, True
                        )
                        if (
                            baseline(root) != (run.commit, False)
                            or not pinned(root, run.commit, index["files"])
                            or environment() != run.environment
                        ):
                            raise Blocked("baseline changed")
                        store.get(run.run_id)
                        run.verdict = evaluate(
                            run.cases, run.reproduction, run.regression, run.challenger
                        )
                        if run.verdict == "VERIFIED":
                            run.diagnosis["classification"] = "PRODUCT_DEFECT"
                            run.status = "PASSED"
                        elif run.verdict == "INCONCLUSIVE":
                            run.status = "INCONCLUSIVE"
                        else:
                            run.reason = "regression or challenger mismatch"
                save(
                    "VERDICT",
                    verdict=run.verdict,
                    provenance="external frozen examples"
                    if external
                    else "function docstring, integer probes N-1, N, N+1",
                )
    except KeyboardInterrupt:
        run.status = "CANCELLED"
    except Blocked as exc:
        run.status = "BLOCKED"
        run.reason = str(exc)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        SyntaxError,
        IndexError,
        http.client.HTTPException,
    ):
        run.status = "INCONCLUSIVE"
        run.reason = "unavailable input, runtime or invalid reporter data"
    if mode == "repair":
        if run.status == "CANCELLED":
            run.verdict = "CANCELLED"
        elif (
            run.status in ("BLOCKED", "INCONCLUSIVE") and run.verdict != "NEEDS_REVIEW"
        ):
            run.verdict = "INCONCLUSIVE"
        store.artifact(
            run,
            "verification.json",
            dict(
                verdict=run.verdict,
                regression=[c.model_dump() for c in run.regression],
                challenger=[c.model_dump() for c in run.challenger],
                diff=run.candidate_diff,
            ),
        )
    store.artifact(run, "results.json", [c.model_dump() for c in run.cases])
    save("EVIDENCE", artifacts=run.artifacts)
    run.finished_at = now()
    save(
        "REPORT",
        status=run.status,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    return run
