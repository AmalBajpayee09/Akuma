# AKUMA Lab

Use Python 3.11+, Git and a local Linux Docker engine. From a checkout, run

    python -m pip install .
    docker build -t akuma-runner:local containers
    akuma studio

Open **Lab**. The shipping project preloads two patches and a rule. Run **Compare patches** or **Find a counterexample**. For PR Judge, paste a public GitHub PR and optionally enter one repository-relative path per line. Save the JSON before closing the dialog. The UI runs these checks synchronously.

There is no model, subscription or API key requirement. Installation and GitHub reads need connectivity. Local comparisons use an existing image, offline containers and temporary snapshots. Compute, disk and any CI charges are yours. Treat results as local evidence, never as automatic merge approval. A malicious program can misreport its own tests.

## CLI

    akuma arena examples/python -c inclusive=examples/inclusive.diff -c wrong=examples/lab/incorrect.diff --rules examples/lab/shipping.json
    akuma counterexample examples/python --rules examples/lab/shipping.json --out failure.json
    akuma judge --base ./old --head ./new
    akuma judge --pr https://github.com/mahmoud/boltons/pull/403 --include boltons/__init__.py --include boltons/strutils.py --include tests/test_strutils.py

Each command prints JSON. Use a fresh filename for --out. Exit 0 means checks passed or Arena has passing candidates. Exit 1 covers findings, review and inconclusive runs. Exit 2 signals invalid invocation or setup. The GitHub CLI mode can use GH_TOKEN. Studio Lab always requests public PRs without credentials.

- **Arena** accepts 2–8 named directories or exact unified diffs against existing Python files. Use LF and a final newline. Directory candidates must keep tests and configuration identical. All passing candidates share the win. Timing is informational. Use --repeats 2 through 5.
- **Counterexample** accepts a dotted module.function that takes one integer. Use at_least or at_most with a boundary for a boolean result, absolute or identity for an integer, or examples with ordered input and expected value pairs such as [[1024,"1K"]]. Generated sweeps cover boundary ± radius and 0, −1, 1. Only supplied examples are checked in examples mode. The smallest failure means lowest absolute value observed, with numeric order breaking ties. The report includes a pytest reproducer. Keep rules free of secrets.
- **Universal PR Judge** accepts changes from any author or tool. It freezes the original suite on both versions and runs changed tests against both as well. It flags assertion edits, deleted tests, configuration changes and insufficient evidence. A timing delta includes runner startup. It does not establish a performance regression.

Python comparisons cover indexed Python and pytest configuration. For other languages see the native module guide below. Each listed path must exist on both sides. Non-Python assets, ignored paths and uninstalled dependencies can affect results. Keep scope small and examine missing cases, changed files and flags before using the verdict. An unstable run is inconclusive. No checks write to upstream projects.

## Historical evidence

[Docker run 52487258348](https://github.com/AmalBajpayee09/Akuma/actions/runs/52487258348) exercised selected snapshots with the revisions in scripts/lab_live.py and scripts/upstream.py.

| Case | Before | After | Observation |
| --- | --- | --- | --- |
| Boltons PR 403 | 19/21 | 21/21 | A rule narrowed the first failure from 1048576 to 1024. A candidate changing tests was disqualified. |
| Humanize time | 6/9 | 9/9 | The upstream fix passed the selected examples around hour boundaries. |

Separately, Judge ran 16 original tests and 17 proposed tests on Boltons. The new test_bytes2human failed on the base and passed on the head. These are focused comparisons, not complete upstream CI runs.

## Four additional CLI experiments

**Bug Passport** records a repeatable failing input, rule, diff, snapshot fingerprint, image ID and test outcomes. Replay runs both sides again. Keep the original source and image available. The checksum detects accidental changes. It provides no publisher authentication. Inspect the JSON for private data before sharing.

    akuma passport examples/python --rules examples/lab/shipping.json --patch examples/inclusive.diff --out bug.json
    akuma replay-passport examples/python bug.json

**Test the Tests** starts with a passing suite and changes one comparison at a time. A surviving change can signal a missing test or equivalent behavior. Inspect the reported line and operator. The score excludes inconclusive runs. The limit is 1–20 mutations.

    akuma mutate ./passing-project --source pricing.py --limit 5

**Time Machine** reads a trusted local Git repository without a checkout. Supply full 40-character commit IDs, a pytest node and the necessary source and test paths. It uses the failing endpoint's tests across up to 12 first-parent commits. All selected sources must exist throughout. The first observed failure identifies a revision to investigate.

    akuma time-machine ./repo --good GOOD_SHA --bad BAD_SHA --test test_pricing.py::test_boundary --include pricing.py --include test_pricing.py

**Ghost User** runs a reviewed, self-contained HTML file with inline assets in local Chromium. Only use your own trusted pages. The browser is offline and runs outside Docker. A journey has 1–20 fill, click or expect steps and ends with a visible text check. Desktop and phone-sized browser contexts start fresh. No external sites, real accounts or secrets are needed.

    python -m pip install ".[browser]"
    python -m playwright install chromium
    akuma ghost examples/lab/checkout.html examples/lab/journey.json --trusted-local

## All seven tools in Studio

Open Lab and choose a tool from the shortcuts. Test the Tests reads the selected project with optional Patch A and the rule above. Clear the patch to measure the original suite. Bug Passport uses Patch A and the rule, then populates the replay field. Save the JSON before closing. Studio requests are limited to 300 KB. Use the CLI for larger passports.

For history and live browser journeys, grant access to a trusted checkout and a development app when starting Studio. Both flags are optional.

    python -m pip install ".[browser]"
    python -m playwright install chromium
    akuma studio --history-repo ./my-project --app-port 3000

Time Machine reads the named checkout independently of the selected GitHub snapshot. Fill in the revision pair, pytest node and all necessary Python paths. Ghost User defaults to a bundled checkout. With an app port, it loads the root of that IPv4 loopback server in two clean Chromium contexts. Only use a disposable app you own. The bridge accepts up to 80 same-origin GET requests per viewport, each up to 2 MB. Authentication is opt-in as described below. Redirects and WebSockets are unsupported. Writes require an explicit startup permission. Keep sensitive data out of journey fields. The browser runs locally outside Docker.

Run scripts/check_studio.py with Playwright installed in the project environment and PLAYWRIGHT_BROWSERS_PATH=0 during Chromium installation. Run scripts/check_dynamic.py to check a disposable local app with external JavaScript and a JSON-free pricing endpoint.

## Multi-input Python checks

Paste one of these JSON rules in Lab or save it and supply --rules. Change the target to a function in your own indexed module.

    {"target":"cart.total","kind":"sum","axes":[[-1,0,1],[0,2],[0,1]]}
    {"target":"cart.label","kind":"calls","calls":[[["x",2,true],"xx"],[["a",0,false],""]]}

Grid rules support sum, minimum and maximum over 2–4 integer inputs with up to 201 combinations. Calls accept 1–8 positional integer, string or boolean arguments with explicit expected results. The smallest observed failure is ranked by total integer magnitude and string length. Inspect its generated pytest before adding it to your suite. Only the specified examples or grid are covered.

## Standalone language verification

Build the optional image once with Docker. It includes Node 24, Go 1.24, JDK 17 and JUnit. No account, paid inference or runtime package downloads are needed.

    docker build -f containers/languages.Dockerfile -t akuma-languages:local containers
    akuma verify-module ./js-module --language javascript
    akuma verify-module ./ts-module --language typescript
    akuma verify-module ./go-package --language go
    akuma verify-module ./java-module --language java --out java-report.json

Each module is copied into a fresh offline container twice. The report identifies the image and file snapshot, plus passing, failing and skipped counts. A pass requires matching counts and successful exits. When the reporter supplies a complete set of names, the runner compares their digest as well. A build failure or missing test discovery can produce an inconclusive result. Node may report a failing test file when its imports fail. Use a small source-only directory without credentials.

| Language | Supported test layout |
| --- | --- |
| JavaScript | Node test runner, files ending in .test.js, .spec.mjs and equivalent variants |
| TypeScript | Node native TypeScript support, .test.ts or .spec.ts and equivalent variants. No type checking or transpilation pipeline |
| Go | Standard-library-only packages, go test ./... with CGO disabled and no downloaded modules |
| Java | javac and JUnit Platform classpath discovery, no Maven or Gradle dependency resolution |

The native adapters also power module repair, PR Judge and monorepo runs. Source selection is limited to 2,000 files, 2 MB each and 20 MB total. The Go runner uses a separate executable tmpfs for compiled test binaries. Never run the benchmark with access to production systems.

## Large repository benchmark

After building both images, run python scripts/languages_live.py on a disposable Docker host. The script fetches five exact Git revisions, enumerates their tracked paths and exports selected modules without checking out the trees. The Kubernetes set package uses upstream tests. CPython colorsys and textwrap tests use renamed imports to avoid the installed standard library. VS Code numbers, Lodash and Apache Commons Lang BitField use focused AKUMA assertions. Every suite runs again with a separate deliberately failing test. Results are written to language-results.json. Counts of tracked paths describe source tree size, not suite coverage.

## Authenticated browser journeys

Use a disposable session from your own test app. Set AKUMA_GHOST_AUTH privately in the launching environment to a raw bearer value or a Cookie header value such as a test session pair. Keep secrets out of commands, JSON, screenshots and Git. Omit authentication for public pages.

    akuma ghost-app journey.json --port 3000 --auth bearer
    akuma ghost-app journey.json --origin https://staging.example.org --auth cookie
    akuma studio --app-port 3000 --ghost-auth bearer

Studio also accepts --app-origin for an authorized HTTPS origin. Choose one target. The default configuration bridges only GET requests from the two isolated browser contexts to that origin and adds the test session there. The report contains the origin, auth mode and outcomes. Only trusted apps should be used since they receive the credential. Redirects, third-party origins, interactive login and session renewal are outside this mode.

The Python calls rule also accepts nested JSON objects and arrays, nulls and finite numbers. Nested structures are limited to five levels and 32 entries per container. Output comparison preserves JSON types including boolean versus integer.

    {"target":"cart.lookup","kind":"calls","calls":[[[{"items":[true,null]},0],true],[[{"items":[true,null]},1],null]]}

## Automatic repair, PR review and repository-wide runs

Install both Docker images as described above. In Studio, use Lab → Local modules for a checkout selected at startup. PR Judge has a separate language selector. The command line accepts the same five language names.

    akuma studio --module-root ./checkout
    akuma repair-module ./module --language typescript --source numbers.ts --out repair.json
    akuma judge --language go --base ./before --head ./after
    akuma judge --language javascript --pr https://github.com/OWNER/REPO/pull/123
    akuma monorepo ./checkout --out suites.json

Automatic repair needs failing tests. It tries comparison, boolean and arithmetic substitutions individually and together, up to eight attempts by default, with --limit 1 through 20. Source selection is optional. Inspect the proposed diff manually. The search is heuristic and can miss complex defects or overfit a weak test. It never writes to the checkout. Reports can contain source.

Native review freezes conventional test files and package settings on the original code and candidate. It also runs proposed tests on both versions when those files change. Native checks now hash reported test names. Missing identities prevent automatic approval. Use --include for specific paths present on both sides. The existing GitHub archive limits still apply. A verdict only covers the selected language and indexed sources.

Monorepo discovers conventional pytest, Node .test and .spec, JUnit and Go test files and groups them by nearest package manifest. Each module runs separately with the same offline adapters. It continues after a failing module. Review all module rows and unsupported paths. Discovery is capped at 200,000 files and 64 suites. Hidden, vendor, generated output and dependency directories are excluded. Custom build pipelines, cross-package dependency installation, nonstandard naming and non-source fixture files can require additional setup. A pass covers discovered suites and does not guarantee parity with custom upstream CI.

The cross-language workflow runs a mixed five-package workspace with controlled faults and the complete Go x/sync repository at fe3591bd8a96873abc98bb9d2d5c62f27efca3e9. TypeScript uses the VS Code numbers module with a controlled arithmetic error. The other four repair fixtures are small shipping tests. Forward and reversed snapshot comparisons exercise acceptance and blocking.

[Docker benchmark evidence for commit 076b238](https://github.com/AmalBajpayee09/Akuma/actions/runs/52500059740) records five passing repairs, five blocked reversals, 10 checks across the mixed workspace, and 31 passing Go checks with no skips. This is a bounded benchmark using four small repair fixtures and one upstream TypeScript module. The whole-repository run covers Go x/sync. Kubernetes and VS Code benchmarks cover selected modules.

### Opt-in browser writes

Use disposable test data. Each journey runs on two viewports, so a successful action can write twice. Keep the credential in AKUMA_GHOST_AUTH and grant the minimum route needed on startup. Only the app you name will receive it.

    akuma ghost-app journey.json --port 3000 --auth bearer --allow-action "POST /profile"
    akuma studio --app-port 3000 --ghost-auth cookie --allow-action "PATCH /settings"

By default the bridge only reads. Repeat --allow-action for additional exact POST, PUT, PATCH or DELETE endpoints. Query strings, wildcard routes, redirects and uploads are blocked. Up to ten approved JSON, text or URL-encoded writes per viewport are supported. The journey must perform a successful write when permissions are supplied. Use click, check, select, press, fill and a final expect. The report records route, method and outcome without request bodies or headers.

## Multi-file proposals

Run akuma repair-module ./module --language python --limit 12 to try single edits and combinations across up to four production files. Restricting --source to one path disables multi-file search. The deterministic engine changes one boolean literal, comparison or arithmetic operator per selected file. Both versions use the same test names and isolated runtime. Passing tests are evidence for review, not a proof of general correctness.

For changes beyond operators, add --model qwen2.5-coder:1.5b or enable the local model checkbox in Studio. Install the chosen model in Ollama first. The optional provider receives a bounded source and test sample on loopback. It may propose up to eight exact snippet substitutions in at most four files. Ambiguous snippets, unknown paths and changes to protected files are rejected. The same verification gates apply. If the model cannot produce a valid proposal, deterministic search remains available. No patch is written to the source tree.

The cross-language job also injects an incorrect initial flag into VS Code's functional.ts and a sign error into numbers.ts, then exercises both modules together. It checks for both exact restored lines and all three passing tests. These are deliberately injected regressions against a pinned revision. The Whole upstream workspaces job separately runs the upstream Node suite on the clean checkout.
