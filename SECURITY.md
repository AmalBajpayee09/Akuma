# Development security notes

Keep untrusted code out of trusted-local. Static scans avoid Git unless explicitly trusted.
Do not include sensitive data in paths, symbols, test names, fixtures or model inputs.
The runner suppresses raw stdout and stderr in storage, hashes pytest parameters
and filters common credential patterns. This cannot identify arbitrary personal data.
Artifact hashes detect accidental modification under a trusted local database.
A malicious test can forge output. No result is certified as a verified repair.

Linux Docker passed the controls in scripts/isolation.py. Independent audit is pending. Use only disposable test machines
with Docker Engine or Docker Desktop in Linux containers mode. Prepare a trusted local
image tagged akuma-runner:local containing Python 3.11+, pytest 9.2.0 and optional
Node 24/npm with required dependencies preinstalled. No image build or pull is automatic.
Use akuma test --docker --repo examples/python. Expect a read-only source mount,
non-root user, isolated tmpfs, disabled network, dropped capabilities and CPU, PID and
memory limits. Never mount credentials or a Docker socket inside the runner.
Do not rely on this preview for hostile workloads. Report issues privately to the owner.

## Trusted-local evidence

Use trusted local code only for reproduction and verification. Each phase uses a
fresh directory with indexed, Git-matched files. It still runs with host privileges.
The patch checker reconstructs a permitted comparison edit and compares the full
diff, so paths from an external diff never become filesystem destinations.
Capsules contain test identities, timestamps, file digests and potentially a source
line. Inspect before sharing. Hashes detect corruption but do not authenticate
the author. Replay reads a fixed list of bounded members without extraction and
never launches commands from the archive. Use trusted archives only.

## Local interfaces

Bind only to 127.0.0.1. Never tunnel or publicly expose the preview. Protect the
terminal and generated token as a password. Anyone with the token can read that
workspace's run details and trigger any enabled actions. The server defaults to
read-only. Keep the project, candidate and evidence directory under your control
throughout the session. A project modified after granting trust can execute new code.
MCP relies on local process access. Only enable execution for trusted MCP clients.
The API limits workers per instance. Separate CLI or MCP processes are independent.
Report vulnerabilities privately to the owner and omit personal data and secrets.

## Isolated repair

Keep the specification outside the input tree and derive it from reviewed sources.
A matching digest establishes consistency with that manifest. The revision is
an operator assertion. Keep the daemon, model service and workspace under your
control. Ollama receives the function name, failing example and comparison lines.
Use only inputs suitable for that service. Held-out probes run separately inside
the same trust boundary as the tested Python code. It can falsify results.
A VERIFIED verdict covers the selected checks only. Review the patch independently.

The Linux validation image targets x86-64. Runtime checks also verify seccomp
filtering, a 256 file descriptor limit and a noexec temporary mount. The runner
disables IPC sharing and sets its combined memory and swap limit to 512 MiB.
Hadolint checks the Dockerfile. Neither these checks nor pip-audit constitute
independent certification of the runtime. Use a disposable isolated worker with
no credentials. Review external specifications, paired changes and test coverage
before applying any diff.

## Studio

Run Studio for a single local operator. The private launch URL contains a
temporary access token in its fragment. The UI stores this token in the
current tab and clears the fragment. Close the tab and terminate Studio when
finished. The GitHub CLI can persist its own credentials separately. Review
its credential storage and account scopes before connecting.

The sample runs bundled code on the host. Remote archives use bounded input
selection and the Docker runner. Repository expectations and model proposals
are untrusted. Studio reconstructs the supported edit, verifies the base
revision and checks the original file bytes before preparing a draft. Confirm
the repository and proposed branch before publishing. GitHub may trigger
workflows on branch creation even if the PR request fails. Never run Studio
as a shared public service. Inspect GitHub for partial writes after a timeout.
