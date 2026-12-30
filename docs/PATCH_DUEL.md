# Patch Duel

Run `python scripts/build_duel.py` and open the printed file. The resulting
`dist/duel` folder is a static website including [Diff Lens](DIFF_LENS.md).
No account, network connection, AI service or Python runtime is needed to
use the assembled site. The full Studio and Docker runner remain local.

## The shipping challenge

Orders of ₹500 or more qualify for free shipping. Both proposed conditions
pass the examples 499 and 500. Inspect 501. The equality-only fix turns
shipping off again. The inclusive comparison stays true.

1. Pick a sample or enter your own requirement and two alternative
   conditions for one integer input. Choose the requirement independently.
2. Inspect the first disagreement and neighbouring values. Both patches
   can fail, including at different inputs. Each patch has its own witness.
3. Save a PR note or send the replay JSON to another reviewer. Open duel
   recomputes the results from the expressions and sample inputs.
4. For a Python function accepting one integer and returning a boolean,
   set its dotted target and download a pytest file or AKUMA rule.
   Review the target before running any test. Imports run application code.
   Keep sensitive names and business rules out of shared exports.

## What the result covers

Comparisons against integer constants have constant truth values between
consecutive thresholds. This also holds for their AND and OR combinations.
Testing zero and each threshold and its two neighbours therefore includes
a representative of every region, including both unbounded ends. The
closest witness to zero is shown first, with ties going to the smaller
integer. The downloadable test file covers selected inputs only.

This arithmetic model assumes mathematical integers, AND before OR,
and pure comparisons. It excludes coercion, overflow, side effects,
strings, floats, parentheses and surrounding control flow. A matching
predicate cannot establish that the whole program behaves correctly.
Use [Agent Battles](BATTLES.md) for actual unified patches in Docker.

## Validation

Run `node web/duel.test.cjs` to compare the witness search to exhaustive
enumeration on 3,136 bounded compound examples. Run
`python scripts/check_duel.py` with the browser extra and Chromium.
Add `--docker` with the Python runner image built to test both exported
formats against both shipping patches. These are hand-written controls.
