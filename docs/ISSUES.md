# Reproduce a GitHub issue

Build the [Python Docker runner](LAB.md) on a dedicated machine. Start with a
trusted public repository. GitHub access is required to read the issue and
snapshot. Repository code runs in offline containers. No model or paid API
is required. This feature never posts comments, pushes patches or merges.

## In Studio

1. Run `akuma studio` and choose **Reproduce issue**. On the sample project, **Try shipping example** tests the ₹500 boundary without contacting GitHub.
2. For a real report, paste its public issue URL. The URL determines the repository independently of the project currently open in Studio.
3. Optionally expand **Choose revision and test scope**. Enter a full commit SHA and list source files, package initializers and tests on separate lines. Choose **Reproduce & test fixes**.
4. Inspect the failing arguments and generated pytest. When a patch passes, review the before and after checks in the map. Save the test, JSON report and any passing diff locally.

## English reports (experimental)

In Studio, enter an English expectation in **Reproduce issue** and leave the
URL and SHA blank. This reads the current project. A GitHub URL reads the
issue body and its own repository instead. For local CLI use, try

    akuma describe examples/python "Shipping should be free for orders of ₹500 or more." --out evidence.json

Use one expectation per line for one top-level Python function. Examples
below are separate reports.

* `eligible should return true for 3.`
* `pricing.ships_free(500) should return true.`
* `singularize should return "box" for "boxes".`

Use one positional JSON scalar and an explicit expected value. String
values require double quotes. Up to 32 distinct examples are supported.
Lines without “should” or “must” are ignored, so include every condition
in the examples. Triple backticks select the Python assertion parser on
GitHub. Free-form symptoms, setup steps and exceptions need a clearer test.

Threshold phrases like the shipping example match function name words
in any order, with shipping and ships treated as ship. The check covers
the stated boundary and one integer on the included side. It makes no
claim about the opposite side. AKUMA scans Python definitions without
importing them and reports the matching file and line. If several match,
specify the dotted function name or narrow the paths. Review the generated
pytest expectations before trusting a result. Parsing these expectations uses no model.

## Python assertion reports

AKUMA reads the issue body. Supply a fenced Python block with one direct
import and up to 32 literal equality checks for the same function.

```python
from pricing import ships_free
assert ships_free(499) == False
assert ships_free(500) == True
assert ships_free(501) == True
```

The module must exist at the corresponding path in the indexed checkout.
Use positional arguments and small public JSON-compatible values. AKUMA
parses the declarations and builds new pytest checks. It does not run issue
snippets, setup commands or arbitrary expressions. The generated comparison
requires matching JSON values and types. Narrative reports, expected exceptions,
interactive prompts and complex setup need a minimal assertion first.
Issue expectations express the reporter's claim. Review them independently.

## Historical example

    akuma issue https://github.com/mahmoud/boltons/issues/750 --revision 207651ee6055aabd0d9cdeac2e00140cdc208d44 --include boltons/__init__.py --include boltons/strutils.py --include tests/test_strutils.py --reproduce-only --out issue.json

This deliberately selects a historical checkout and three files. Omit the
revision to check the current default branch and omit the include options
for the indexed Python snapshot. The issue body is live. The report records
its digest, the selected revision, generated test, image and run evidence.
CLI reads can use GH_TOKEN. Studio reads public issues without credentials.
Keep reports private until you review their contents.

## Interpreting results

* NOT_REPRODUCED means the supplied checks passed on the selected revision.
  An unrelated failing test does not establish reproduction.
* INCONCLUSIVE means the runner lacked stable evidence.
* REPRODUCED means an issue check failed consistently in two runs.
* PASS means a proposed patch subsequently passed both reruns of the same
  test IDs including at least one repository test. Inspect the diff and
  behavior map. This is limited evidence, not a correctness guarantee.

## Two-file repairs

Studio, `akuma issue` and `akuma describe` can follow simple Python calls
from the reported function into helper files. The sample project includes
**Reproduce issue → Try two-file booking fix**. This uses a separate bundled
example with a minimum of 1 seat in `booking.py` and a maximum of 5 in
`policy.py`. Inspect the two failing single edits and the joint attempt.

The search considers up to 12 names within three call edges. It reads
direct calls, simple imports and aliases from source. Reported call paths
are static possibilities, not runtime traces. Dynamic dispatch, rebindings
and complex imports can be missed or misidentified.

At most four candidates are tried. Each changes a strict or inclusive
comparison in one or two files. Two changes are combined only after both
individual edits still fail on a stable test set with no new failures.
The combined version must pass twice. This establishes the effect of those
particular edits on the selected tests. Other solutions may exist. The
JSON report records attempted locations, run IDs, snapshots and failed
test IDs under `experiments`. The original checkout stays unchanged.

Use --reproduce-only to stop after the baseline,
or --candidate path/to/fix.diff to verify your own patch instead. Existing
test files and settings cannot be patched. Output paths must be new. Exit 0
means a patch passed, 1 indicates another outcome and 2 signals invalid
input or setup. A successful reproduction alone therefore exits 1.

## Optional local AI repair

Start a trusted, offline Ollama server on 127.0.0.1 port 11434 with
`qwen2.5-coder:1.5b` already installed. Build the Python Docker runner.
In Studio choose **Reproduce issue → Ask local Ollama**. The checkbox
starts off. On the CLI add `--model` to `issue` or `describe`, for example

    akuma describe examples/python "Shipping should be free for orders of ₹500 or more." --model qwen2.5-coder:1.5b

After reproducing the issue, each local request includes up to eight
reachable function bodies and parameters, possible call paths, examples
and up to six failing check IDs. Review the project first. These snippets
can contain private data. Use a local model name without a slash or
`cloud`. Filtering is best effort. Keep the server offline for private code.

The model may replace one single-line return expression per file in up
to two files. The new expression must use parameters and may use bounded
integer literals, booleans, arithmetic, comparisons and conditional logic.
It cannot add calls, imports or attribute access. Calls in the existing
return expression make that function read-only. Only the selected test
suite decides the verdict. Two proposed edits follow the single-edit
controls described above.

This option replaces the default boundary search. It cannot be combined
with `--candidate` or `--reproduce-only`. If inference fails or the edit
is invalid, the report retains the reproduction and explains why no patch
was verified. See `inference` for the model name, selected functions,
status and available usage counts. A proposal alone does not mean PASS.

For a single supported binary calculation, the model chooses among
alternative arithmetic operators on the same operands. The report marks
this as `operator_selection`. After a stable failure, previously tried operators
are removed from the next model request.

### Automatic retries

Local AI runs allow up to three model requests and four patch trials
in total. Each trial runs twice against a fresh copy of the original
snapshot. An unsuccessful round sends the next request a summary of
previous edits, failed examples, fixed counts and failing or newly broken
test IDs. Raw test output stays out of this feedback. Two-file controls
are scoped to one round. A repeated patch, rejected response, changed
test IDs or unstable result stops the loop. Passing all checks stops it
immediately. No changes are written to the project.

Studio labels each trial by round. The JSON report includes model usage
under `inference.rounds` and outcomes under `experiments`. Several trials
can belong to the same round. A failed retry keeps the reproduction
evidence and withholds the patch.

### Local repair memory

This optional feature starts off. In Studio, enable **Ask local Ollama**,
then **Remember fixes and failed edits on this machine**. Turning off
Ollama also unchecks memory. For a CLI run, add `--memory` to either
`akuma describe` or `akuma issue` with `--model`. Try the same command twice.

    akuma describe examples/python "Shipping should be free for orders of ₹500 or more." --model qwen2.5-coder:1.5b --memory

A fresh failing baseline is required on every run. The exact lookup key includes
the repository (resolved local directory or GitHub owner and name), selected
snapshot, rule, runner image and baseline case outcomes. Equivalent reports
on the same inputs can share history, even when the selected model changes.
Changes outside the selected snapshot are invisible to this lookup.

A matching proposal is rebuilt through the same restricted expression
validator, then tested in Docker. A verified replay can finish without
Ollama inference. A two-file proposal repeats the individual controls.
When no winner is available, up to three previous single-edit failures
inform the first model request. Repeating a known failed standalone edit
stops that run. Omit `--memory` to retry independently. The JSON report
includes lookup status, save and skip counts, and marks recalled trials.

The local SQLite file `repair-memory.sqlite3` lives under `AKUMA_HOME`
(default `~/.akuma`). It retains up to 256 entries across projects.
It stores hashed lookup keys, function identifiers, replacement expressions,
normalized expression templates and pass flags in plaintext. Keep it private. It does not store full patches,
issue bodies or test output. Normal run evidence has separate storage.
A database error leaves verification available and is reported in the result.

    akuma repair-memory
    akuma repair-memory --clear

The first command counts entries. The second deletes proposal history
for all repositories under this AKUMA home. It leaves run evidence intact.


### Structural matches after a rename

With memory enabled, AKUMA first looks for an exact match. If there is
no usable exact winner it can adapt a previously passing expression from
the same repository and Docker image. This is a Python syntax comparison.
File, function and positional parameter names can change. An expression
such as `price + 2` can match `amount + 2`. A stored fix `price * 2`
then becomes `amount * 2` in the current file.

The rule and examples must still match except for the target name.
The original expression must match after renaming parameters by position.
Supported targets contain one editable return expression, optionally reached
through the same number of direct wrappers forwarding all arguments in order.
Default arguments, decorators, multiple editable functions and conflicting
fixes prevent this reuse. Matching structure alone cannot prove intent.

A structural match is a candidate. AKUMA validates the adapted expression
and checks the new snapshot twice before and after the change, including
new repository tests. An edit known to fail on the current snapshot is
skipped. Look for `memory.lookup` equal to `structural` in the JSON report.
The existing memory opt-in and clear command cover these templates.
Older exact records acquire a template after a successful eligible replay.
