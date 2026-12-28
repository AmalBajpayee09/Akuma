# Architecture
Typer calls the same Python service future transports will use. Use static AST and
manifest discovery, fixed adapter arguments and deterministic verdicts. Avoid Git
filters on untrusted scans. Prefer full regression until selection is proven.
No external agent code vendored. The owner approved MIT for the original Akuma code.

## Shared service and evidence

CLI and SDK call run_project. API and MCP bind one Workspace, which starts
the same run_project in a single worker and uses Store for authenticated or
process-scoped reads. The browser reads the API exclusively. All checks use
the same adapters and verdict functions. Evidence is scoped by the resolved
project path and run UUID. An append-only JSONL event file supplies the local
audit trail. SQLite holds run snapshots. Artifact contents are hash-checked
on report reads. Incomplete jobs cannot supply a final verified verdict.

Report extensions take copies of structured data. There is no agent framework,
remote database or hosted control plane. Git workflows are limited to development.
