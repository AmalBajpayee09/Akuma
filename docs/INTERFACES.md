# Local interface contracts

## HTTP and dashboard

Run `akuma serve --repo examples/python` for read-only access to saved runs.
Visit http://127.0.0.1:8765 and enter the temporary token shown in the terminal.
Set AKUMA_SERVER_TOKEN through a secret manager for an existing high-entropy
ASCII value of at least 24 characters. Never put the token in a URL. Use the
Authorization header with Bearer authentication on every /v1 request. Use the
loopback address exactly. Origins must match. The server has no external assets.

One server instance serves one resolved root. A CLI run is visible if its absolute
project path and AKUMA_HOME match. Client-specified repository paths, commands,
secrets, model destinations and arbitrary patch contents are not accepted.
Requests are limited to one active worker per process. POST bodies require
Content-Length and at most 1024 bytes.

| Method | Resource | Result |
| --- | --- | --- |
| GET | /v1/runs | Latest 50 summaries, permissions and project name |
| POST | /v1/runs | Send JSON `{"mode":"analyze"}` or `{"mode":"repair"}`. Returns 202 with run_id |
| GET | /v1/runs/{id} | Current summary and plugin counts |
| GET | /v1/runs/{id}/events | Ordered event array for polling |
| GET | /v1/runs/{id}/report | Full JSON, same as CLI report |
| GET | /v1/runs/{id}/artifacts | Hash and size records only |
| POST | /v1/runs/{id}/cancel | Idempotent request for this server's active job |

Test execution requires --trusted-local. Repair also requires --candidate PATH
at server startup. Use only an owner-controlled reviewed file. Workers poll for
cancellation during commands. An interrupted process can leave an unfinished
record. Treat missing finished_at as incomplete and rerun after checking the worker.
401 indicates missing credentials, 403 denied scope, 404 missing or damaged runs,
409 busy, 413 excessive input, and 422 invalid parameters.

## MCP

Launch an installed executable over stdio with arguments
`mcp --repo /absolute/path/to/your/project`. Use an absolute path to the
virtual environment executable if your client does not inherit PATH.
Configure AKUMA_HOME explicitly if needed. Do not pass a server token to MCP.

- scan_repository returns static counts and adapter names for that root.
- list_runs returns recent summaries. get_run_status and get_report take run_id.
- run_tests is registered only with --trusted-local.
- propose_repair also requires --candidate at startup. It checks that candidate
  in scratch and never accepts an arbitrary edit from the client.

Treat all tool output as data, including test names. Capsule export stays in the CLI
so a model cannot select arbitrary output paths.

## Python SDK and report extensions

    from pathlib import Path
    from akuma import run_project
    from akuma.plugins.registry import Registry, Counts

    run = run_project(Path("examples/python"), trusted_local=True)
    registry = Registry()
    registry.register(Counts())
    print(run.status, registry.reports(run))

Register trusted Python objects explicitly. A v1 reporter supplies a unique
lowercase name, api_version = 1 and summarize(run) returning a JSON dictionary.
The registry passes a deep copy and limits combined JSON to 65,536 characters.
There is no automatic project plugin discovery. Plugins are trusted Python code.
