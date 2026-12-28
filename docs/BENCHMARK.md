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
