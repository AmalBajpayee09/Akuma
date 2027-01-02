# 28 December 2026 · Day 1
Started around 23:01 IST. Empty origin confirmed. Added typed models, budgets,
provider protocol, CLI, CI and source inventory. Next gate is real fixture execution.

1507028 passed two tests and CLI help. Push blocked by missing HTTPS authentication.
Second milestone ran five tests including real pytest exit 1, Node TAP, timeout,
redaction and Docker argv policy. Docker runtime remains untested. Next wire persisted runs.

7888958 push failed with the same authentication error. Integrated shared analysis,
SQLite, JSONL, hash-checked results and reports. Nine tests passed, including cancellation,
log suppression, invalid config and rejection of tampered results.

c852531 push failed with missing HTTPS authentication. Added explicit review-only
test generation, coverage import, read-only container inputs, reporter cross-checks
and Git baseline tests. Transport tests use doubles. No real inference or Docker daemon.

a0c33ce push failed with missing HTTPS authentication. Local fresh clone and venv
passed pip install ., pip check, CLI help and all 14 tests. Python fixture returned 1
with test_boundary failing at line 5 and test_below passing. Saved report matched
the CLI JSON. Flat Node TAP returned 0 with one passing test. Nested project SHA
was missing in that smoke run. Fixed scoped Git detection and added a regression.
All 15 tests passed locally. No models, cloud charges, Docker, Windows or hosted CI tested.

## GitHub checkpoint · 28 December

The GitHub connector published all five milestones on feat/akuma-v0.1 after
initializing the empty branch with AGENTS.md. Terminal HTTPS authentication
remained unavailable. Each remote commit was fetched and compared to the
tested local tree with git diff --exit-code. All five comparisons were clean.

| Original local commit | GitHub commit |
| --- | --- |
| 1507028 | 3bf473a |
| 7888958 | c4a6938 |
| c852531 | 33e1884 |
| a0c33ce | 0192fb0 |
| ff73aca | 5b07f60 |

The first local history remains on checkpoint/day1-local. The working branch
now tracks origin/feat/akuma-v0.1. All 15 tests passed again at 5b07f60.
GitHub Actions completed successfully on all five milestone commits.

## Resume

Use the GitHub branch as the starting point. The Day 1 bundle predates publication.
Do not push the old bundle history over the GitHub branch.

    git clone -b feat/akuma-v0.1 https://github.com/AmalBajpayee09/Akuma.git
    cd Akuma
    python -m pip install .
    python -m pytest -q
    akuma test --repo examples/python --trusted-local

Start A05 by reproducing the same assertion twice on a pinned clean revision.
Then implement scratch patch policy and independent verification. No repair
or release claim yet.

## Day 2 work started early · 28 December 2026 IST

A05 on 9fdb033 reproduced test_boundary twice with the same assertion signature
and a passing test_below. Added tracked-byte checks, repeat execution, environment
fingerprints, classification and import-based localization. 17 tests passed.
Run akuma run --repo examples/python --trusted-local --reproduce, then
akuma debug --run-id ID. A reproduced original still exits 1.

ced69af published and fetched with identical tree. A06–A08 add narrow Python
inclusive-bound repair from a reviewed diff or an explicitly selected provider.
The original and repeat returned 1, regression and challenger returned 0, with
two original and three held-out checks. Original source remained unchanged.
Provider retry test used a double. Live inference still untested.

e9bc485 and ced69af both passed hosted CI and match the local branch history.
A09 added bounded export and replay. 28 tests passed locally. At e9bc485 the
working CLI exported verified run c9dca61084d549869504c4dc317ff67a and replay
b21225363c0d44e2b847f377b9824289 matched all four execution phases.
Tests rejected modified files, unexpected paths and a different commit.

359de4a was verified against the staged tree and passed hosted CI. Added opt-in
direct-import selection and full-suite fallback. Local suite passed 29 tests.
The initial browser run exposed an unavailable system Chromium binary. After
installing Playwright's own headless shell the four web checks passed through
akuma test --repo examples/web --trusted-local. The optional web example runs
separately from the default test suite.

### Next checkpoint
Use the latest GitHub branch and README Day 2 commands. Re-export capsules after
a revision or recorder change. A05–A09 have local evidence for the narrow reviewed
fixture. Keep live model and isolation checks experimental. Continue with the
shared API, dashboard and MCP consistency gate A13, followed by A14 and the
release checklist. Do not publish a tag without approval.
## Day 3 · 28 December 2026 IST

Resumed from 9cf13ed. Added single-repo services, token and origin checks,
single active job per server, process cancellation, scoped history, CLI tools,
an explicit v1 report extension registry and official MCP stdio server.

a48a36c passed hosted CI and 33 local tests. CLI JSON, authenticated REST and
official MCP stdio returned identical evidence. The first Playwright dashboard
check exposed a transient FAILED state during successful repair. Persisted
in-flight runs now remain RUNNING until finished_at. Browser checks covered
a live repair, JSON download equality, a fresh failing test run, switching
history, and a 390px viewport.

b338f59 matches the fetched dashboard milestone. The installed wheel passed
pip check and 34 tests in a clean venv. Benchmark results in docs/BENCHMARK.md
cover one reviewed Python edit and three rejected inputs. API and browser
selection now uses fixed pytest markers. Full regression remains mandatory
during reproduction and repair.

c6ef983, b338f59 and a48a36c passed GitHub Actions. 35 local tests passed
with one Starlette test-client deprecation warning. A fresh GitHub clone of
c6ef983 built a wheel and sdist. The installed wheel passed pip check, verified
84eb30a74a9244f2b44743f3d653c350 and replayed 03baa5d85efd478bbe2792b30f1a93ec.
The clone remained clean. The optional Chromium run passed one browser check.
The API marker selected three contract checks. CI now retains JUnit for seven days.

### Handoff
Resume from the remote feature branch. Review docs/RELEASE.md before any release
work. A13 and A14 have fixture evidence. Pending checks are Windows, live Docker
isolation, real model inference and licensing. Do not overwrite newer GitHub
history with an older ZIP. No public release, tag or license has been issued.

## Runtime validation · 28 December 2026 IST

Resumed at 6379840. The local environment has no Docker daemon, Windows host or
configured LLM. Added a Linux container image recipe, runtime policy checks,
Ollama JSON schema output with measured token counters and a Windows CI job.
Live outcomes are pending the first hosted run.

62d30f3 passed the live Linux run in Actions 52357400600. Four Docker checks
and timeout cleanup passed. Ollama 0.11.10 with qwen2.5-coder:1.5b returned
a first-attempt verified edit on the bundled fixture, 47 input / 9 output
tokens. The separate Windows job had four inconclusive repair failures.
Canonicalized temporary paths and added diagnostics and a relative-path test.
The owner approved MIT for the original core. The built wheel contains the
matching license text and MIT metadata.

d8aabf8 passed the rerun on Windows (37 tests), Linux and live Docker/Ollama.
The new isolated repair path validates an external hash manifest and source
revision, localizes a reproduced assertion and limits the model to enumerated
single comparison edits. The external oracle supplies three held-out examples.
Hosted validation uses the pre-fix Boltons and Humanize revisions. No upstream
test code runs on the host. Only the selected files are evaluated.

## Live historical repairs · 29 December 2026 IST

fb12279 passed unit CI and Windows. A connection reset during Ollama startup
stopped the Linux validation before the historical tests. f719dc8 added bounded
startup retries and a required model digest. [Run 52359012679](https://github.com/AmalBajpayee09/Akuma/actions/runs/52359012679)
passed isolation, timeout cleanup, live fixture repair and two pinned historical
cases. Boltons passed 22 checks on attempt one. Humanize rejected one proposal
then passed six checks on attempt two. Counts include three extra probes each.
Local Python 3.12 and Windows each passed 39 tests with one test-client
deprecation warning. Linux 3.11 and 3.12 passed CI. See [results](RUNTIME_VALIDATION.md).

Resume from the latest feat/akuma-v0.1 head. Keep the scope to reviewed
examples and disposable hosts. Pending work includes independent isolation
review, broader repair coverage, Docker evidence replay, cloud provider
validation if enabled and release artifact review. MIT is approved. No release
tag or publication authorized.

### Multi-file verification · 29 December 2026 IST

Resumed at acb4aa6. Added coordinated Docker edits across up to three distinct
modules, three held-out probes per target and model-free Docker capsule replay.
The local suite passed 40 tests, including a rejected partial candidate, exact
replay and changed-oracle refusal. Static Jinja and Django manifest checks
passed. The larger hosted tests use deliberately seeded faults, pending CI.

### Release checks · 29 December 2026 IST

7522a4a passed hosted runtime run 52361250161. The coordinated Jinja edit
passed 453 regressions plus six probes. Django passed 47 plus three. Each
rejected the first proposal and passed model-free Docker capsule replay.
Both cases used seeded faults. Keep them separate from the historical cases.

pip-audit reported advisories on MCP 1.29.0 and pytest 8.4.2. Upgraded to
1.30.0 and 9.2.0 respectively. Repeat audits of the 45 Linux CPython 3.12
wheels and six Docker Python packages reported no known vulnerabilities.
Wheel and sdist passed strict Twine checks and the clean offline wheel install
passed pip check and doctor. CI now also checks HTTPS chat compatibility with
the hosted Qwen instance, hardened Docker flags and the Dockerfile.

### Linked repair · 29 December 2026 IST

3154037 passed strict distribution checks, Hadolint, Windows and the HTTPS
model step. Added opt-in follow_call for a positional argument swap coupled
to a comparison edit in the directly imported helper. The local suite passed
43 tests, including refusal of a partial diff. Live replay of this synthetic
integration scenario is part of the next runtime job.

### Source package verification · 29 December 2026 IST

08b0191 passed Linux CI, Windows, distribution checks and the linked Docker
repair step in [runtime validation](https://github.com/AmalBajpayee09/Akuma/actions/runs/52362518525).
A fresh GitHub clone at this revision built an installable wheel. All 43 tests
passed against that wheel. Chromium verified dashboard actions, mobile layout
and CLI evidence parity. Source distribution inspection found missing fixtures
and conftest.py. Added a manifest and a dedicated CI job. Rebuilt and passed
all 43 tests from the unpacked source archive, with one Starlette test-client
deprecation warning. Documentation links and benchmark counts were checked.

Resume from the latest remote feature branch. Keep public release on hold.
Current support covers a bounded developer preview. Independent human review,
broader generalization and any separately authorized external vendor validation
remain outside these results. No vendor credential or payment is needed for the
tested hosted Ollama path. No third-party edits or release tags were pushed.

### Studio GitHub connector · 29 December 2026 IST

Resumed at 2dc1b0d. Added GitHub CLI sign-in, repository pagination, bounded
commit snapshots and draft-only Git data writes. The connector checks base
revision, tree, file bytes and modes before publication. Tests cover unsafe
paths and simulated publication, including stale head refusal. A read-only
Actions job compares GitHub archive bytes against the workflow checkout.

### Studio dashboard and proof cards · 29 December 2026 IST

2f21567 passed Actions, including a live read-only GitHub archive comparison.
Added akuma studio with a private loopback link, a bundled shipping demo, a
GitHub repository picker, real progress polling, test and repair actions,
model-free replay, downloadable PNG proof cards and a draft review screen.
Desktop and 390 px Chromium checks passed against the installed wheel. The
API test with simulated GitHub, Docker and model transports refuses unverified,
changed and duplicate draft requests. No remote user PR was created.

### Onboarding · 29 December 2026 IST

4251d30 passed 51 local tests, Linux CI, Windows and the hosted Studio Docker
repair and replay step. Added real screenshots from the Chromium sample run,
a Windows installer/launcher for a trusted checkout, a launcher CI job and
a guide to authentication, optional sharing and publication safeguards.
The GitHub archive smoke uses read-only permissions. Real account sign-in
and draft submission were not performed. Resume from the remote branch tip.

### Local verification lab · 29 December 2026 IST

Resumed at 38e161a. Arena compares patches and directories with frozen checks.
Counterexample sweeps use explicit finite properties or examples and report the
smallest stable failure observed. Judge runs original and proposed suites against
both snapshots. No provider required. Tests caught an unterminated patch being
accepted, now refused. Historical Docker checks target Boltons PR 403 and a
Humanize revision pair. Hosted results pending.

### Studio Lab · 29 December 2026 IST

875a0e0 passed the test matrix and Docker lab run 52487258348. Boltons PR
403 demonstrated a new failing-then-passing test. Arena measured 19/21 to
21/21 on Boltons and 6/9 to 9/9 on Humanize. Focused snapshots only.
Added an authenticated Studio Lab dialog, anonymous public PR lookup,
JSON export and narrower test-evidence checks. The Chromium smoke passed
including invalid-URL handling, sample fix, replay and mobile navigation.

Windows validation found a temporary-directory alias mismatch in Lab.
Resolve the snapshot root before the containment check on every platform.

### Four CLI experiments · 29 December 2026 IST

Added first-parent regression tracing, comparison mutation testing, paired
failure/fix passports and offline Chromium journeys. Ghost checkout passed at
1366×768 and 390×844. A deliberately incorrect expectation failed at step 3
in both views. Expanded historical CI to replay the Boltons passport and
measure three comparison mutations. No release or upstream edits.

### Dashboard and dynamic browser checks · 29 December 2026 IST

Resumed at f4cc189. All seven Lab tools now have Studio controls. History
and app access are explicitly scoped at launch. The Studio browser smoke
passed including Ghost and JSON export. The live local app exposed a route
callback argument mismatch, fixed and retested at 1366×768 and 390×844.
Both runs loaded the page, JavaScript and price endpoint. The earlier Docker
run 52488480371 replayed a Boltons passport and found three surviving mutations.

### Multi-input rules and isolated language checks · 29 December 2026 IST

Added Python grid and explicit mixed-argument rules plus a separate offline
Docker image for JavaScript, TypeScript, Go and Java module verification.
The benchmark fetches pinned Kubernetes, VS Code, CPython, Lodash and
Apache Commons Lang revisions, enumerates each tree and runs focused suites
and failing controls. GitHub Actions executes Docker because this development
workspace has no Docker daemon. See the Local-first lab language job for evidence.

### Non-root language runner correction · 29 December 2026 IST

Run 52497085149 passed 73 CPython checks and detected the added failure.
The four new adapters returned inconclusive results. The private temporary
root was unreadable to the container UID. Mount only the readable input
child beneath a private parent and test these permissions and the read-only
mount. Preserve Kubernetes package identity with a minimal local go.mod so
its external tests can import the pinned set implementation.

### Authenticated journeys and structured inputs · 29 December 2026 IST

Resumed from 93355f0. Run 52497871870 verified 111 baseline checks across
five selected upstream modules and detected five negative controls.
Added opt-in single-origin bearer and cookie sessions and nested JSON
counterexamples. Local Chromium checks required authentication, passed
with both disposable sessions and recorded zero requests at a second origin.
No personal accounts, persistent browser profiles or external tokens used.

### Module repair, review and repository discovery · 29 December 2026 IST

Added language selection for Studio and CLI Judge, test-identity-aware
repair with a bounded local search, a scoped local checkout and monorepo
discovery. Added Docker checks for fixes and regressions in five languages,
a mixed workspace and all packages of Go x/sync. Results are recorded by
the cross-language job. The tests use controlled defects and do not submit
changes to any upstream project.

### Cross-language evidence · 29 December 2026 IST

At 076b238, Docker run 52500059740 found a tested patch in all five
controlled cases. Paired comparisons accepted all five fixes and blocked
their reversals. The mixed workspace passed 10 checks across five modules.
The pinned Go x/sync tree contained 22 tracked files and 10 Go test files.
All packages ran together with 31 passes, zero failures and zero skips.
These results do not cover a full Kubernetes or VS Code build. Added
five mocked archive/pinning tests and clarified the CLI and Studio docs.
Local suite passed 84 tests with one Starlette deprecation warning.

### Whole checkout runner · 29 December 2026 IST

Resumed at dd6a52c. Added offline workspace profiles for Python, Node
workspaces, vendored Go, Maven and Gradle using prebuilt local images.
The separate upstream workflow verifies full pinned Git blob inventories
before launching Kubernetes Go packages and the VS Code Node unit suite.
A full tree scan is not evidence that all upstream tests passed. Workload
results and setup failures remain visible in the dedicated workflow.

### Authenticated actions and checkout fidelity · 29 December 2026 IST

Tested an authenticated profile form in local Chromium at desktop and phone
sizes. Unapproved submissions were blocked. With POST /profile explicitly
enabled both writes succeeded. Bearer and cookie read checks still passed
without sending requests to the second origin. The VS Code checkout in
52526803768 differed from stored Git blobs. Restore exact pinned bytes
before comparing again and expose limited diagnostics on these public runs.

### Automatic checks and coordinated repair · 29 December 2026 IST

Added opt-in branch polling in Studio, a debounced source watcher, a
read-only push/PR template and an AKUMA workflow smoke project. Added
bounded coordinated repair proposals and optional local Ollama snippets
with test/config protections. The Docker benchmark now includes a three-file
checkout fault. Studio Chromium smoke passed. No external repository
settings, PR comments or source checkouts were changed.

### Native runner retries · 29 December 2026 IST

102 tests passed before pushing e8aa14f. The AKUMA review workflow started
on that push. Kubernetes run 52526803768 verified 26,242 Git blobs but ran
out of build space after recording 365 passing package lines. Retry with
a separate disposable Go build volume. VS Code run 52527629729 verified
7,795 blobs and transpiled 4,137 files but the Node runner needed version
metadata from a filtered config. Restore only its pinned public target.
Exercise four prebuilt dependency layouts with positive and negative controls.

### Multi-file TypeScript benchmark · 29 December 2026 IST

[Automatic review](https://github.com/AmalBajpayee09/Akuma/actions/runs/52528658839)
passed on a real push. The Windows, distribution and isolated runtime
checks passed in 52528658847. Extend joint proposals to boolean state
and arithmetic together. Add a controlled two-module VS Code experiment
and repeat authenticated Chromium checks on ephemeral runners.

### Offline controls and upstream environment · 29 December 2026 IST

[All four offline controls](https://github.com/AmalBajpayee09/Akuma/actions/runs/52529140487)
detected both working and failing fixtures. The [three-file checkout test](https://github.com/AmalBajpayee09/Akuma/actions/runs/52528658883)
passed only when all three changes were applied in the temporary candidate.
The first full Node run in 52529140347 reported 3,883 passing, 110 pending
and 2 failing. Match the pinned build's UTF-8 resource handling and supply a
disconnected adapter in the public benchmark. Playwright rejected the
Ubuntu 26 host during setup, so pin its job to Ubuntu 24.04.

### Verification checkpoint · 29 December 2026 IST

Local suite at 8bceb75 passed 103 tests. On GitHub all five triggered workflows
passed for this revision. Only VS Code was retried in the upstream workflow.
The Kubernetes attempt belongs to a separate run.

| Check | Observed result |
| --- | --- |
| [Push check](https://github.com/AmalBajpayee09/Akuma/actions/runs/52530348862) | Automatic workflow verified the sample in Docker. |
| [Offline dependencies](https://github.com/AmalBajpayee09/Akuma/actions/runs/52529140487) | Python wheels, npm workspace, Maven and Gradle each passed and detected a deliberate failure. No private registry was used. |
| [Chromium](https://github.com/AmalBajpayee09/Akuma/actions/runs/52530348897/job/162521882740) | Authenticated local form writes blocked by default and successful when explicitly allowed. Studio sample replay passed. |
| [Multi-file changes](https://github.com/AmalBajpayee09/Akuma/actions/runs/52530348897/job/162521882068) | Three Python files and two upstream VS Code modules repaired in separate seeded cases. Individual edits failed. Both joint patches passed. |
| [VS Code Node suite](https://github.com/AmalBajpayee09/Akuma/actions/runs/52530348885) | 7,795 Git blobs verified at fabdb6a. 4,137 TypeScript files transpiled. 3,885 tests passed, 110 pending and no failures. Excludes Electron, extensions and other upstream integration jobs. |
| [Runtime checks](https://github.com/AmalBajpayee09/Akuma/actions/runs/52530348838) | Windows, distribution, Docker isolation and local Ollama checks passed. |
| [Kubernetes Go workspace](https://github.com/AmalBajpayee09/Akuma/actions/runs/52529140347/job/162517777186) | FAIL at 70d3cc9. Verified 26,242 Git blobs including 2,529 test paths. The root and staging command finished in 1,436 seconds without an outer timeout. It reported 1,109 passing package lines and 130 FAIL markers including the final summary. |

The Kubernetes retry no longer reported storage exhaustion. Output indicated missing files, timed-out operations and refused connections. These aggregate markers cannot identify a root cause for each package. No live cluster was provided. The next checkpoint is to collect per-package evidence and separate service-dependent checks from hermetic failures. Keep the failure visible. No release tag or external changes were made to the upstream repositories.

### GitHub App worker · 29 December 2026 IST

Added signed deliveries and local polling, revision checks, inline review suggestions and separately enabled draft proposals. Eight focused tests passed with a temporary signing key and simulated GitHub API. The Docker rehearsal captures review and draft payloads locally. No production installation credentials or external PR writes were used.

### Historical Click validation · 29 December 2026 IST

111 tests passed at 05db044. Added a Python candidate for reads immediately before a new context binding. Compare a proposed repair with the original upstream implementation only after generating the candidate. Run forward and reverse comparisons using pinned Click revisions for PRs 2935, 3030 and 3079. The operator who designed the candidate inspected the upstream diff, so this is a regression benchmark, not a blind trial.

### Service-backed benchmark profiles · 29 December 2026 IST

[App rehearsal](https://github.com/AmalBajpayee09/Akuma/actions/runs/52554928084/job/162606723680)
passed with actual Docker tests and simulated remote writes. Added the etcd and Electron profiles and per-package counts that exclude the trailing FAIL summary. Native runner failures remain visible in Actions.

### Real regressions and private package rehearsal · 29 December 2026 IST

[Historical Click regressions](https://github.com/AmalBajpayee09/Akuma/actions/runs/52555548983) passed.
PR 2935 reproduced four failures. The first candidate restored the exact upstream file and all seven selected checks passed. PR 3030 changed three production files. The original failed two of five checks. PR 3079 failed one of two checks. Both upstream fixes passed all selected checks. All three reverse changes were blocked. Only 2935 tested candidate generation. Added an isolated private npm registry rehearsal with a throwaway build-only token.

### Guided setup · 29 December 2026 IST

Added a personal GitHub App manifest flow with a one-use local callback. Test registration used a simulated GitHub conversion response and checked state, replay protection, selective secret storage and local profile loading. The real owner must create and install the App in GitHub before live publication can be tested.

### Desktop runtime and registry · 29 December 2026 IST

[All five dependency jobs](https://github.com/AmalBajpayee09/Akuma/actions/runs/52556370997)
passed, including the authenticated private npm rehearsal. The first desktop run on the pinned VS Code tree reported 4,524 passing, 119 pending and four failures around storage initialization. Rebuild SQLite for Electron 32.2.6 and capture bounded diagnostics from this public fixture.

### Studio automation controls · 29 December 2026 IST

Added read-only local activity for the connected project and a permission-aware command generator. Chromium verified the read-only default and explicit Go review/draft choices. Polls filter completed heads before connecting to each PR, uncertain writes are held for inspection and partial inline changes are withheld.

### Enterprise runner retry · 29 December 2026 IST

[VS Code Electron](https://github.com/AmalBajpayee09/Akuma/actions/runs/52557205960)
passed 10,133 tests with 166 pending on the complete pinned checkout after rebuilding native SQLite. The earlier Node run and Electron suite overlap.
The [first etcd run](https://github.com/AmalBajpayee09/Akuma/actions/runs/52555885083/job/162610067637) exited with failures after about 28 minutes. Only 616 passing and 36 failing package names were visible before log truncation. Condense verbose output before the capture limit. Restore public test fixtures and provide an isolated network interface for the retry. Studio at ff6dc71 passed all four triggered workflows and 119 local tests.

### Kubernetes checkpoint · 29 December 2026 IST

The [service-backed root and staging run](https://github.com/AmalBajpayee09/Akuma/actions/runs/52562015656/job/162631424103)
verified 26,242 Git blobs. The 45-minute budget expired near test/list. Captured 679 distinct passing package names and 43 failing ones. The unparsed trailing line is excluded. Node E2E tests reported read-only cgroups and the kubeadm CLI package needed KUBEADM_PATH. Build the binary inside the sandbox for the continuation. Keep node isolation intact. Local tests passed 120 checks.

### Resumed worker checks · 29 December 2026 IST

Verified local and remote fd35950 matched before resuming. The continuation kept running in GitHub Actions. Fixed single-cycle polling so worker errors and cached blocked checks cannot silently exit with success. A passing default branch now reports PASS when draft mode is enabled. All 18 focused GitHub App tests passed, including error redaction and cached results.

### Staging service prerequisites · 29 December 2026 IST

The [continuation](https://github.com/AmalBajpayee09/Akuma/actions/runs/52571207263/job/162663485805)
finished without timeout with 495 passing and three failing packages. The CLI encountered an unexpanded version placeholder. Both API extension integration packages expected etcd on loopback. Match the v1.32.0 tag at 70d3cc9, verify the built version, start a disposable etcd and require a successful health check before running the same scope. All four workflows for 1da8460 passed and 126 local tests passed.

### A05–A09 evidence review · 29 December 2026 IST

Resumed at 391e4d4 with a clean tree matching origin/feat/akuma-v0.1.
The original ff73aca and its published equivalent 5b07f60 have identical trees.
No restore was needed. The [Kubernetes continuation](https://github.com/AmalBajpayee09/Akuma/actions/runs/52574501277/job/162674959107)
finished with 495 passing and three failing packages. Failures were kubeadm CLI,
API extensions integration and webhook authorizer metrics. Do not combine this
with the earlier partial run. Inspect the JSON report before retrying.

The CLI now uses the same verification path as capsule export, including the
recorded multi-target probe count. Repeated IDs cannot establish a reproduction.
Validate the frozen oracle against the recorded run and reconstruct its challenge
before replay. Added inconsistent-oracle tests that regenerate the outer manifest.
The Docker scale workflow also checks the installed CLI verifier.

Local checks used Linux x86_64, Python 3.12.16 and pytest 9.2.0.
The bundled fixture at 391e4d4 with the updated verifier reproduced 4/4 times.
The reviewed patch returned 1, 1, 0, 0 in 2,693 ms. All three invalid changes
were rejected. Export and fresh replay verified in 1,941 ms. This is one
synthetic case with no model calls. Chromium checked desktop actions, mobile
width, history and equality of the dashboard download with the CLI report.

    python -m pytest -q
    python scripts/benchmark.py
    PLAYWRIGHT_BROWSERS_PATH=0 python scripts/check_dashboard.py

For the next session compare HEAD with the GitHub feature branch first.
Use the real runtime validation job for Docker and model results. Keep the
external installation, Windows Docker and Kubernetes limits visible.

### Installed-wheel proof · 29 December 2026 IST

d68d76d passed 128 local tests. GitHub and local tips matched after push.
A fresh clone built a wheel with the system build backend after the workspace
venv lacked setuptools. The installed wheel verified the reviewed candidate,
rejected all three invalid controls and replayed the capsule. Clean locked
installation also passed in the [distribution job](https://github.com/AmalBajpayee09/Akuma/actions/runs/52577883768/job/162686797012).
Added an optional sample capsule export and a 14-day Actions artifact with its
matching benchmark report. See BENCHMARK.md for commands and limitations.

### Kubernetes failure isolation · 29 December 2026 IST

Resumed at aacb39c matching origin. Inspected the downloaded JSON from run
52574501277. Of the reported packages, 495 passed and three failed. The old
report dropped assertion details. Keep bounded Go diagnostics, supply kubeadm
with the pinned source revision, archive state and build timestamp, and run the
three failing packages serially with etcd. Require the exact package set and
stream terminator. This is a focused diagnostic, not a full-suite result.

    python scripts/whole.py kubernetes --services --remaining --focused

### GitHub App access check · 29 December 2026 IST

494ee30 passed 129 local tests and matched origin. Track the three-package
[focused job](https://github.com/AmalBajpayee09/Akuma/actions/runs/52580289067/job/162695151588)
separately from full workspace runs.

Added a read-only installation check before starting the worker. Studio's
Chromium smoke test confirmed the command stays read-only when both publication
options are selected. The GitHub read job uses the workflow token to exercise
the same three API reads. App authentication is covered by test doubles here.
No local installation profile or App key was available for a live App run.

    akuma github-app OWNER/REPO --check
    python scripts/check_studio.py

### Service diagnostic results · 29 December 2026 IST

cd32c26 passed 133 local tests, the Studio browser check and all four triggered
workflows. [Repository reads](https://github.com/AmalBajpayee09/Akuma/actions/runs/52580589845/job/162696207897)
succeeded with the workflow token. No installation writes were attempted.

The first [focused run](https://github.com/AmalBajpayee09/Akuma/actions/runs/52580289067/job/162695151588)
passed webhook metrics. Version tests no longer appeared among the failures.
Four kubeadm init tests failed on the isolated network. API extensions hit
Go's five-minute timeout. Preserve the isolation, record both causes and
allow 15 minutes per focused package without raising the overall limit.

### Focused retry outcome · 29 December 2026 IST

af33726 passed 134 local tests with one existing TestClient warning. The
[focused retry](https://github.com/AmalBajpayee09/Akuma/actions/runs/52582459864/job/162702641308)
finished the stream. API extensions integration and webhook authorizer passed.
The kubeadm CLI package failed four init tests because the isolated bridge has
no default route and kubeadm rejected 0.0.0.0. Keep this failure visible.
Do not add this 2/3 result to the earlier run or claim full Kubernetes coverage.
The remaining infrastructure work needs a test network with route discovery
and independently enforced egress isolation. No live App write was tested.

### Offline Diff Lens · 29 December 2026 IST

Resumed at fcdb63e matching origin. Added a standalone browser tool, Studio
entry point, Markdown notes, JSON vectors and explicit expected-behavior
selection for Python counterexample rules. See [Diff Lens](DIFF_LENS.md).
Local suite passed 134 tests with the existing TestClient warning. Offline
Chromium checked 3,136 comparison pairs, mobile width and downloads. Studio
opened the new tab successfully. Real PR text checks identified 0 for VS Code
246604 and 2 for Kubernetes 35274. The lab browser job checks the exported rule
in Docker. Keep the existing kubeadm networking and live App limits open.

### Automatic PR comparison evidence · 30 December 2026 IST

Resumed from 9a39df1 matching origin. Added file and stdin support to akuma
lens, bounded Markdown and JSON output, and comparison examples in the
existing opt-in App review. Reused the files response for repair suggestions.
Read the VS Code 246604 and Kubernetes 35274 diffs as text again. The CLI
reported quickDiffWidget.ts line 297 at 0 and disruption.go line 72 at 2.
The focused App and Lens suite passed 25 tests including 3,136 operator
combinations. Publication tests use simulated GitHub writes.

### Read-only GitHub Action · 30 December 2026 IST

b13368a passed 137 local tests and matched the feature branch. Added a
composite action using the Python standard library and gh on Ubuntu.
The PR path checks the event head and base against current metadata before
writing the job summary. Push checks inspect the tip commit only. Replayed
the two historical diffs and GitHub revision IDs through the PR report
function with local event data. No upstream code ran or comments were sent.

### Pinned workflow · 30 December 2026 IST

ccde059 passed 139 local tests. Its [hosted composite action](https://github.com/AmalBajpayee09/Akuma/actions/runs/52591931668/job/162735396672)
read the push tip and wrote the job summary with zero findings. Moved that
smoke job into a copyable pull_request and push workflow pinned to ccde059.
It requires no subject checkout. PR metadata was exercised through replay,
not a live App installation. No release or tag was created.

### Agent Battles engine · 30 December 2026 IST

Resumed from 967bd90 with matching tips. Added a Python patch comparison
command and Studio endpoint. A common rule and original cases are scored
separately. A missing or added case prevents qualification. Two focused
tests passed with the hand-written fixture, including a tie and a patch
that passed the existing test but failed at 4. The hosted historical job
compares a Boltons fix against a deliberately inert control.

### Blind review in Studio · 30 December 2026 IST

46e2a74 passed 141 tests locally. Added a shuffled Studio review with two
to eight paste or file inputs, labeled and anonymous views, pytest examples
and anonymous Markdown and JSON downloads. Chromium checked the form, entry
validation and 390-pixel width. The hosted browser job builds the Docker
image before testing the bundled shipping case. No AI agent accounts or
paid calls are involved. The example patches are hand-written.

[Boltons Docker evidence](https://github.com/AmalBajpayee09/Akuma/actions/runs/52594702807/job/162744929302)
confirmed both submissions passed 16/16 original tests. The upstream repair
passed 5/5 examples, the comment-only control 3/5. The smallest failing
example for the control was 1024.

### Behaviour Change Map engine · 30 December 2026 IST

Resumed at 3d87c85 with matching tips. Added single-patch impact analysis,
per-check transitions in Python Arena and Battles, and separate original and
proposed PR Judge maps. The two focused tests passed. The controlled patch
fixed input 3 and regressed at 4. Missing cases and incomplete runs remain
unverified. Added historical Docker assertions for Boltons PR 403.

### Interactive behaviour maps · 30 December 2026 IST

265d4df passed 143 local tests. Added clickable status tiles, a comparison
selector, filters, search, paging and per-input pytest examples. The local
Chromium smoke run used controlled response data to check the interaction
and mobile layout. The GitHub Lab job runs the same controls with Docker
against bundled patches. No change to non-Python verdicts or external writes.

[Historical Docker run](https://github.com/AmalBajpayee09/Akuma/actions/runs/52597513703/job/162754580587)
on selected Boltons PR 403 files and five extra examples recorded two
fixed checks, 19 still passing and zero regressions for the upstream fix.
The control retained two failures and 19 passes. These are checks, not
counts of distinct user journeys.

### GitHub issue reproduction · 30 December 2026 IST

Resumed at 0e8d876 matching the remote feature branch. Added read-only issue
lookup, generated pytest cases, pinned revision checks, a bounded comparison
repair search and reviewer-supplied diff verification. Eight focused tests
passed. A test initially compared equivalent diff text with different context
lines. It now compares the resulting source bytes. The historical Docker job
reads Boltons issue 750 at a selected historical revision and tests a separate
reviewer-written candidate. See ISSUES.md for supported input and limits.

### Studio issue workflow · 30 December 2026 IST

Confirmed c3d536e on origin after 151 local tests passed. Added the issue
form, optional revision and scope, shipping demonstration, evidence map
and separate test, diff and report downloads. Local Chromium smoke passed
including invalid inputs. The full browser repair and download checks
require Docker and run in the hosted lab.

[Hosted Docker run](https://github.com/AmalBajpayee09/Akuma/actions/runs/52610899718/job/162800566010)
read Boltons issue 750 and reproduced the failure for `boxes` on the
three-file revision in ISSUES.md. The reviewer-supplied fix took the
selected checks from 16/17 to 17/17. AKUMA did not generate this fix.

### English issue expectations · 30 December 2026 IST

Resumed at 7d98917, matching origin. Added deterministic English examples
for GitHub issue bodies and local `akuma describe` runs. The source index
uses Python syntax without importing repository modules. Ambiguous matches
stop before execution. Eighteen focused tests passed including the local
repair and simulated GitHub reads. Added a hosted Docker comparison against
a hand-written English paraphrase of the Boltons assertion.

### Studio English input · 30 December 2026 IST

Confirmed d9273e2 on origin after 161 local tests passed. Studio now accepts
a typed expectation for the selected Python project and shows the matched
file, line and check count. Local Chromium smoke passed including a vague
report rejection. The hosted browser test enters the shipping requirement,
checks the matched file and verifies all three downloads in Docker.

### Coordinated issue repairs · 30 December 2026 IST

Resumed from 5857df9, verified against origin. The issue runner now follows
simple Python calls and tests individual boundary edits before joining two
files. It records the call paths, failing checks, snapshots and repeat runs.
All 23 focused checks passed. A booking fixture required both edits. Other
checks blocked a joint proposal after changed test IDs, instability or a new
failure. The historical job now pairs Boltons PR 403's original source with
an intentionally faulty caller to distinguish the two faults.

### Studio two-file evidence · 30 December 2026 IST

Confirmed c962d5b on origin after 166 local tests passed. Added the bundled
booking example and a per-attempt view with possible call paths and failing
checks. Local Chromium smoke passed. The hosted browser test checks both
single-edit failures, the combined result and the downloaded JSON evidence.

### Local model context for issue repairs · 30 December 2026 IST

Verified 2ed3b17 against origin. Added opt-in Ollama proposals for issue
and describe commands. The request includes bounded, reachable function
bodies, examples and failing IDs. Only checked expression edits enter
the existing Docker evaluation. A mocked two-helper repair passed after
each single edit failed. The first fixture used an excluded filename,
so it was renamed to exercise filtering on an indexed but unrelated file.
All 21 focused tests passed. Added a separate live Qwen Docker test to
runtime validation for a caller and an arithmetic helper.

### Studio local inference controls · 30 December 2026 IST

Confirmed b15b5f5 on origin after 177 local tests passed. Added an
opt-in model control and results panel for Studio issue runs, plus
setup and privacy notes. Local Chromium checked the default-off state
and the disclosure shown when enabled. Added API checks for model
selection on the current project.

The first hosted Qwen run returned a schema-valid but rejected proposal.
No patch ran. For a single editable function the application now selects
the target itself and requests only an expression. Added safe rejection
diagnostics and a test for rejecting a call in that response.

### Arithmetic proposal constraints · 30 December 2026 IST

The live run for 4d7bb32 rejected an unsupported expression before execution.
For one eligible binary calculation, Ollama now selects among alternative
operators with unchanged operands. The schema and validation both restrict
the output. All selected proposals still require repeated Docker trials.

### Automatic local AI retries · 30 December 2026 IST

Resumed at c06fb7a matching origin. Added bounded failure feedback, per-round
evidence, duplicate detection and a shared four-trial limit. Seven focused
tests passed, including a simulated proposal fixing the reported example
but breaking an existing test, followed by a passing correction. The
runtime job now injects one wrong answer before live inference so a
first-round success cannot skip retry validation.

### Opt-in repository memory · 30 December 2026 IST

Verified 6f74840 against origin before editing. Added
local proposal history for Ollama issue and describe workflows. Repeated
runs require a fresh baseline, validated edits and independent verification.
Three focused tests passed for replay and deletion, isolation and malformed
data, and refusing a previously successful edit that now fails. Added
Studio controls and a hosted Docker replay check that denies inference
on the second run.

### Structural memory after Python renames · 30 December 2026 IST

Resumed at 719ae3a matching origin. Added repository-scoped expression
templates for one editable Python function and simple forwarding wrappers.
Exact matches take priority. Ambiguous templates and locally failed edits
are skipped. Six focused tests passed, including renamed parameters,
changed constants, different repositories and clearing templates.
Added a hosted Docker replay with renamed modules and new tests. That
replay blocks model calls to detect accidental inference.

### First release focus · 30 December 2026 IST

Verified 494d0d3 against origin. Built Patch Duel as a browser-local
comparison of two candidate predicates against a reviewer-defined rule.
Added replay import/export, review notes, pytest and AKUMA rule export.
The standalone bundle includes Diff Lens. Checked 3,136 compound examples,
offline Chromium interactions and the narrow layout. Deployed an owner-only
static preview. No public release, tag or package publication. The hosted
browser job also runs the generated checks against two controlled patches.

### Full-file Code Duel · 30 December 2026 IST

Resumed at 563be38 matching origin. Added a full-source bundle, Studio
import and blind scoring, plus CLI comparisons of same-base PRs or one
PR against a local replacement. The offline website prepares bundles and
displays imported results. Four focused tests passed including mocked PR
snapshots. Local browser checks passed for both UIs. Added hosted Docker
checks for a full-file duel and Boltons PR 403 versus a deliberately
incomplete replacement on selected files. No upstream changes or release.

### PR scale and public evidence · 30 December 2026 IST

Resumed at c3f38ba, verified against origin. Added paginated PR summaries,
test-path hints, cumulative limits and stale-page checks. Three targeted
tests passed. Found the expected flip in the final file of both the one-file
and 3,000-file synthetic runs. Added a read-only hosted replay for two
historical PRs. The reusable workflow pin advances after this commit.

### Editor, onboarding and public workspace checks · 30 December 2026 IST

Pinned the action to d7b8db8 after hosted benchmark 52746768309 passed
VS Code #246604 and Kubernetes #35274. The hosted synthetic run found
the final-file flip at 3,000 files in 44.96 ms excluding network time.
Added VSIX artifact and editor smoke workflow, browser-only checklist
for 15 tool profiles, interactive benchmark, first-run guide and static
Vercel configuration. Offline Chromium passed the folder picker,
checklist, benchmark, mobile and export checks. Local Node passed at
100,000 paths and the editor scanner found total = 500. The workspace
benchmark reads upstream trees only. No tag or package release.

### Website verification · 30 December 2026 IST

6fb1b7b matched origin. All seven static files matched the deployed free
GitHack CDN responses in job 163254211290. In a live browser, confirmed
the host's first-visit notice, four sample checks and 3,136/3,136 cases.
Verified the VS Code development host diagnostic and VSIX contents in
job 163254211202. Recorded both tree scans and PR examples in FIRST_REVIEW.
The first local run had one npm process killed, then the isolated check
and full rerun passed (193 tests, one existing Starlette warning). No
hosted repair service, Vercel deployment, tag or release.

### Test center · 30 December 2026 IST

Resumed at 1076eaf matching origin. Added Studio discovery, selected runs,
changed and failed retries, opt-in local watching and verified scratch
patches tied to failed module snapshots. Guarded missing test files and
reduced counts. Added JSON export, mobile check and static setup guide.
Local Chromium passed the Test center, Studio and website checks. Docker
is unavailable locally. Added hosted browser coverage for a changed
checkout and a mixed-language cache check using an injected VS Code error.
No tag, release or edits to upstream sources.

### Transitive Python test selection · 30 December 2026 IST

Resumed at 05ad438, matching origin. Added local import traversal,
changed-file baselines and explanations in Studio, plus akuma affected.
Snapshot checks guard execution. The optional Docker comparison reports
missed failures and drift against the full indexed Python suite. Git base
selection uses the graph for trusted analysis only. Thirteen focused
checks passed, including a nested Git regression and 1,000-test fanout.
Local Chromium checked two linked suites, export and a stale plan.
Hosted checks cover the shared-helper case, Boltons PR 403 with a control,
Django static analysis and a controlled Django subset. No tag or release.

### Five-language impact checks · 30 December 2026 IST

Resumed at ec80225 matching origin. Extended What could break? and
akuma affected to JavaScript, TypeScript, Go and Java. Added separate
Studio baselines, bounded dependency paths and Docker selection of
Node files, Go packages and JUnit classes. Compare repeated outcomes
by hashed native case ID. Unreliable identities disable case comparison.

Local suite passed 219 tests with one FastAPI deprecation warning.
Chromium checked mobile selection, separate baselines and plan reset.
Static planning on golang/sync fe3591bd linked 6 of 10 test files from
errgroup/errgroup.go, including semaphore. Docker is unavailable locally.
Hosted cross_live checks compare that module and four controls including
a seeded VS Code numbers.ts regression and a failure outside JS selection.
These are standalone module heuristics. No tag or release.

### Workspace diagnosis and background monitoring · 30 December 2026 IST

Started at bec50bf matching origin. Added akuma guard and Studio's Diagnose
workspace panel. A joint snapshot can produce a scratch diff after repeated
runs and per-file rollback checks. A separate opt-in process checks stable
saves. SQLite keeps the last 20 reports per path and language with recurring
failure evidence. No model, scheduled startup or checkout edits required.

Local validation passed 230 tests including 11 new Guard tests, with one
existing TestClient warning. Mobile Chromium checked navigation, worker
status and empty history. Wheel and sdist built, installed wheel status
smoke passed and pip check was clean. Hosted browser coverage adds Docker
verification of two linked Python packages, history and worker recovery.
Local Docker unavailable. Preview scope is documented in GUARD.md.
No tag, deployment, publication or release.

### Public beta preparation · 30 December 2026 IST

Resumed at 729a80c matching origin. Prepared version 0.1.0b1 with a CLI
version check, matching evidence and Studio label, launcher checks,
a workflow comparison, beta notes and changelog. Captured the bundled
Studio failure, reviewed patch and replay in a five-frame GIF.

Local results include 231 passing tests with the existing TestClient
warning, Chromium sample replay and downloads, a clean Linux launcher
installation, dependency check and wheel/sdist builds. The archive includes
both launchers and beta notes. No public release, deployment or tag.

### Cross-package dependency graph and transitive test impact analysis · 31 December 2026 IST

Development continued on `feat/akuma-v0.1` from the public beta
checkpoint `3610042`. Implemented cross-package dependency analysis
to improve selective testing in multi-package repositories.

#### Implementation

- Added `src/akuma/intelligence/packages.py` for package-level dependency
  graph construction and reverse dependency traversal.
- Implemented direct and transitive consumer detection using
  breadth-first traversal with cycle protection.
- Extended Python import resolution to support nested `src` layouts.
- Integrated package-level analysis with the existing Python,
  JavaScript, TypeScript, Go and Java dependency analyzers.
- Added automatic affected-package test selection while preserving
  the existing file-level selection workflow.
- Added conservative full-suite fallback for detected ambiguity,
  dynamic imports, missing inputs and selection budget violations.
- Added JSON evidence containing package identities, dependency
  relationships, changed packages, affected packages and test targets.

#### CLI and Studio integration

- Added `--packages` to the `akuma affected` command.
- Integrated package dependency analysis into Test Center →
  What could break?
- Added an option to include all tests in affected packages.
- Added dependency-to-consumer relationships and affected package
  counts to the Studio interface.
- Preserved snapshot validation and full-suite comparison support.

#### Demonstration

Added `examples/package-impact` containing four logical packages.

- `libs/rates` — shared tax calculation.
- `services/cart` — cart total calculation.
- `apps/shop` — dependent checkout tests.
- `apps/admin` — independent application tests.

A change to `libs/rates/tax.py` identifies three affected packages
through transitive dependency traversal. Package-level selection
includes two of the three available test files and excludes the
independent admin test.

Example command:

    akuma affected examples/package-impact -c libs/rates/tax.py --packages

#### Validation

- Existing regression suite — 231 tests passed.
- Added 8 package dependency graph tests.
- Focused dependency analysis suite — 32 tests passed, including
  the 8 new tests.
- Example project — 3 tests passed.
- Studio JavaScript syntax validation passed.
- Fresh source patch application and reverse application checks passed.
- Verified cyclic dependencies, nested Python source layouts,
  disconnected packages, ambiguous imports, selection limits,
  stale snapshot rejection and expanded comparison targets.

#### Remaining limitations

- Package boundaries currently use directory-based heuristics.
- Package-manager workspace aliases and independent dependency
  environments require additional resolution support.
- Automatic cross-package cache invalidation in Test Center watch
  mode remains pending.
- Live Docker validation of the new package selection workflow
  remains pending.
- Large-scale monorepo benchmarks and missed-regression measurements
  remain pending.

#### Development checkpoint

- Commit: `6937491`
- Branch: `feat/akuma-v0.1`
- Version: `0.1.0b1`
- Files changed: 15
- Insertions: 283
- Deletions: 17

No version bump, release tag, deployment or package publication
was performed.

#### Next development priorities

1. Manifest-aware package discovery and workspace alias resolution.
2. Cross-package watch-mode cache invalidation.
3. Test impact accuracy and execution savings benchmarks.
4. Root cause analysis with dependency-aware call paths.
5. Large monorepo and Docker-backed integration validation.

## 2027-01-01 — AKUMA Check (M1)

Added read-only planning, Python package impact and bounded ESLint JSON / JUnit XML imports. See [Check](CHECK.md). Linux Python 3.12 editable install: 259 tests passed across four workers, including 20 new tests. A real pytest JUnit export imported 20 records. Windows and Docker validation remain open.

## 2027-01-01 — API and browser checks (M2)

Based on the M1 patch confirmed at 39a76e1. Added explicit loopback GET
assertions, marker discovery and external API, browser JUnit and Ghost imports.
See [Check](CHECK.md). Linux Python 3.12 passed 271 tests with four warnings
across four workers. Separate checkout fixture passed three API cases and one
Chromium browser case. The standalone Ghost demo passed both viewport sizes
and Check imported both reports together. Node test failures now include
exit code, timeout flag and duration. Windows suite stability is still open.

## 2027-01-01 — Local quality gates (M3)

Based on the M2 patch reported pushed as d2b18a6. Added an offline gate with
test evidence, ESLint budgets, coverage.py line thresholds, Diff Lens witnesses,
Python impact advice and Markdown/JSON output. See [Check](CHECK.md).
Linux Python 3.12 passed 296 tests across four workers with four warnings.
The 25 focused tests covered 148/154 statements across the two new gate
modules. The sample pricing change identified 500 and returned exit 1 with
the comparison policy enabled. Windows M3 validation remains open.

## 2027-01-01 — Regression and selection audit (M4)

Based on the M3 patches reported pushed at 0cf48bb. Linux Python 3.12
passed 303 tests with four warnings across four workers. Both controlled
regressions were detected in selected and full runs. Elapsed times varied.
Click and pytest static scans recommended full suites. Repair controls and
fresh replay passed. Built wheel and sdist, checked installed dependencies
and ran web discovery from a fresh wheel environment. See the
[method and measurements](IMPACT_AUDIT.md). Windows reruns, Docker parity
and full third-party execution remain open.

## E1 — Repository intelligence

Built separately from the M4 snapshot reported at a13edf5. Release preparation
remains paused. Added the read-only understand CLI and Studio map, manifest
boundaries, workspace and alias resolution, framework signals and route hints.
See [scope and limits](UNDERSTAND.md). Linux Python 3.12 passed 323 tests
including 20 new cases with four TestClient warnings across four workers.
Chromium opened the map and exported the expected shop impact as JSON.
Windows E1 validation and remote synchronization remain pending.

## E2.1 · JavaScript test planning and JSON evidence

Added per-package Jest and Vitest suggestions and external report imports
for check and gate. Tested both runners with passing, skipped and deliberately
failing cases. No package installation or runner execution occurs during check.

## E2.2 · Python project discovery and pytest JSON

Added static Python project summaries and external pytest-json-report
imports to check and gate. Tested real assertion and fixture failures.
Coverage thresholds continue to use the existing coverage.py integration.

## E2.3 · Multi-language planning and external reports

Added advisory JVM, Go, Rust, CMake and .NET project discovery with Go JSON
and flat TRX imports for check and gate. Verified CTest JUnit output using
a local passing and failing pair. Go and TRX validation uses sample events.

## E2.4-A · Detection and local diagnostics

Added detect, project-aware doctor and node:test script recognition.
Preserved bare doctor JSON. Node version probing requires --versions.
No dependency installation or project test execution is performed.
