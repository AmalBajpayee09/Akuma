# AKUMA Studio v0.1.0-beta.1

**Draft release notes · package 0.1.0b1 · MIT**

AKUMA lets you check whether a proposed fix actually changes the failing
behavior. Start with the bundled shipping demo, inspect a one-line patch
and run its checks again in a fresh copy. The sample needs Python 3.11+
and Git. It uses a reviewed patch and runs locally without model credentials.

## Try the beta

Download the [branch archive](https://github.com/AmalBajpayee09/Akuma/archive/refs/heads/feat/akuma-v0.1.zip)
and extract it. Double-click **Start-Akuma.cmd** on Windows or run
`sh Start-Akuma.sh` in the extracted folder on Linux or macOS. The launchers
install dependencies in a dedicated environment and open Studio on loopback.
The first installation needs internet. Keep the private Studio link local.

1. Click **Run sample fix**. At exactly ₹500 the original shipping rule fails.
2. Review the change from `>` to `>=` and select **Replay fix**.
3. Download a proof card or replay capsule. Check the contents before sharing.

## What to try next

- **Diff Lens** finds a boundary input for supported integer comparisons.
- **Agent Battles** checks two to eight Python patches against the same tests
  and an independent rule. Inspect a counterexample before choosing a patch.
- **What could break?** traces edits to tests in Python, JavaScript, TypeScript,
  Go and Java. Compare the selection against the full indexed module.
- **Diagnose workspace** tests related packages together. When it finds a
  passing proposal, it removes each file's edit in turn and reports which
  failures return. The proposal stays separate from the checkout.
- **Background monitoring** tracks saved changes after Studio closes.
  Stop it in Studio or with `akuma guard ./project --action stop` using
  the same language and project path. The last 20 reports stay local.

## Before trying a real repository

Use a trusted, self-contained project and prepared Docker images on a
disposable Linux host. Model-assisted work is optional. GitHub integration
requires separate setup and permissions. Scope and limits are in the
[feature matrix](https://github.com/AmalBajpayee09/Akuma/blob/feat/akuma-v0.1/docs/FEATURE_MATRIX.md).
Windows Docker Desktop, hostile multi-tenant hosting and arbitrary enterprise
builds remain outside the tested scope. Passing evidence applies only to the
observed cases. Review patches before use.

## Feedback

[Report a reproducible issue](https://github.com/AmalBajpayee09/Akuma/issues)
with your OS, Python version, AKUMA version and a minimal sanitized example.
Keep private source, tokens, local links and raw capsules out of public issues.
Follow the repository security policy for sensitive reports.
