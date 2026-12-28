# Development release checklist

Current version 0.1.0.dev1. No release tag or package publication.

| Gate | Evidence | Status |
| --- | --- | --- |
| A01–A04 | Clean wheel, doctor, scan, real pytest failure and TAP example | Passed locally |
| A05–A09 | Repeated assertion, isolated comparator edit, protected suite, rejection tests and capsule replay | Passed for the documented fixture |
| A10–A12 | Explicit trust gate, filtered evidence, timeout and active cancellation tests | Local policy checks passed. Docker runtime untested |
| A13 | tests/test_interfaces.py uses official MCP stdio, HTTP and CLI. scripts/check_dashboard.py compares the browser download to CLI | Passed on Linux |
| A14 | Clean GitHub clone, wheel and sdist build, install, dependency check, test suite and Actions | Linux only |

## Before release

- Obtain owner approval for the core license. No license grant is implied by a public repository.
- Complete transitive license and dependency review, verify distribution name availability and review the release artifacts.
- Validate Docker resource limits and Windows behavior on real hosts, or exclude them from supported targets.
- Verify a real configured provider before advertising model-driven repairs. Local fixture evidence uses a reviewed diff.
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
