# Current support
| Status | Capability | Boundary |
| --- | --- | --- |
| Working locally | doctor, init, scan, Git HEAD and dirty status | Git requires trust and scopes status to the selected directory |
| Working locally | trusted-local pytest and Node TAP, timeout, triage, JSON/HTML/Markdown, SQLite and JSONL | Self-contained fixtures, flat TAP, assertion signatures, full detected suites |
| Working locally | coverage.py totals, JUnit cross-check, hash validation | Existing JSON, pytest-generated XML |
| Hosted validation | Linux Docker and Ollama | See [runtime checks](RUNTIME_VALIDATION.md). HTTPS tested on hosted Qwen. External vendors unverified |
| Working | GitHub branch publication and Actions | Ubuntu, Python 3.11 and 3.12 |
| Working locally | Pinned reproduction, reviewed candidate, verifier, three probes and capsule replay | Self-contained trusted Python fixture with an inclusive lower bound |
| Working locally | Loopback HTTP and Playwright demo | Pytest example only, installed Chromium headless shell |
| Experimental | Diff selection and model-proposed operators | Up to three comparison edits or a direct call swap and helper predicate |
| Hosted validation | Docker capsule replay | External specification, pinned image, original snapshot and verified candidate required |
| Hosted validation | Windows Python 3.12 and Node 24 | Windows Docker Desktop untested |
| Working locally | Authenticated loopback API, run explorer, cancellation, MCP stdio | One selected project, execution opt-in, no arbitrary commands |
| Working locally | v1 report plugins and Python SDK | Explicit trusted registration, no dynamic discovery |
| Working locally | --suite api and --suite browser | Existing pytest markers, browser extra required for Chromium |
| Working locally | Synthetic benchmark | One distinct inclusive-bound fixture, three rejection controls |
| Planned | Generic OpenAPI and browser agents, distributed debugging, broad repair | No release claim |
| Local Studio | GitHub CLI login, default branch selection and Docker runs | Python subset. GitHub archive read tested live. Interactive account consent requires the operator |
| Local Studio | Live run log, download, model-free replay, shareable PNG | Browser tested on the sample. Session-specific approval |
| Local Studio | Review and publish a new branch and draft PR | Simulated write tests. Requires a successful replay and explicit operator confirmation |

## Verification and integrations · 29 December 2026

| Capability | Validated scope | Remaining boundary |
| --- | --- | --- |
| Offline verification and replay | Shared CLI and capsule consistency checks cover the recorded baseline, inventory, verification output and 3, 6 or 9 challenger probes. Replay derives the probes from the pinned source and contract. | Archives are unsigned. A matching digest alone does not establish who produced the evidence. |
| [GitHub automation](GITHUB_APP.md) | Local polling, signed event tests, scoped reviews, inline suggestions and opt-in draft payloads. Docker rehearsal used simulated GitHub writes. | Owner installation and live publication remain unverified. |
| [Five-language lab](LAB.md) | Bounded module repairs, comparisons and selected historical regressions. | No general-purpose repair guarantee. |
| [Offline dependencies](WORKSPACE.md) | Public Python, Node, Maven and Gradle fixtures plus a disposable authenticated npm registry. | Organization-specific infrastructure remains untested. |
| VS Code | Node and Electron suites passed separately on the pinned source. Counts overlap. | Extension marketplace and every OS combination remain outside the tested scope. |
| Kubernetes | Full checkout inspected. Root and staging runs have package-level results. | Enterprise gate open after timeout and failing packages. No privileged live cluster was used. |
