# Development security notes

Keep untrusted code out of trusted-local. Static scans avoid Git unless explicitly trusted.
Do not include sensitive data in paths, symbols, test names, fixtures or model inputs.
The runner suppresses raw stdout and stderr in storage, hashes pytest parameters
and filters common credential patterns. This cannot identify arbitrary personal data.
Artifact hashes detect accidental modification under a trusted local database.
A malicious test can forge output. No result is certified as a verified repair.

Docker is experimental pending a live isolation audit. Use only disposable test machines
with Docker Engine or Docker Desktop in Linux containers mode. Prepare a trusted local
image tagged akuma-runner:local containing Python 3.11+, pytest 8.4.2 and optional
Node 24/npm with required dependencies preinstalled. No image build or pull is automatic.
Use akuma test --docker --repo examples/python. Expect a read-only source mount,
non-root user, isolated tmpfs, disabled network, dropped capabilities and CPU, PID and
memory limits. Never mount credentials or a Docker socket inside the runner.
Do not rely on this preview for hostile workloads. Report issues privately to the owner.

## Day 2 evidence

Use trusted local code only for reproduction and verification. Each phase uses a
fresh directory with indexed, Git-matched files. It still runs with host privileges.
The patch checker reconstructs a permitted comparison edit and compares the full
diff, so paths from an external diff never become filesystem destinations.
Capsules contain test identities, timestamps, file digests and potentially a source
line. Inspect before sharing. Hashes detect corruption but do not authenticate
the author. Replay reads a fixed list of bounded members without extraction and
never launches commands from the archive. Use trusted archives only.
