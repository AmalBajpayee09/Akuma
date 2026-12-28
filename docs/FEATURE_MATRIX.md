# Current support
| Status | Capability | Boundary |
| --- | --- | --- |
| Working locally | doctor, init, scan, Git HEAD and dirty status | Git requires trust and scopes status to the selected directory |
| Working locally | trusted-local pytest and Node TAP, timeout, triage, JSON/HTML/Markdown, SQLite and JSONL | Self-contained fixtures, flat TAP, assertion signatures, full detected suites |
| Working locally | coverage.py totals, JUnit cross-check, hash validation | Existing JSON, pytest-generated XML |
| Experimental | Docker, Ollama, OpenAI-compatible drafts | Policy and transport tests only |
| Working | GitHub branch publication and Actions | Ubuntu, Python 3.11 and 3.12 |
| Working locally | Pinned reproduction, reviewed candidate, verifier, three probes and capsule replay | Self-contained trusted Python fixture with an inclusive lower bound |
| Working locally | Loopback HTTP and Playwright demo | Pytest example only, installed Chromium headless shell |
| Experimental | Diff selection and model-proposed operators | Flat direct imports, simulated model transport |
| Pending | Windows, live Docker and live provider checks | Requires external validation |
| Working locally | Authenticated loopback API, run explorer, cancellation, MCP stdio | One selected project, execution opt-in, no arbitrary commands |
| Working locally | v1 report plugins and Python SDK | Explicit trusted registration, no dynamic discovery |
| Working locally | --suite api and --suite browser | Existing pytest markers, browser extra required for Chromium |
| Working locally | Synthetic benchmark | One distinct inclusive-bound fixture, three rejection controls |
| Planned | Generic OpenAPI and browser agents, distributed debugging, broad repair | No release claim |
