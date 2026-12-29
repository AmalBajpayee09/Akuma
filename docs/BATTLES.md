# Agent Battles

Compare two to eight proposed fixes for the same Python checkout. Bring your
own unified diffs from coding assistants or human reviewers. AKUMA does not
call providers or verify authorship. Docker runs the code locally. The lab
needs the [runner image](LAB.md) on a dedicated Linux Docker machine.

## Try a controlled comparison

From the AKUMA checkout with the package installed, run this single command.

    akuma battle examples/python -c Inclusive=examples/inclusive.diff -c ExactOnly=examples/lab/incorrect.diff --rules examples/lab/shipping.json --out battle.json

Both patches handle totals of 499 and 500. The rule says shipping stays free
above 500. Inspect ExactOnly's smallest failing input in the JSON. Both diffs
are hand-written controls. These results do not rank commercial products.

## Blind review in Studio

Run `akuma studio` and choose Agent Battles on the sample screen or under
Lab → Arena. The demo uses three existing checks at 499, 500 and 501.
One patch handles only 500 and 501. Both pass those three tests, so the
review rule makes the difference above 501. This differs from the CLI
fixture, which has two existing checks.

Select a GitHub project for a different Python snapshot. Paste or load
each proposal, name it and enter the independent rule. The encoded Studio
request including all diffs must fit within 300,000 bytes. Use the CLI for
larger batches. Choose **Shuffle & test patches**. Labels stay in browser
memory and the server receives shuffled diffs under letters A–H. Authors
can still be identifiable from patch contents or outputs. This is a review
aid, not a guarantee of anonymity.

Inspect failures before choosing **Reveal agents**. Expand a failing rule
example to see its pytest reproducer. **Edit entries** restores the form.
Names are omitted from both Studio downloads even after reveal. The CLI
keeps the labels supplied on the command line. A scorecard is a summary,
not a signed benchmark or a replay capsule.

## Use your own patches

Start every proposal from the same revision. Save each as an LF or CRLF
unified diff against existing indexed Python files. For example, from each
separate checkout run the following command with a distinct output path.

    git diff HEAD -- '*.py' > ../proposal.diff

Use UTF-8. Include all related source edits. New files, renames, modified
tests and non-Python paths are unsupported. Use distinct short labels with
letters, digits, underscores, periods or hyphens. Each diff is limited to
128,000 bytes. Use a [Lab rule](LAB.md) independently derived from the
requirement. All submissions face the same rule and original tests. The
reviewer's expected outputs determine what counts as correct.

The baseline and accepted patches run twice by default, up to five times
with --repeats. Inconsistent or changed test inventories are inconclusive.
Invalid patches are rejected. A winner needs at least two completed
candidates and every check passing. Multiple passes tie. Timing, model cost
and patch size do not break ties. Repeated submissions can tie. No patch
is applied to the source checkout. A green result only covers these checks.

The terminal prints a Markdown scorecard. The optional JSON file includes
test IDs, hashes, run IDs and failing examples. Use a new path and inspect
the evidence for private data before sharing. Exit codes are 0 for a winner
or tie, 1 for no winner and 2 for setup or input errors.

## Historical check

[Docker run for 46e2a74](https://github.com/AmalBajpayee09/Akuma/actions/runs/52594702807/job/162744929302)
used the selected files from [Boltons PR 403](https://github.com/mahmoud/boltons/pull/403).
The upstream source patch and comment-only control were applied separately
to the same base. Each snapshot ran twice.

| Entry | Original tests | Independent examples |
| --- | --- | --- |
| Baseline | 16/16 | 3/5 |
| Upstream fix | 16/16 | 5/5 |
| Comment-only control | 16/16 | 3/5 |

The smallest failing example for the control was 1024 bytes. This checks a
known historical behavior on one selected module. It is not an autonomous
model benchmark.
