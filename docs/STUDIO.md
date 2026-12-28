# Studio guide

Run `akuma studio` after installing the checkout. To start without opening a
browser use `akuma studio --no-open-browser`. Open the private link shown in
your terminal. It contains a temporary session secret. Studio removes it from
the address bar and uses tab storage. Do not share the link or expose this port.
The original read-only server is available separately through `akuma serve`.

## Try the whole workflow on a repository you own

1. Install Git, Python and [GitHub CLI](https://cli.github.com/). Use a disposable
   Linux x86-64 Docker host for GitHub snapshots. In the Akuma checkout run
   the setup below. Start Ollama on loopback port 11434 for AI proposals.
2. Make a small test repository under your account with the two Python files
   from [examples/python](../examples/python) at its root on the default branch.
   The example states the inclusive threshold in its function docstring.
3. Choose **Connect GitHub**, then **Continue with GitHub**. An existing
   authenticated GitHub CLI session is reused. Otherwise approve the device
   code in GitHub's browser flow. Never paste a GitHub token into the dashboard.
   If the browser flow fails, run `gh auth login --hostname github.com --web`
   in a terminal and reconnect. Check `gh auth status` and use secure credential
   storage. Stop Studio before switching accounts. GitHub CLI stays signed in
   until you sign out with `gh auth logout`.
4. Find the repository using the current-page filter or pagination. Studio
   fetches a pinned default-branch archive. **Run tests** checks the selected
   Python snapshot. **Find & fix** repeats the failure and tests a proposed
   change. There is no host-execution fallback for GitHub code.
5. Review the diff, the baseline failures and the additional checks. Click
   **Replay fix**. A fresh run validates the recorded candidate without inference.
6. If you have push access, choose **Review draft PR**. The confirmation shows
   the repository, base, new branch and diff. **Create branch & draft PR**
   writes to the selected repository and may trigger its CI. There is no merge
   or default-branch update. If the base moved, select the repository again.
   If GitHub rejects the final PR request, inspect the branch before retrying.

### Prepare a Linux runner

    docker build -t akuma-runner:local containers
    python scripts/isolation.py
    ollama pull qwen2.5-coder:1.5b
    akuma studio

GitHub login uses the GitHub CLI account. The chat model is local. No paid
AI provider key is needed. The hosted Actions validation server is temporary.

## Which projects work?

The preview copies regular Python files and selected pytest configuration
from the repository root. Hidden directories, credential-like filenames and
symlinks are excluded. Archives are limited to 32 MB compressed and snapshots
to 5,000 files and 20 MB, with 500 KB per source file. Dependency installation
and package lifecycle commands from the project are disabled. Use a reviewed
image containing the dependencies required by the tests. A missing dependency,
unsupported test suite or disabled repair contract should be investigated
before interpreting the result. The default image supports self-contained
pytest projects. Windows Docker Desktop is unverified.

A single documented Python boolean rule like the shipping example can generate
its own extra checks. Otherwise provide a reviewed `.akuma/repair.json` in
the repository. Its expected answers are project assertions. Review them
independently. Example for a function returning a display unit at 1,024 bytes.

    {
      "reproduction": {"argument": 1024, "expected": "1K"},
      "held_out": [
        {"argument": 0, "expected": "0B"},
        {"argument": 1023, "expected": "1023B"},
        {"argument": 2048, "expected": "2K"}
      ]
    }

Use a direct import and an assertion such as `assert size(1024) == "1K"`.
Studio pins the revision and file hashes. An optional additional array or
follow_call setting enables the [bounded multi-file modes](RUNTIME_VALIDATION.md).
Unsupported projects can still run tests. A candidate requires an unambiguous
reproduction and passing checks. A codebase can falsify its own test results.
Review repository code and CI before merging.

## What to share

The PNG card includes counts, replay state and a shortened patch fingerprint.
It omits names and source. It is a summary anyone can edit. A reviewer needs
the matching source, manifest, image and capsule to reproduce a Docker result.
Studio keeps the selected snapshot and replay approval in memory for this
session. Download evidence before switching projects. Reports and capsules
can contain sensitive details. See [the threat model](../SECURITY.md).

## Design notes

[OpenHands](https://docs.openhands.dev/openhands/usage/run-openhands/github-action)
already offers GitHub issue automation. [GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/manage-and-track-agents)
provides live session monitoring. Studio focuses its first run on showing a
failure and repeating the fix without another model call. Sharing is opt-in.
The sample card and screenshots in the README come from a real local run.
There is no analytics collection, automatic social posting or claim about adoption.
