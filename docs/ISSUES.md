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

## Supported reports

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

By default AKUMA tries at most four changes to strict or inclusive comparisons
in the named Python function. Use --reproduce-only to stop after the baseline,
or --candidate path/to/fix.diff to verify your own patch instead. Existing
test files and settings cannot be patched. Output paths must be new. Exit 0
means a patch passed, 1 indicates another outcome and 2 signals invalid
input or setup. A successful reproduction alone therefore exits 1.
