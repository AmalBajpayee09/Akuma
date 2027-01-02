# AKUMA Check

Plan a change without starting a build, installing packages or executing tests.

```sh
akuma check --repo examples/python --plan --changed pricing.py
akuma check --repo . --report eslint:lint.json --report junit:tests.xml --json
```

The first command uses static discovery and the Python package graph. Repeat
`--changed` for multiple repository-relative files. A full scope means to run
the whole suite. The JSON selection is advisory. Discovery recognizes standard
pytest filenames and root npm test scripts. It does not check tool installation.

For the second command, supply existing ESLint JSON and JUnit XML files under
the repository. Either report can be used independently. ESLint paths must
identify existing files in this checkout. JUnit requires named cases with
unique suite/class/name combinations. UTF-8 XML declarations are supported.
DTD, CDATA, comments, unsupported outcome tags and inconsistent counts are
rejected. Limits include 8 reports, 2 MB each, and 5,000 combined records.

Exit 0 means planning or import completed without reported errors. Exit 1
indicates external failures or errors. Exit 2 means inputs were blocked.
Warnings and skips are informational. Check never verifies a passing build.
Imported evidence may be stale. Its SHA-256 identifies report bytes only.
The inventory digest covers indexed files only. Raw messages, failure bodies
and logs are omitted. Review paths and identifiers before sharing output.
Text output shows up to 20 non-passing records per report. Use JSON for all.

## API and browser workflows

Run these from the repository root. Planning scans standard Python test files
for direct function decorators such as `@pytest.mark.api` and
`@pytest.mark.browser`. Aliases, inherited and dynamically assigned marks
are outside this static scan. No browser or HTTP service starts during planning.

```sh
akuma check --repo examples/web --plan
python -m pytest examples/web -m api --junitxml=api.xml
akuma check --report api-junit:api.xml
```

Use `browser-junit:FILE` for a browser suite. The label is supplied by the
caller. Check cannot verify the origin or freshness of imported files.
With the browser extra and Chromium installed, try the reviewed local demo:

```sh
akuma ghost examples/lab/checkout.html examples/lab/journey.json --trusted-local --out ghost.json
akuma check --report api-junit:api.xml --report ghost:ghost.json --json
```

Ghost imports expect the current desktop and phone pair. Only viewport names
and outcomes are included in findings. Keep original exports private.

### Check a running local test service

If your own app serves GET /health on 127.0.0.1:8080, use:

```sh
akuma api-check --port 8080 --path /health --expect-status 200 --out health.json
akuma check --report api:health.json
```

Select only routes you trust to be safe to read. The command sends one GET,
ignores environment proxies and does not follow redirects. Ports 1024–65535
and paths up to 200 characters containing letters, digits, slash, hyphen
and underscore are supported. No credentials or query strings. Timeout is
five seconds total with a three-second network inactivity limit.

Optionally compare the full UTF-8 JSON response with `--expect-json true`
or another JSON value. Object key order and whitespace are ignored. Numeric
representations such as 1 and 1.0 are distinct. Use small, non-sensitive
expectations only. Encoded responses and JSON bodies over 64 KiB are blocked
when comparing. Without a JSON assertion only the status is checked.
The output contains status codes, comparison outcome and verdict, omitting
the URL, response body and expected JSON. Use a new output filename each run.
Exit 0 indicates a match, 1 a mismatch and 2 a blocked check or write error.

## Quality gates for local review and CI

Use `akuma gate` to evaluate already generated reports. The gate is offline.
Run the producer jobs separately, in a trusted environment, and check their
exit codes. Generate fresh reports for the same checkout on each CI run.
Report and inventory hashes identify inputs but cannot establish freshness,
completeness or that a report belongs to a particular commit.

### Try the included example

From the repository root with AKUMA installed, run:

```sh
python -m pytest -q tests/test_gate.py --junitxml=.gate-tests.xml
akuma gate --report junit:.gate-tests.xml --diff examples/inclusive.diff
```

The sample changes an integer comparison at 500. By default the report asks
for a regression test. Repeat the second command with `--fail-on-change` to
see exit 1. The example illustrates independent inputs. Those tests exercise
the gate itself and do not validate the pricing change.

### Configure a policy

```sh
akuma gate --report junit:tests.xml --report eslint:lint.json --max-warnings 0 --coverage coverage.json --min-coverage 80 --changed src/app.py --diff changes.diff --out review.md
```

- Repeat `--report` for any Check format, including API and Ghost results.
  Every supplied test report needs at least one non-skipped case. ESLint alone
  cannot satisfy the test requirement. Failures and errors always fail policy.
- `--max-warnings` counts ESLint warnings across supplied reports.
- `--coverage` accepts coverage.py JSON up to 2 MB. Line coverage uses
  covered lines divided by nonzero statement count. The integer threshold
  applies before rounding. Branch and changed-line coverage are outside this gate.
- Repeat `--changed` for Python paths. The package graph suggests a scope
  and explains fallbacks. The gate does not derive these paths from a diff.
- `--diff` accepts a UTF-8 unified diff of at most 500,000 bytes with complete
  supported source hunks. Diff Lens reports up to five integer comparison
  changes. It cannot detect all regressions or determine intent.
- Default Markdown shows up to 50 findings. Add `--json` for full evidence.
  `--out` creates a new file only. Use a fresh filename in repeated runs.

| Exit | Meaning |
| --- | --- |
| 0 | Supplied evidence meets policy. No tests were run by the gate. |
| 1 | Evidence violates policy. |
| 2 | Missing, unusable or insufficient evidence, invalid options or output error. |

Blocked takes precedence over failed. Review source paths, rule identifiers
and test names before publishing exported reports.

## Jest and Vitest

Run `akuma check --repo . --plan` to see each indexed package.json,
React and Next.js dependencies, test script availability and suggested
runner commands. The javascript JSON field is advisory. A local packageManager
declaration overrides nearest lockfile hints for npm, pnpm, Yarn and Bun.
The older root npm plan label only signals a test script. Suggestions assume
a trusted package with local binaries on PATH. Review configuration and
choose unused output paths before manually running a suggestion.

Import existing reports from inside the repository with either command.

~~~sh
akuma check --repo . --report jest:jest-results.json --json
akuma gate --repo . --report vitest:vitest-results.json
~~~

Use Jest JSON or Vitest's JSON reporter with assertionResults, success and
total, passed and failed test counts. Suite and runner errors count as
failures even if all listed assertions pass. Skipped-only reports cannot
satisfy the gate. Tool labels are supplied by the caller. Report contents
do not prove which runner produced them or which revision was tested.

## Python projects and pytest JSON

Run `akuma check --repo . --plan --json` to inspect the python list.
AKUMA groups indexed Python sources by nearest recognized manifest,
configuration or manage.py directory. It looks for Django, FastAPI and
Flask imports, conventional settings.py paths, literal route decorators,
pytest markers, test definitions and direct TestCase subclasses. Package
manager signals come from lockfiles, Pipfile and requirements.txt.

These are static hints. Configuration filenames do not confirm active
pytest settings. Custom discovery, aliases, inherited tests, generated
routes and parameter expansions can change runtime results. Inspect
commands before running them in the corresponding trusted project.

For a trusted project with pytest-json-report already installed, choose an
unused report filename and run the first command manually. The remaining
commands only read existing evidence.

~~~sh
python -m pytest --json-report --json-report-file=pytest-results.json
akuma check --repo . --report pytest-json:pytest-results.json
akuma gate --repo . --report pytest-json:pytest-results.json --coverage coverage.json --min-coverage 80
~~~

The gate example also needs coverage.py JSON. Full pytest reports must
include unique node IDs, outcomes, matching summary counts and exitcode.
Expected failures count as skipped and non-strict unexpected passes count
as passed. A nonzero session exit with no individual failure produces a
session error. Only skipped results cannot satisfy the gate. Never commit
raw reports containing sensitive logs or environment data.

## Multi-language projects

Use `akuma check --repo . --plan --json` and inspect projects. Each entry
groups sources under the nearest recognized manifest and suggests commands
relative to that directory. Java and Kotlin use Maven or Gradle, Go uses
go.mod, Rust uses Cargo, C and C++ use CMake, and C# uses .NET projects or
solutions. CTest suggestions assume an existing configured build directory.
Review commands and any project scripts before manual execution.

Language suffixes and text matches are advisory. Comments may match and
versions, wrappers and plugins are not resolved. Only the first 64 KiB per
file is sampled. Check project_warnings for the 5,000 file and 8 MB limits.
The base inventory count and digest exclude this additional scan. A source
without a recognized manifest is grouped at the repository root.

Import existing UTF-8 reports from inside the repository with commands like

~~~sh
akuma check --repo . --report go-json:go-results.json
akuma gate --repo . --report trx:results.trx
akuma check --repo . --report junit:ctest.xml
~~~

Go input is a newline-delimited go test -json stream with package start
and terminal events and paired run and result events. Subtests and parent
tests count separately. Incomplete streams and unsupported build events
are blocked. TRX support covers flat TeamTest 2010 UnitTestResult records
with summary counters. Nested results are unsupported. Other tools can
supply compatible JUnit XML. Evidence is external and freshness is unknown.

## Detect and diagnose

~~~sh
akuma detect --repo .
akuma detect --repo examples/node --json
akuma doctor --repo .
akuma doctor --repo . --json
akuma doctor --repo examples/node --versions
~~~

Detect suggests commands relative to each listed directory. JSON includes
the underlying plans, including projects without a test suggestion.
A test script beginning with node --test signals node:test. When a single
manager is known, the suggestion uses the project's test script. Otherwise
direct runner suggestions omit custom script options and lifecycle hooks.
Only run commands after reviewing the project.

Bare doctor retains the original host JSON. With --repo, it checks selected
commands on PATH and common framework distributions in AKUMA's own Python.
It reports active interpreter isolation and project venv markers separately.
Review means a tool needs attention, the scan was limited or no command was
found. Tools_found is advisory. It does not validate dependency trees, build
artifacts, runtime compatibility or test success. Both statuses exit zero.
Blocked scans exit 2.

Only use --versions with trusted host tools and PATH. It additionally invokes
host Node --version outside the project with a three-second timeout. Python
version is always read from the running interpreter. Other tool checks are
presence checks. The executed flag refers to project tests.
