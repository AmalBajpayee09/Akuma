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

## Explore the map in Studio

Open **Lab → Arena**. Paste a unified diff into Patch A and choose **Map
Patch A**. For the shipping example, replace Patch A with the contents of
examples/lab/incorrect.diff. Keep the example rule. Filter by Regressed,
search for 502 and open the pytest example. The Studio sample has an extra
test for 501 compared with examples/python, so the totals differ.

Each tile is a single test ID or generated rule check. Select a tile to
inspect the observed statuses. Use the comparison selector to switch between
proposals. The detail panel also lists every candidate's result on that same
check. Filters operate on the selected candidate. The map shows 60 checks
per page. JSON downloads include all rows regardless of filters.

In Agent Battles, the map uses the same anonymous letters as the scorecard.
In Python PR Judge, look for separate original and proposed suite maps.
These maps show changes in test outcomes. The displayed expected values are
supplied by the rule, not measured function outputs.
