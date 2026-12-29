# Synthetic repair benchmark · 28 December 2026

Run `python scripts/benchmark.py` from the Git clone after installing Akuma.
The harness uses temporary evidence storage, a fixed reviewed patch and three
deliberately invalid alternatives. Every attempt starts with the same original
shipping fixture. All durations below are individual wall times on Linux x86_64,
Python 3.12.16 and pytest 8.4.2, source revision b338f59, seed 0.

| Candidate | Pytest exit codes | Verdict | Time |
| --- | --- | --- | ---: |
| Include 500 | 1, 1, 0, 0 | VERIFIED | 2371 ms |
| Change threshold to 499 | 1, 1 | REJECTED | 1011 ms |
| Skip the test | 1, 1 | REJECTED | 1348 ms |
| Change pytest config | 1, 1 | REJECTED | 1734 ms |

The original failure reproduced on 4/4 attempts across **one distinct bug**.
Policy rejected 3/3 invalid patches before execution, yielding zero false
verifications out of three. The one admitted patch passed both original tests,
plus probes at 499, 500 and 501. Observed regressions were 0/1 executed
candidate. Export and fresh replay matched 1/1 verified run in 2205 ms.

No inference requests or provider fees. This measures the fixture and verification
path only. Autonomous repair rates and generalization to real projects remain
unknown. Browser checks and dependency installation are outside these timings.

## Installed-wheel evidence · 29 December 2026

From the repository root, install AKUMA in the active Python environment and run the following commands on the reviewed, bundled example.

    python scripts/benchmark.py --proof fixture.zip > benchmark.json
    akuma capsule replay fixture.zip --repo examples/python --trusted-local

The output path must be new. The script exports the original successful repair after all negative controls and a fresh replay have passed. Omitting --proof keeps the temporary-only behavior. The Runtime validation distribution job repeats these commands using the installed wheel and saves fixture.zip and benchmark.json as a single 14-day workflow artifact named akuma-fixture followed by its Git revision. The example capsule contains evidence and a candidate diff. It does not contain the source checkout.

To replay an artifact, use a separate clean checkout at the commit recorded in benchmark.json and the same Python patch version, pytest version, OS and architecture. Inspect the example source before opting into trusted-local execution. An archive is unsigned. Do not run untrusted code on the host.

A fresh clone of d68d76d on Linux x86_64 with Python 3.12.16 and pytest 9.2.0 used a locally built wheel installed in a separate target directory with existing runtime dependencies. The reviewed patch verified in 2,442 ms. All three negative controls were rejected in 1,345, 1,213 and 1,383 ms respectively. Export and replay took 2,210 ms. GitHub's distribution job separately builds and installs in a fresh environment using locked dependencies.
