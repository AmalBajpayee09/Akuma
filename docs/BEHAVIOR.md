# Behaviour Change Map

Check a proposed change to a Python checkout without applying it to your working
tree. Install the [local Docker runner](LAB.md) first. From the AKUMA checkout:

    akuma impact examples/python examples/lab/incorrect.diff --rules examples/lab/shipping.json --out impact.json

This example intentionally exits 1. The proposed change makes shipping free
at exactly 500 but breaks larger totals. Inspect 500 and 501 in the map.
Replace the diff with examples/inclusive.diff and use a new output filename
to check the intended fix. A passing comparison exits 0. Invalid setup
or input exits 2. Use UTF-8 unified diffs against existing indexed Python
source files up to 128,000 bytes per patch. Test changes are refused.

The baseline and patch each run twice in separate scratch copies on the same
Docker image. A rule is optional. Without one, only existing tests contribute.
The JSON report contains the observed test IDs, rule inputs, expectations,
pytest examples, run IDs and snapshot fingerprints. Inspect private reports
before sharing.

| State | Before | After |
| --- | --- | --- |
| Fixed | Fail | Pass |
| Regressed | Pass | Fail |
| Still failing | Fail | Fail |
| Still passing | Pass | Pass |
| Unverified | Missing or unreliable evidence on either side | No conclusion |

Each row describes a check. A check can represent several user actions, and
multiple checks can cover the same input. A pass on both versions does not
establish identical outputs. No inference is made about untested users or
inputs. Missing cases cannot count as fixes. Inconsistent runs and duplicate
test IDs make the affected snapshot inconclusive.

Python Arena, Agent Battles and PR Judge include the same behavior object.
For PR Judge the main map uses the original suite on both versions. When
tests changed, proposed.behavior uses the PR suite on both versions. Keep
those results separate. They answer different questions.
