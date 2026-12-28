# Day 1 preflight
Linux x86_64 6.18.64, 9 visible CPUs, 9.7 GiB RAM, Python 3.12.16, Node 24.24.0,
Git 2.56.1. No Docker executable, Ollama or configured inference credentials.
No previous branch, files, CI or license. Environment Git identity Codex.
Git HTTPS requires the provided SSL_CERT_FILE bundle. gh is signed out.
Use python -m pytest -q. Windows and Docker Desktop checks outstanding.

Day 3 added the official MCP SDK, FastAPI and Playwright headless shell.
Linux x86_64 local validation uses Python 3.12.16 and Node 24.24.0.
The CLI environment still lacks Docker and a live model. Remote publication
uses the GitHub connector and verified Git fetches.

## Hosted checks after Day 3

Actions supplies Windows Python 3.12 and Node 24, plus a separate disposable
Linux Docker host with cgroup v2 and a loopback CPU Ollama server.
See [runtime results](RUNTIME_VALIDATION.md). Docker Desktop is untested.
