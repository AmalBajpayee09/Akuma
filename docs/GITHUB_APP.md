# AKUMA GitHub App

Run one local worker per repository and language. Polling needs no public endpoint. The machine must be on. Start with a disposable repository. A GitHub login in Studio and an App installation are separate.

1. Build the [lab images](LAB.md) on a dedicated Docker machine. Install the current checkout with `python -m pip install .`.
2. [Register an App](https://github.com/settings/apps/new) under your account. Choose a unique name, your project homepage and only your account. Disable the webhook for polling. Grant read access to Contents and Pull requests. For reviews grant Pull requests write. For drafts grant both write. No Actions, administration or workflow write permission is required.
3. Install it on the selected repository. Generate the private key and store the PEM outside every checkout. Set AKUMA_APP_ID to the numeric App ID and AKUMA_APP_KEY_FILE to the absolute PEM path in your local environment. Never send the key to another user or commit it.
4. Run a read-only pass first. Choose python, javascript, typescript, java or go.

    akuma github-app OWNER/REPO --language python --once

Polling checks the default branch and up to 1,000 open PRs every 90 seconds after a cycle. Adding the following flags authorizes publication, including on existing open PRs and the current default branch on the first run.

    akuma github-app OWNER/REPO --comments --drafts

* **--comments** posts a COMMENT review on eligible same-repository PRs. When the original suite fails and the tests were unchanged, it can attach verified replacements on added lines within the first 100 files. Review the suggestions as a group. The bot skips drafts, its own repair branches and forks.
* **--drafts** attempts a bounded deterministic repair on the default branch. A successful separate PR Judge comparison and a fresh base check are required before creating a new branch and draft. No direct default-branch writes or merges. Check repository CI policies before enabling this as new branches may trigger workflows.
* Without these flags the worker prints local outcomes only. It uses the [module limits](LAB.md), not arbitrary repository build scripts. Passing checks do not prove correctness.

## Webhooks

For event delivery instead of polling, route only POST /github from a trusted HTTPS ingress to 127.0.0.1:8791. Configure application/json, Push and Pull request events, and a high-entropy secret of at least 32 bytes in both GitHub and AKUMA_WEBHOOK_SECRET. Keep that secret separate from the App key. Run the command with --webhook and your chosen write flags. The server verifies the original request body, limits deliveries to 2 MB and queues at most 12 tasks. A 202 acknowledges receipt only.

Use one worker per repository. SQLite in AKUMA_HOME (default ~/.akuma) records completed revisions per policy. Avoid toggling write modes on active PRs as a new policy can reprocess a revision. A crash can leave running rows or unprocessed webhooks. Inspect GitHub for existing reviews and branches before clearing stale rows or redelivering. If the branch was created but draft creation failed, review it manually. No private key or service is bundled.
