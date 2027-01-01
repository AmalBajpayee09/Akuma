# Does selecting fewer tests hide a regression?

On two controlled examples, both reduced suites caught their intended failure
on all four repetitions. Each suite was green on the original and restored
versions. The controls exercise two specific bugs. They cannot establish a
general detection rate or speedup.

## Reproduce locally

From a reviewed AKUMA checkout with the project installed and Node.js on PATH:

```sh
python scripts/bench_impact.py --repeats 4
python scripts/benchmark.py
```

The first command has no repository or shell-command input. It uses the
digest-checked Python package example and an embedded JavaScript fixture.
Each execution receives fresh copies in a temporary directory. Full and
selected runs alternate order. Their snapshots are identical within each
phase. JSON includes file lists, snapshot hashes, case identities, failure
identities and durations. A mismatch, timeout, unexpected exit, missing case
or failure to reduce scope stops the benchmark with a nonzero exit.

The second command independently checks AKUMA's repair and replay workflow.
It verified the reviewed inclusive shipping boundary and replayed it
successfully. It rejected the wrong threshold, an attempted test skip and
a test configuration edit. All four runs reproduced the original failure.
Run both scripts only from a trusted checkout. They use local runtimes.

## First measured run

Linux, Python 3.12.16, pytest 9.2.0, Node.js 24.24.0, M3 base 0cf48bb.
Median subprocess duration in milliseconds over four repetitions per cell.
These timings include process startup and exclude planning and file staging.
The shared host can introduce noise. [Raw timings and case identities](impact-samples.json).

| Example | Phase | Full | Selected | Selected files | Observed failure in both |
| --- | --- | ---: | ---: | ---: | --- |
| Python package graph | Original | 533 | 565 | 2/3 | None |
| Python package graph | Broken | 565 | 549 | 2/3 | test_total |
| Python package graph | Restored | 505.5 | 504 | 2/3 | None |
| JavaScript imports | Original | 166 | 132.5 | 1/2 | None |
| JavaScript imports | Broken | 149.5 | 182 | 1/2 | threshold |
| JavaScript imports | Restored | 173 | 164.5 | 1/2 | None |

The Python control changes the tax divisor from 10 to 20. The package graph
follows the dependency through cart to shop and keeps both shop tests.
The JavaScript control changes the free-shipping comparison at 500 from
inclusive to exclusive. Selection keeps the fee test. Fewer files sometimes
took longer to execute. The benchmark measures no memory or CPU savings.

## Upstream source scans

These were static checks only. No third-party tests or build scripts ran.
For each PyPI source distribution, verify the archive SHA-256, retain regular
Python files up to 500,000 bytes under src, tests and testing, and run
`akuma check --repo PATH --changed FILE --json` with the listed change.
The file counts below are indexed files after inventory exclusions.

| Source | Change | Indexed | Recommended scope | Reason |
| --- | --- | ---: | --- | --- |
| Click 8.2.1 | src/click/core.py | 45 | Full | Fixture hooks |
| pytest 9.2.0 | src/_pytest/config/__init__.py | 239 | Full | Shared initialization, fixture hooks, dynamic imports and unsupported test path |

Archive SHA-256 values from the downloaded sources:

- Click 8.2.1 — `27c491cc05d968d271d5a1db13e3b5a184636d9d930f148c50b038f0d0646202`
- pytest 9.2.0 — `97c4f3b1f3c7414aa36465e09b8220f1d03627993bd51b1282e193753c80557b`

These fallbacks illustrate why a full-suite option matters. Actual upstream
regression detection, Docker parity and Windows timings remain unmeasured.
