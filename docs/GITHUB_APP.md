# AKUMA GitHub App

Run one local worker per repository and language. Polling needs no public endpoint. The machine must be on. Start with a disposable repository. A GitHub login in Studio and an App installation are separate.

## Guided setup

Install the checkout and build the [lab images](LAB.md). From a normal local terminal run the following command for a personal account. Omit --drafts for a review-only installation.

    akuma github-setup --comments --drafts

Use the private browser link within ten minutes. Review the requested permissions on GitHub, create the private App and select only the desired repositories. Keep AKUMA_HOME outside Git. The callback stores a local plaintext private key in ~/.akuma/github-app.json, with owner-only file permissions on Unix. On Windows keep the directory under your private user profile with restrictive ACLs. Never share it. The setup refuses to overwrite an existing profile. Revoke the App key on GitHub before disposing of the file.

First verify that the installation can read the selected repository. Use the exact spelling shown by GitHub.

    akuma github-app OWNER/REPO --check

A successful check prints the repository, default branch, commit and pull request read status as JSON. It requests a read-only installation token. No checkout, Docker run, job record or publication occurs. Run it separately from --once, --webhook, --comments and --drafts. Exit code 2 indicates a setup or access problem. This check does not confirm write access or webhook delivery.

    akuma github-app OWNER/REPO --once
    akuma github-app OWNER/REPO --comments --drafts

The first command runs a local read-only cycle. The second enables writes. To use webhooks instead of polling, pass --webhook-url https://YOUR-HOST/github during setup and --webhook when starting the worker. The generated webhook secret is stored with the local key. For organization registration, or if the browser flow is unavailable, use manual setup.

## Manual setup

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

## Studio

Open Workspace setup → GitHub automation or use the GitHub automation button on a connected project. Choose the language and publication options to generate terminal commands. A profile indicator checks local configuration only. It does not confirm installation or connectivity. The panel shows the latest ten local App jobs for the selected repository when opened. No private key is read by this panel.

A completed PR revision is deduplicated by installation, repository, language, PR number, head SHA and comment mode. Base-only pushes do not trigger repeated comments. After an uncertain publication, the worker records “check GitHub before retrying” and suppresses automatic resubmission. Inspect the PR or branch before retrying. A review suggestion is withheld if it would show only part of a multi-line change.

### Single-cycle exit codes

Use `--once` in polling mode to inspect the current default branch and eligible open pull requests. The command reports cached outcomes for unchanged revisions. It exits with 0 for a completed cycle without blocking results, 1 for a failed check, blocked change or unverified repair, and 2 for an incomplete cycle, worker error or uncertain publication. Code 2 takes priority over 1. A REVIEW verdict still requires human review even if the cycle exits with 0. A draft URL confirms publication only. The original default branch remains unchanged.
