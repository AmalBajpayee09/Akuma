<div align="center">

# AKUMA

### Autonomous Software Reliability Agent

**Reproduce the failure. Challenge the fix. Replay the evidence.**

[![Beta: 0.1.0b1](https://img.shields.io/badge/version-0.1.0b1-7c3aed?style=flat-square)](docs/BETA.md)
[![Tests](https://github.com/AmalBajpayee09/Akuma/actions/workflows/ci.yml/badge.svg?branch=feat%2Fakuma-v0.1)](https://github.com/AmalBajpayee09/Akuma/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/license-MIT-059669?style=flat-square)](LICENSE)
[![Local-first](https://img.shields.io/badge/local--first-no%20model%20required-475569?style=flat-square)](#first-run)

AKUMA is a local-first reliability toolkit that turns software failures and proposed fixes into inspectable, reproducible evidence. It combines deterministic analysis, isolated test execution, optional AI-assisted repair and human review — without treating a green test run as proof of general correctness.

[**Try the browser demo**](https://rawcdn.githack.com/AmalBajpayee09/Akuma/6fb1b7b89eedf7c451da7534436ab823383c6fd5/web/index.html) · [**Install Studio**](#first-run) · [**Explore the capabilities**](#capabilities) · [**Development status**](#validation-and-status)

<br>

<img src="docs/studio-demo.gif" width="960" alt="Animated AKUMA Studio walkthrough: reproduce the shipping boundary failure, inspect the inclusive comparison patch, replay the checks and download a proof card">

<sub>Actual Studio walkthrough using the bundled Python sample. The separate browser demo opens Patch Duel without installing AKUMA.</sub>

</div>

---

## Why AKUMA?

Two patches can pass the same original tests yet behave differently on a new input. For example, free shipping should apply to orders of ₹500 **or more**.

| Input | Intended behavior | Patch A: `total == 500` | Patch B: `total >= 500` |
| :--- | :--- | :---: | :---: |
| ₹499 | No free shipping | Pass | Pass |
| ₹500 | Free shipping | Pass | Pass |
| ₹501 | Free shipping | **Fail** | Pass |

AKUMA helps find that counterexample, turn it into a regression test, compare candidates under the same conditions and replay the observed outcome.

- **Evidence before confidence:** reproduce the failure and protect the original tests before evaluating a fix.
- **Local-first:** deterministic tools work without a paid model, API key or model service. AI is optional.
- **No silent edits:** repairs run against scratch snapshots. The source checkout remains unchanged.
- **Human in control:** inspect the proposed diff, evidence and limitations before applying or publishing a change.

## How it works

<p align="center">
  <img src="docs/reliability-flow.gif" width="960" alt="Animated reliability workflow: discover, reproduce, propose, verify and replay; rejected or inconclusive candidates return to investigation">
</p>

1. **Discover** — inventory a repository and map relevant files, dependencies and test suites.
2. **Reproduce** — establish a stable failing baseline with repeat executions and a pinned or hashed snapshot.
3. **Propose** — evaluate reviewed patches, deterministic candidates or optional bounded model proposals in scratch copies.
4. **Verify** — preserve original tests and configuration, compare test identities, run regression and independent checks where supported.
5. **Replay & review** — export a proof card, capsule or report, replay supported evidence and review before applying any edit.

A candidate may be verified, rejected, inconclusive or require further review. The available checks depend on the workflow; a verified result only describes observed behavior.

## Contents

- [Quick start](#first-run)
- [Capabilities](#capabilities)
- [Language support](#language-support)
- [Example workflows](#example-workflows)
- [Architecture](#architecture)
- [Integrations](#integrations)
- [Validation and status](#validation-and-status)
- [CLI and developer setup](#cli-and-developer-setup)
- [Security and limitations](#security-and-limitations)
- [Documentation and contributing](#documentation-and-contributing)

## First run

### Option 1 — Try it in the browser

[Open the offline browser demo](https://rawcdn.githack.com/AmalBajpayee09/Akuma/6fb1b7b89eedf7c451da7534436ab823383c6fd5/web/index.html). Compare shipping rules, find a disagreement, export a regression example or plan checks for a local folder. No installation, account or API key is needed. The browser tools analyze supported inputs locally; they do not execute your repository's tests.

### Option 2 — Launch AKUMA Studio

**Requirements:** Python 3.11+, Git and an internet connection for the initial installation. No Docker or AI model is needed for the bundled sample.

| Windows | Linux / macOS |
| :--- | :--- |
| [Download the source ZIP](https://github.com/AmalBajpayee09/Akuma/archive/refs/heads/feat/akuma-v0.1.zip), extract it and double-click `Start-Akuma.cmd`. | Clone the development branch and run the launcher below. |

```sh
git clone --branch feat/akuma-v0.1 --single-branch https://github.com/AmalBajpayee09/Akuma.git
cd Akuma
sh Start-Akuma.sh
```

The launchers install dependencies in a dedicated virtual environment and open Studio on loopback. Keep the terminal open and the private Studio link local.

1. Select **Run sample fix** to reproduce the failure at ₹500.
2. Inspect the reviewed change from `>` to `>=`.
3. Select **Replay fix**, then download the **Proof card** or evidence capsule.

To check installation without opening the browser, use `sh Start-Akuma.sh --check` or `Start-Akuma.cmd --check`.

For the five-language lab and real repository snapshots, see [Docker setup](docs/LAB.md) and the [security policy](SECURITY.md).

## Capabilities

| Area | What AKUMA provides | Guide |
| :--- | :--- | :--- |
| **Map a repository** | Run `akuma understand --repo .` for a read-only map of source files, framework signals, packages, possible routes and tests. | [Repository map](docs/UNDERSTAND.md) |
| **Plan and gate a change** | Use `akuma check` for discovery, `akuma api-check` for a local GET assertion and `akuma gate` to evaluate imported evidence against coverage and warning thresholds. | [Check and gates](docs/CHECK.md) |
| **Review code** | Diff Lens finds behavior-changing integer inputs in supported diffs; Patch Duel compares integer predicates offline. | [Diff Lens](docs/DIFF_LENS.md) · [Patch Duel](docs/PATCH_DUEL.md) |
| **Compare fixes** | Agent Battles evaluates 2–8 submitted Python patches against original tests and an independent rule; Code Duel compares complete Python files or same-base PRs. | [Battles and Code Duel](docs/BATTLES.md) |
| **Explain impact** | Behaviour Change Maps show fixed, regressed and unchanged checks, with before/after outcomes and counterexamples. | [Behaviour maps](docs/BEHAVIOR.md) |
| **Reproduce issues** | Turn supported Python assertions or explicit English expectations into tests, rerun failures and explore bounded repairs. | [Issue reproduction](docs/ISSUES.md) |
| **Repair code** | Deterministic comparison, boolean and arithmetic changes; coordinated multi-file proposals and optional Ollama-assisted edits. | [Lab](docs/LAB.md) · [Runtime validation](docs/RUNTIME_VALIDATION.md) |
| **Learn from repairs** | Opt-in local repair memory, bounded model retries and structural reuse after simple Python renames; reverify every match. | [Repair memory](docs/ISSUES.md#local-repair-memory) |
| **Trace affected tests** | Transitive static dependency paths for five languages, targeted execution and comparison with a full indexed module. | [What could break?](docs/AFFECTED.md) |
| **Monitor changes** | Test Center runs selected, changed and failed suites; Guard diagnoses linked packages, checks per-file rollback evidence and keeps the last 20 reports per workspace/language. | [Test Center](docs/TEST_CENTER.md) · [Guard](docs/GUARD.md) |
| **Investigate reliability** | Test the Tests (mutation analysis), Time Machine (historical regressions), Bug Passport (replayable failure evidence), Counterexample and PR Judge. | [Lab experiments](docs/LAB.md#four-additional-cli-experiments) |
| **Test browser journeys** | Ghost User runs reviewed journeys in desktop and mobile Chromium contexts, with optional disposable authenticated sessions and explicitly authorized actions. | [Browser journeys](docs/LAB.md#authenticated-browser-journeys) |
| **Run workspaces** | Standalone module checks, monorepo discovery and prepared dependency-backed offline workspace runs. | [Workspace verification](docs/WORKSPACE.md) · [Dependencies](docs/DEPENDENCIES.md) |
| **Automate reviews** | Read-only GitHub Action, GitHub App review and polling, saved-edit monitoring and opt-in replay-gated draft PR proposals. | [Automation](docs/AUTOMATION.md) · [GitHub App](docs/GITHUB_APP.md) |
| **Record evidence** | Run IDs, JSON/HTML/Markdown reports, SQLite snapshots, JSONL audit events, integrity checks and replay capsules. | [Interfaces](docs/INTERFACES.md) · [Benchmark](docs/BENCHMARK.md) |

### Language support

| Language | Standalone test runner | Affected-test analysis | Bounded module repair |
| :--- | :--- | :---: | :---: |
| Python | pytest | Yes — AST imports | Yes |
| JavaScript | Node test runner | Yes — imports / requires | Yes |
| TypeScript | Node test runner | Yes — imports / re-exports | Yes |
| Go | go test | Yes — module packages | Yes |
| Java | JUnit | Yes — type and package references | Yes |

The native Lab supports these five languages in prepared Docker images. Language support is **not** a guarantee of arbitrary framework builds, runtime dependency tracing or general-purpose repair. Python-specific workflows such as issue assertions and Agent Battles have their own narrower contracts. See [feature matrix](docs/FEATURE_MATRIX.md) and [affected-test limits](docs/AFFECTED.md).

## Example workflows

### 1. Review a patch before merging

Use [Diff Lens](https://github.com/AmalBajpayee09/Akuma/raw/refs/heads/feat/akuma-v0.1/src/akuma/interfaces/lens.html) in a browser, or from an installed CLI:

```sh
git diff | akuma lens
```

The tool finds a concrete input that flips a modeled comparison. A difference is a review signal, not automatically a defect. For offline predicate comparison, run `python scripts/build_duel.py` and open the generated HTML.

### 2. Reproduce an issue and compare fixes

After preparing the Python runner, open **Studio → Reproduce issue** or run:

```sh
docker build -t akuma-runner:local containers
akuma describe examples/python "Shipping should be free for orders of ₹500 or more."
```

AKUMA tests the supported expectation, identifies the matching function, reproduces failures and checks bounded candidates. Save the generated pytest file, report and any passing diff.

To compare two submitted patches against an independent rule:

```sh
akuma battle examples/python -c Inclusive=examples/inclusive.diff -c ExactOnly=examples/lab/incorrect.diff --rules examples/lab/shipping.json
```

Open **Agent Battles** for anonymous scoring, counterexamples and reveal controls. For before/after case outcomes, use **Lab → Arena → Map Patch A** or:

```sh
akuma impact examples/python examples/lab/incorrect.diff --rules examples/lab/shipping.json --out impact.json
```

This deliberately flawed patch fixes ₹500 and breaks ₹501. A finding exits 1 and saves evidence. See [Code Duel](docs/BATTLES.md#code-duel-with-complete-python-files) for full-file and same-base PR comparisons.

### 3. Find what your changes could break

```sh
akuma affected ./project -c src/cart.py
akuma studio --module-root ./project
```

Static planning requires neither Docker nor an AI model. In Studio, open **Test center → What could break?** to trace dependencies, run linked tests and compare with the full indexed suite. Build the appropriate runner to execute tests.

```sh
docker build -f containers/languages.Dockerfile -t akuma-languages:local containers
akuma affected ./frontend --language typescript -c src/cart.ts --compare
akuma monorepo ./project --out suites.json
```

### 4. Diagnose and monitor a workspace

```sh
akuma guard ./project
akuma guard ./project --action start --interval 5
akuma guard ./project --action history
akuma guard ./project --action stop
```

Guard checks linked packages against one snapshot and may find a scratch-only joint patch. It removes candidate edits file by file to report which original failures return. Background execution is opt-in; it continues after Studio closes until stopped. Use the same language option and project path for worker commands.

### 5. Optional AI-assisted repair

In the issue panel, enable **Ask local Ollama**. The model receives selected source and checks; AKUMA validates its bounded candidate in Docker, may retry with failing-test feedback and can remember local proposals if explicitly enabled.

```sh
ollama pull qwen2.5-coder:1.5b
akuma repair-module ./project --language python --model qwen2.5-coder:1.5b
```

Memory is opt-in and local; stored matches must pass fresh checks. Model output is never directly applied to the checkout. See [AI repair](docs/ISSUES.md#optional-local-ai-repair) and [local repair memory](docs/ISSUES.md#local-repair-memory).

## Architecture

AKUMA separates repository intelligence, candidate generation, execution and evidence verification.

```mermaid
flowchart TD
    UI["Studio / CLI / REST / MCP / GitHub"] --> CORE["Core service & workspace"]
    UI --> LAB["Reliability Lab"]
    CORE --> SCAN["Inventory & dependency intelligence"]
    LAB --> SCAN
    SCAN --> RUN["Controlled runners & test adapters"]
    RUN --> BASE["Baseline & failure evidence"]
    BASE --> FIX["Reviewed / deterministic / optional AI proposals"]
    FIX --> VERIFY["Scratch execution & verification"]
    VERIFY --> EVIDENCE["Reports, proof cards & replay capsules"]
    EVIDENCE --> REVIEW["Developer review"]
    VERIFY -->|Rejected or inconclusive| BASE
```

| Package | Responsibility |
| :--- | :--- |
| `src/akuma/core/` | Typed budgets, run orchestration and workspace coordination |
| `src/akuma/intelligence/` | Inventory, static dependency graphs and test selection |
| `src/akuma/runtime/`, `testing/` | Controlled execution, timeout/cancellation and native result parsing |
| `src/akuma/debugging/`, `repair/` | Stable reproduction, candidate generation and scratch edits |
| `src/akuma/verification/` | Frozen contracts, independent probes and regression verdicts |
| `src/akuma/evidence/` | Persistent runs, report integrity and capsule export/replay |
| `src/akuma/lab/` | Lens, Battles, issue repair, memory, Guard, workspaces and advanced experiments |
| `src/akuma/interfaces/` | Typer CLI, FastAPI, Studio, MCP and GitHub integration |
| `src/akuma/providers/`, `plugins/` | Optional inference boundary and explicit report extensions |
| `web/`, `editor/` | Offline browser tools and VS Code extension |

See [architecture decisions](docs/DECISIONS.md) and [interface contracts](docs/INTERFACES.md). The core run service is shared across the CLI, SDK, local API and MCP; some advanced Lab workflows maintain their own report formats.

## Integrations

| Interface | How to use |
| :--- | :--- |
| **Studio** | `akuma studio` — local operator UI, repository selection, live progress and review. [Guide](docs/STUDIO.md) |
| **CLI** | `akuma --help` — scanning, testing, debugging, reviewing and verification. |
| **REST & dashboard** | `akuma serve --repo examples/python` — authenticated loopback run explorer; read-only by default. |
| **MCP & Python SDK** | `akuma mcp --repo examples/python` — scoped stdio tools and shared structured reports. [Contracts](docs/INTERFACES.md) |
| **GitHub Action** | Copy the pinned, [read-only Diff Lens workflow](.github/workflows/diff-lens.yml) for PR and push summaries. No checkout of PR code, Docker or model required. |
| **GitHub App** | Signed events, local polling, review comments and opt-in draft PR workflows. Live App installation and publication are not yet verified. [Setup](docs/GITHUB_APP.md) |
| **VS Code** | AKUMA Diff Lens reviews a saved file against Git HEAD in a trusted workspace. [Extension guide](editor/README.md) |
| **Browser** | Offline Patch Duel, Diff Lens and workspace planner with 15 supported tool profiles. [First review](docs/FIRST_REVIEW.md) |

## Validation and status

**Current package: `0.1.0b1` (public beta preparation, not an officially published release).**

The [test selection audit](docs/IMPACT_AUDIT.md) caught both planted regressions in reduced and full runs. Selecting fewer files did not consistently reduce elapsed time. Static scans of Click and pytest recommended full suites.

Recorded development evidence at the beta checkpoint includes:

| Evidence | Recorded result |
| :--- | :--- |
| Python project test suite | 231 passing tests (existing TestClient warning) |
| Installation | Clean Linux launcher check, wheel/sdist builds and dependency check |
| Studio | Chromium sample verification, replay and downloads |
| Language lab | Selected checks for Python, JavaScript, TypeScript, Go and Java |
| Static review | Diff Lens examples from historical VS Code and Kubernetes PRs |
| Offline predicate benchmark | 3,136 synthetic cases checked against a brute-force oracle |
| Workspace planner | Synthetic 100,000-path scan; public VS Code and Kubernetes tree inspections |

These are recorded results, not promises about every repository or environment. The public diff and workspace benchmarks are **not** full upstream test-suite results. GitHub CI includes Linux and Windows checks; Windows Docker Desktop, full Kubernetes validation, general enterprise deployments and hostile multi-tenant execution remain unverified.

[CI runs](https://github.com/AmalBajpayee09/Akuma/actions) · [Public evidence](https://github.com/AmalBajpayee09/Akuma/actions/workflows/evidence.yml) · [Feature matrix](docs/FEATURE_MATRIX.md) · [Development history](docs/PROGRESS.md) · [Changelog](CHANGELOG.md) · [Release checklist](docs/RELEASE.md)

## CLI and developer setup

Clone the development branch and create an isolated Python environment:

```sh
git clone -b feat/akuma-v0.1 https://github.com/AmalBajpayee09/Akuma.git
cd Akuma
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
akuma doctor
akuma --version
```

On Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` before installation.

<details>
<summary><b>Run tests, generate reports and replay a verified fix</b></summary>

```sh
akuma scan --repo examples/python --json
akuma test --repo examples/python --trusted-local
akuma test --repo examples/node --trusted-local
akuma run --repo examples/python --trusted-local --mode repair --candidate examples/inclusive.diff
```

The original Python fixture intentionally exits 1; the supplied reviewed repair should pass its protected suite and independent probes. The exact clean-Git fixture contract is described in [runtime validation](docs/RUNTIME_VALIDATION.md). Use the printed run ID instead of `RUN_ID`:

```sh
akuma debug --run-id RUN_ID
akuma verify --run-id RUN_ID
akuma report --run-id RUN_ID --format html > report.html
akuma capsule export --run-id RUN_ID --out proof.zip
akuma capsule replay proof.zip --repo examples/python --trusted-local
```

Replay creates a fresh run; it does not apply the patch. Keep outputs and AKUMA_HOME outside the fixture. Use a new archive name. For a baseline-only reproduction use `--reproduce` instead of repair mode and candidate. For trusted clean Python projects, `akuma test --repo PATH --trusted-local --base COMMIT_SHA` can select affected tests; repair always runs full regression in the supported scope.

</details>

<details>
<summary><b>Developer checks and optional browser tests</b></summary>

```sh
python -m pytest -q
python -m pip check
python scripts/benchmark.py
```

The Node example and integration checks require Node and npm. To run the optional Chromium fixture on Linux:

```sh
python -m pip install ".[browser]"
PLAYWRIGHT_BROWSERS_PATH=0 python -m playwright install chromium --only-shell
akuma test --repo examples/web --trusted-local
python scripts/check_dashboard.py
```

The `--suite api` and `--suite browser` selectors run existing pytest markers, not generic API or browser agents. See the [release checklist](docs/RELEASE.md) for distribution checks.

</details>

<details>
<summary><b>Configuration, reporting and optional provider setup</b></summary>

- `akuma init --repo PATH` creates a configuration without overwriting an existing file. Default budget: 12 steps, 3 attempts, 120 seconds per command and 1800 seconds per run.
- Reports support JSON, HTML and Markdown; `akuma coverage coverage.json` imports existing coverage.py totals.
- `akuma generate --provider ollama --model MODEL --requirement "Test that ships_free accepts 500"` drafts a test for review without executing it.
- For the explicitly selected `openai` transport, configure a trusted HTTPS chat completions endpoint via `AKUMA_CHAT_URL`, and `AKUMA_API_KEY` through a secret manager. External vendor support is not generally verified.
- For the single-project dashboard use `akuma serve --repo examples/python --trusted-local --candidate examples/inclusive.diff` only with the trusted example; visit `http://127.0.0.1:8765` and enter the temporary token. Omit execution flags for read-only access.
- Core CLI exit codes: 0 success, 1 test failure, 2 invalid input, 3 blocked/inconclusive, 130 interruption. Some Lab commands use different exit-code contracts; check their guides.

</details>

## Security and limitations

AKUMA is designed for an explicitly trusted operator on a dedicated local machine, not arbitrary untrusted code or public multi-tenant hosting.

- Use `--trusted-local` only with code you completely trust; tests, Git filters and package scripts can execute with your privileges.
- Scratch copies protect against accidental changes, not malicious code execution. Use prepared containers on a disposable Linux Docker host for repository execution and read [SECURITY.md](SECURITY.md).
- Snapshot scanners and native runners have bounded source and dependency support. Runtime imports, configuration, custom build steps, external assets and generated sources may be missed.
- Tests and independent rules are evidence, not universal correctness guarantees. Partial or unstable runs cannot establish a verified result.
- Capsules are hash-checked but unsigned; review their contents before sharing.
- Keep tokens and private source out of public issues, logs and screenshots. Set AKUMA_HOME to a private directory outside the repository (default `~/.akuma`).
- Inspect proposed changes and replay evidence before applying or publishing a patch. No automatic deployment or merge approval is implied.

For troubleshooting installation, missing evidence, dirty snapshots and runtime settings, consult [Studio](docs/STUDIO.md), [runtime validation](docs/RUNTIME_VALIDATION.md) and [environment setup](docs/ENVIRONMENT.md).

## Documentation and contributing

| Getting started | Advanced | Project |
| :--- | :--- | :--- |
| [Beta notes](docs/BETA.md) | [Lab](docs/LAB.md) | [Contributing](CONTRIBUTING.md) |
| [Studio](docs/STUDIO.md) | [Evidence benchmark](docs/BENCHMARK.md) | [Development progress](docs/PROGRESS.md) |
| [First review](docs/FIRST_REVIEW.md) | [Automation](docs/AUTOMATION.md) | [Architecture decisions](docs/DECISIONS.md) |
| [Test Center](docs/TEST_CENTER.md) | [Dependency profiles](docs/DEPENDENCIES.md) | [Security](SECURITY.md) |
| [Affected tests](docs/AFFECTED.md) | [GitHub App](docs/GITHUB_APP.md) | [Release checklist](docs/RELEASE.md) |

[Report a reproducible issue](https://github.com/AmalBajpayee09/Akuma/issues) with the OS, version and a sanitized minimal example. Review the [contribution guide](CONTRIBUTING.md) and [code of conduct](CODE_OF_CONDUCT.md) before submitting changes.

### License

Original AKUMA code is distributed under the [MIT license](LICENSE). Third-party projects retain their respective licenses and notices; see [third-party inventory](docs/THIRD_PARTY.md).

<div align="center">

**Build confidence in a change, one reproducible check at a time.**

</div>
