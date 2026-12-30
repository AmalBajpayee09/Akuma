# AKUMA Studio

**Reproduce a bug, compare fixes and replay the evidence on your machine.**

[Try the browser demo](https://rawcdn.githack.com/AmalBajpayee09/Akuma/6fb1b7b89eedf7c451da7534436ab823383c6fd5/web/index.html) · [Install Studio](#first-run) · [Beta notes](docs/BETA.md) · [CI results](https://github.com/AmalBajpayee09/Akuma/actions) · [MIT license](LICENSE)

Two patches pass the same tests. One grants free shipping only at ₹500. The other works for every order above the threshold too. **Try ₹501** in the browser demo to see the difference and export a regression test.

![AKUMA Studio finds the failing ₹500 test, shows the inclusive comparison patch, replays six checks and offers a proof card](docs/studio-demo.gif)

*Studio running the bundled Python example. The browser demo above opens Patch Duel, a separate offline comparison tool.*

## First run

Install **Python 3.11+** and **Git**. The sample needs no Docker, GitHub login, model or API key. The launchers install dependencies in a private virtual environment on first use.

**Windows** · [Download the source ZIP](https://github.com/AmalBajpayee09/Akuma/archive/refs/heads/feat/akuma-v0.1.zip), extract it and double-click **Start-Akuma.cmd**.

**Linux or macOS** · Run these commands in a terminal.

```sh
git clone --branch feat/akuma-v0.1 --single-branch https://github.com/AmalBajpayee09/Akuma.git
cd Akuma
sh Start-Akuma.sh
```

Keep the terminal open. In the private Studio tab, click **Run sample fix**. Review the change from `>` to `>=`, click **Replay fix** and download the **Proof card**. The bundled patch runs in a scratch copy. The original checkout stays unchanged.

For an installation check without opening a browser, run `sh Start-Akuma.sh --check` or `Start-Akuma.cmd --check`. For a normal CLI install, see [developer setup](#cli-and-developer-setup).

## Choose a workflow

| What you want to know | Open | What you get | Setup |
| --- | --- | --- | --- |
| Which input changes behavior? | [Diff Lens](docs/DIFF_LENS.md) | A concrete before/after example for an integer comparison | Browser |
| Do two proposed rules agree? | [Patch Duel](docs/PATCH_DUEL.md) | A counterexample and an exportable pytest check | Browser |
| Which tests depend on my edit? | [What could break?](docs/AFFECTED.md) | Dependency paths and a comparison with the full indexed suite | Local planning, Docker to run |
| Which patch survives extra tests? | [Agent Battles](docs/BATTLES.md) | Blind comparison of 2–8 Python diffs against your rule | Linux Docker |
| Which edits are necessary? | [Diagnose workspace](docs/GUARD.md) | A joint patch and failures observed when each edit is removed | Linux Docker |
| Did a saved change break another package? | [Test center](docs/TEST_CENTER.md) | Changed suites, failures and locally stored Guard history | Linux Docker |
| Can I review changes on a pull request? | [GitHub App](docs/GITHUB_APP.md) | Review comments and optional draft fixes | App setup and permissions |

**Working on your own code?** Start with `akuma affected ./project -c src/cart.py` or `akuma studio --module-root ./project`. Python, JavaScript, TypeScript, Go and Java have different runner limits. See the [support matrix](docs/FEATURE_MATRIX.md) and [security policy](SECURITY.md) before executing code.

[VS Code](editor/README.md) · [GitHub setup](docs/STUDIO.md) · [Local lab](docs/LAB.md) · [First review](docs/FIRST_REVIEW.md) · [Public benchmarks](https://github.com/AmalBajpayee09/Akuma/actions/workflows/evidence.yml) · [Contribute](CONTRIBUTING.md)

## Review a patch offline

Try [Patch Duel](docs/PATCH_DUEL.md) from this checkout. Compare two integer predicates against your own rule, explore the smallest disagreement by absolute value and save a regression test, a PR note or a replay. The browser works offline after loading.

    python scripts/build_duel.py

Open the printed HTML file. For source patches and real test runs, see [Agent Battles](docs/BATTLES.md).

**Already have two complete Python fixes?** Open Studio → Code Duel and
paste both files. Compare them on the same original tests and your own
expectations. The CLI also supports a GitHub PR against a local file or
two PRs sharing the same base. [Try Code Duel](docs/BATTLES.md#code-duel-with-complete-python-files).

**Which input changes the result of your pull request?**

[Download Diff Lens](https://github.com/AmalBajpayee09/Akuma/raw/refs/heads/feat/akuma-v0.1/src/akuma/interfaces/lens.html) · [How it works](docs/DIFF_LENS.md)

Open the saved HTML in your browser. Paste a Git diff or try a built-in example. No install, sign-in, model or network connection needed after download.

| Change | Input to check | Before | After |
| --- | --- | --- | --- |
| Free shipping from ₹500 | `total = 500` | false | true |
| [VS Code #246604](https://github.com/microsoft/vscode/pull/246604) | `i = 0` | true | false |
| [Kubernetes #35274](https://github.com/kubernetes/kubernetes/pull/35274) | `i = 2` | false | true |

Diff Lens models individual integer comparisons. A flipped result can be intentional. Export the review note, or choose the expected behavior and check a compatible Python function in Docker with AKUMA Lab.

## Turn a GitHub issue into a regression test

Build the [Python Docker runner](docs/LAB.md), then open **Studio → Reproduce issue**. Type an English expectation for the open Python project or paste a trusted public GitHub issue with a supported English example or Python assertion. AKUMA runs the check twice and tries up to four comparison changes. Download the generated pytest file, the evidence and any passing diff. [See the supported format and a real Boltons example](docs/ISSUES.md).

Try it from the repository root after building the runner.

    akuma describe examples/python "Shipping should be free for orders of ₹500 or more."

AKUMA finds `pricing.py`, tests ₹500 and ₹501 and checks the proposed boundary change against the project's existing tests. The checkout stays unchanged.

For arithmetic or boolean repairs, enable **Ask local Ollama** in Studio.
AKUMA shares selected functions and failing checks with your local model
and tests the proposed edits in Docker. If a patch fails, AKUMA can ask for a revised fix using the failed checks, up to three model rounds. [Setup and limits](docs/ISSUES.md#optional-local-ai-repair)

### Recheck a previous local fix

Enable **Ask local Ollama → Remember fixes and failed edits on this machine**
in the issue panel or add `--memory` to a model-assisted issue command.
AKUMA can adapt a saved fix after Python files, functions or parameters
are renamed. It reruns the tests on the current code. [Storage, limits and deletion](docs/ISSUES.md#local-repair-memory)

### Can one edit fix the whole bug?

In the sample project, open **Reproduce issue → Try two-file booking fix**.
A booking should accept 1–5 seats. One file excludes 1 and a second file
excludes 5. Studio runs each edit alone, then tests them together. Inspect
the failing checks for each attempt and download the combined diff and
[verification report](docs/ISSUES.md#two-file-repairs).

## See what a patch fixes and breaks

Open **Studio → Lab → Arena → Map Patch A** for the interactive [Behaviour Change Map](docs/BEHAVIOR.md). Select a check to see the before and after results. Filter regressions or search for a specific input. Rule checks include a pytest example.

    akuma impact examples/python examples/lab/incorrect.diff --rules examples/lab/shipping.json --out impact.json

This deliberately flawed patch fixes ₹500 and breaks ₹501. The command exits 1 and saves the evidence. Requires the local Python Docker runner.

## Which patch actually fixes the bug?

[Agent Battles](docs/BATTLES.md) compares 2–8 submitted Python patches in local Docker. In Studio choose **Agent Battles → Shuffle & test patches**. The bundled fixes both pass the original shipping tests. One breaks at ₹502. Review anonymous scores, inspect the failing pytest example and reveal the names.

    akuma battle examples/python -c Inclusive=examples/inclusive.diff -c ExactOnly=examples/lab/incorrect.diff --rules examples/lab/shipping.json

Use your own diffs and rule to compare code from people or coding assistants. No provider account is required. The included examples are hand-written.

## Automatic checks

**Get Diff Lens on every PR.** Copy [this workflow](.github/workflows/diff-lens.yml) into your repository at `.github/workflows/diff-lens.yml`. Open the AKUMA Diff Lens run summary to see changed inputs. It uses read-only permissions and needs no checkout of the PR, App registration, Docker or model. Push runs inspect the tip commit only. GitHub Actions usage limits apply.

For an offline terminal review after installing AKUMA, run `git diff | akuma lens` or `akuma lens examples/inclusive.diff --json`.


[Set up the local GitHub App](docs/GITHUB_APP.md) for automatic PR reviews, inline suggestions and opt-in draft fixes.

[Watch local edits or enable push and pull request checks](docs/AUTOMATION.md). Use **Watch pushes** in Studio for the selected GitHub branch. See [dependency-aware workspaces](docs/WORKSPACE.md) for offline builds with prepared images.

## Local code review

[Run the five-language lab](docs/LAB.md#automatic-repair-pr-review-and-repository-wide-runs) with the Docker images built locally. Select a checkout in Studio or use the commands below. Replace the sample paths with your checkout.

    akuma studio --module-root ./checkout
    akuma monorepo ./checkout --out suites.json
    akuma repair-module ./checkout/service --language go
    akuma judge --language typescript --base ./before --head ./after

The lab returns proposed diffs for review. The original Python repair flow and its approval steps are documented separately below. [Browser testing](docs/LAB.md#authenticated-browser-journeys) supports disposable bearer and cookie sessions.

## CLI and developer setup

Clone the development branch, then work in its root.

    git clone -b feat/akuma-v0.1 https://github.com/AmalBajpayee09/Akuma.git
    cd Akuma

Create and activate a virtual environment.

Linux

    python3 -m venv .venv
    source .venv/bin/activate

Windows PowerShell (Python 3.12 suite tested on a GitHub Windows runner)

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1

Then run

    python -m pip install .
    akuma doctor
    akuma scan --repo examples/python --json
    akuma test --repo examples/python --trusted-local
    akuma test --repo examples/node --trusted-local
    akuma report --run-id RUN_ID --format html > report.html
    python -m pytest -q

The Python example deliberately exits 1. A basket worth exactly 500 should get free shipping. The below-threshold case passes. Copy the desired run_id from the JSON into the report command. Node and npm are required for the TAP example and integration tests.

## Alternative single-project dashboard

    akuma serve --repo examples/python --trusted-local --candidate examples/inclusive.diff

Visit [the local dashboard](http://127.0.0.1:8765), paste the temporary token
shown by the server and click **Verify patch**. The original boundary test
fails, then the candidate passes two regression checks and three extra probes.
Open the diff, inspect the timeline and save the JSON. **Run tests** runs
the untouched source, which should still fail. Stop the server with Ctrl+C.
Omit both flags after the repository path for read-only access.

For an MCP client use `akuma mcp --repo examples/python` over stdio.
See [HTTP, MCP and SDK contracts](docs/INTERFACES.md), [benchmark](docs/BENCHMARK.md),
[feature status](docs/FEATURE_MATRIX.md) and [release checklist](docs/RELEASE.md).

## Trust and limitations

Only use --trusted-local on code you trust completely. Tests, plugins, package scripts and Git filters can execute with your privileges. A scratch copy protects against accidental edits only. Without an execution flag the test command records a blocked run. Review [SECURITY.md](SECURITY.md) before enabling Docker.

Run akuma init --repo PATH once to create akuma.json without overwriting existing files. Defaults are 12 model steps, 3 repair attempts, 120 seconds per command and 1800 seconds per run. The default all suite selects all detected adapters. The unit suite excludes pytest API and browser markers. The run command uses the same service. Goals contribute to the configuration hash only. The reviewed CLI candidate workflow uses the contract below.

The scanner copies indexed Python, JS/TS and selected manifests only. No hidden files, dependencies, data fixtures or automatic installs. Use self-contained examples. Arbitrary projects may need assets missing from the snapshot. PASSED applies only to reported checks. Always inspect counts. Reports support json, html and markdown. Set AKUMA_HOME to an owner-only folder outside your project or use ~/.akuma. Delete that folder when idle to erase all local history. Keep reports private.

Exit codes are 0 for command success, 1 for test failure, 2 for invalid input, 3 for blocked or inconclusive execution and 130 for interrupted execution. Querying a saved failed run returns 0 if retrieval succeeds.

## Optional provider

    akuma generate --provider ollama --model MODEL --requirement "Test that ships_free accepts 500"
    akuma coverage coverage.json

Supply an installed local model at loopback port 11434. For cloud use, explicitly choose --provider openai and configure AKUMA_CHAT_URL with your trusted full HTTPS chat completions endpoint and AKUMA_API_KEY through a secret manager. Only enter public requirements. The provider receives the supplied text. Drafts are untrusted JSON for review and are never executed. Coverage imports existing coverage.py JSON totals.

See [feature status](docs/FEATURE_MATRIX.md), [progress](docs/PROGRESS.md) and [design](docs/DECISIONS.md).

## Verify an inclusive boundary fix

Run from the Git clone on Linux with the virtual environment active. Keep output files outside examples/python.

    akuma run --repo examples/python --trusted-local --mode repair --candidate examples/inclusive.diff

The supplied diff is a reviewed example. The first two executions should fail at 500. A scratch-only edit changes the comparator. Both original tests must then pass. A fresh copy runs both tests again alongside three independent probes derived from the function docstring. The original checkout keeps its defect. A VERIFIED verdict describes this observed evidence only. Use the printed run_id below.

    akuma debug --run-id RUN_ID
    akuma verify --run-id RUN_ID
    akuma capsule export --run-id RUN_ID --out proof.zip
    akuma capsule replay proof.zip --repo examples/python --trusted-local

Verify checks stored evidence. Replay executes a new run and compares outcomes. Use a new archive name. A matching replay exits 0 even when replaying a reproduced failing baseline. Use --reproduce instead of --mode repair and --candidate to capture only a failure.

**Scope.** Reproduction requires an explicitly trusted clean Git directory fully represented by the scanner. Every indexed file must match a Git blob byte for byte. Use LF checkouts. Repair currently supports one directly imported Python function with a single integer comparison, a docstring ending in “from N inclusive.” and an unambiguous failing assertion. The only accepted patch is the exact zero-context unified diff replacing > with >= at the same threshold. Other shapes are rejected or require review. No patch is applied to the source checkout. The oracle blocks skips, missing test IDs, regressions and changed protected files.

For experimental model proposals replace --candidate examples/inclusive.diff with --provider ollama --model MODEL or explicitly configure the cloud provider described above. Only the numeric bound and predicate are supplied. A model may propose a comparison operator within budget. The live Ollama check uses qwen2.5-coder:1.5b. Cloud inference remains unverified. No provider is required for the reviewed example.

**Quick selection.** For trusted Python projects, `akuma test --repo PATH --trusted-local --base COMMIT_SHA` follows transitive imports on a clean checkout. Unmapped changes and several ambiguous patterns trigger full regression. Static analysis can miss runtime dependencies. Repair always runs full regression.

## Optional web example

On Linux in the activated environment, install the optional dependencies and browser explicitly.

    python -m pip install ".[browser]"
    PLAYWRIGHT_BROWSERS_PATH=0 python -m playwright install chromium --only-shell
    akuma test --repo examples/web --trusted-local

This pytest fixture starts a temporary loopback server. Three HTTP checks cover 499, 500 and invalid input. A headless Chromium click checks the displayed quote. This example requires browser system libraries. Use --suite api or --suite browser to select the corresponding pytest marker.
These selectors run existing marked tests. There is no general-purpose URL driver.
To exercise the dashboard run python scripts/check_dashboard.py from the clone.

## Troubleshooting

- If repair is blocked, check git status, the selected root and the candidate path.
  Generated files inside the fixture can make it dirty. Keep AKUMA_HOME outside it.
- A missing run usually means a different absolute project path or evidence directory.
  A modified artifact is also rejected. Create new evidence instead of editing it.
- If Chromium cannot launch, install the pinned headless shell and its required OS
  libraries. The API-only fixture runs without the browser extra.
- If the dashboard refuses the connection, use 127.0.0.1 with the exact port and
  the token from this server process. Reloading clears the in-memory token.

## Isolated Python repairs

See [runtime validation](docs/RUNTIME_VALIDATION.md) for Docker setup, two historical cases, evidence and limits. The model selects a bounded patch across up to three modules. Docker replay uses the saved patch without inference. Review the resulting diff before applying it. Original files remain unchanged.

For the local AI route, install Ollama, start its loopback service and run the following on a disposable Linux Docker host. No vendor key is needed.

    ollama pull qwen2.5-coder:1.5b
    docker build -t akuma-runner:local containers
    python scripts/isolation.py
    python scripts/linked.py

GitHub Actions starts its own temporary service. It shuts down when the job ends. For optional vendor hosting, AKUMA_CHAT_URL means the vendor's HTTPS chat completions URL and AKUMA_API_KEY means a key issued by that vendor. Pass the vendor's model ID with --model. Keep credentials out of code and logs.

## License

Original Akuma code is distributed under the [MIT license](LICENSE). Third-party projects retain their own licenses.
