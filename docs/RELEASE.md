# Development release checklist

Current version 0.1.0.dev1. No release tag or package publication.

| Gate | Evidence | Status |
| --- | --- | --- |
| A01–A04 | Clean wheel, doctor, scan, real pytest failure and TAP example | Passed locally |
| A05–A09 | Repeated assertion, isolated comparator edit, protected suite, rejection tests and capsule replay | Passed for the documented fixture |
| A10–A12 | Explicit trust gate, filtered evidence, timeout and active cancellation tests | Local policy checks passed. Linux Docker controls passed |
| A13 | tests/test_interfaces.py uses official MCP stdio, HTTP and CLI. scripts/check_dashboard.py compares the browser download to CLI | Passed on Linux |
| A14 | Clean GitHub clone, wheel and sdist build, install, dependency check, test suite and Actions | Linux build, Linux and Windows tests |

## Before release

- MIT approved for the core. Keep LICENSE in the distribution.
- Recheck distribution name and any platform-specific dependencies immediately before publication.
- Limit container support to disposable Linux hosts. Windows Docker Desktop remains untested.
- See [live Ollama and container checks](RUNTIME_VALIDATION.md). The hosted HTTPS adapter passed. External vendor support remains unverified.
- Keep unsupported project shapes and general-purpose browser/API generation out of release claims.
- Obtain explicit authorization before creating a tag or publishing packages.

## Repeat checks

From a fresh clone and an activated build environment run the following.

    python -m pip install build
    python -m build

Install the wheel in a separate environment. On Windows use the equivalent path.

    python -m pip install dist/akuma-0.1.0.dev1-py3-none-any.whl
    python -m pip check
    akuma doctor
    python -m pytest -q
    python scripts/benchmark.py

Use README for the optional headless browser and CLI replay commands. The recorded
benchmark is a synthetic control. Neither it nor a green workflow proves general
repair correctness.

## Distribution review on 29 December 2026

Linux CPython 3.12 x86-64 wheels are locked by hash in requirements-linux-py312.txt.
The lock includes the optional Playwright Python package. Install browser binaries
separately. The Dockerfile pins the base by digest and installs six hash-locked
Python packages. Rebuild and retest after any lock or base change.

    python -m pip install --require-hashes --only-binary=:all: -r requirements-linux-py312.txt
    python -m pip install --no-index dist/*.whl
    python -m pip check

pip-audit found no known advisories on the revised Python locks. See the
[dependency inventory](DEPENDENCIES.md). Strict Twine checks passed for both
archives. Wheel contents matched the package source and license. The source
distribution now includes the fixtures and configuration needed to run the
suite against the wheel. The CI source-distribution job guards against omissions.

Hadolint and runtime assertions are automated controls. An independent security
review of the sandbox and host is still required for hostile workloads. There is
no third-party audit attestation, tenant isolation or public hosting approval.
The Python dependency checks do not cover OS packages, the daemon or model weights.

## Preview scope on 30 December 2026

The [workspace diagnosis](GUARD.md) preview targets trusted, self-contained
projects using a common runner. Show the original failure and the scratch
proposal separately. Do not claim automatic deployment, universal dependency
resolution or enterprise isolation. The PyPI JSON lookup for akuma returned
HTTP 404 during this check. Availability and ownership remain unconfirmed.
Use the Git checkout installation for a preview. Version remains 0.1.0.dev1.
