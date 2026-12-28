# Current support
| Status | Capability | Boundary |
| --- | --- | --- |
| Working locally | doctor, init, scan, Git HEAD and dirty status | Git requires trust and scopes status to the selected directory |
| Working locally | trusted-local pytest and Node TAP, timeout, triage, JSON/HTML/Markdown, SQLite and JSONL | Self-contained fixtures, flat TAP, assertion signatures, full detected suites |
| Working locally | coverage.py totals, JUnit cross-check, hash validation | Existing JSON, pytest-generated XML |
| Experimental | Docker, Ollama, OpenAI-compatible drafts | Policy and transport tests only |
| Pending | Windows, GitHub Actions, actual GitHub push | Requires external validation or authentication |
| Planned | Reproduction, candidate generation, verification, challenger and capsule | Day 2 |
| Planned | API, browser, dashboard, MCP, registry, benchmark and release | Day 2–3 |
