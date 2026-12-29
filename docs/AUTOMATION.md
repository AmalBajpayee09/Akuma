# Automatic AKUMA checks

Choose the trigger that fits how you work. Connecting GitHub by itself grants no permission to edit another project's workflow.

| Trigger | Setup | Where it runs |
| --- | --- | --- |
| Saved edits | akuma watch ./checkout | Local Docker while the command is running |
| Default branch changes | Connect GitHub in Studio, select the project and click Watch pushes | Local Docker with Studio open |
| Push or pull request | akuma install-checks ./checkout and commit the generated workflow | GitHub Actions |

## Local mode

Build the images in [the lab guide](LAB.md) once. The local watcher checks the current project after two stable polls and repeats after detected source or manifest changes. It compares paths, sizes and modification times. Changes made during a run are picked up after the run finishes. Ctrl+C stops it. It cannot see unsaved editor buffers.

Watch pushes checks the selected branch roughly every 45 seconds while this Studio tab is active and idle. It runs the existing Python snapshot analysis on the latest commit. Intermediate commits can be coalesced. Changing repositories, closing or reloading the tab stops watching. It never proposes or publishes a PR by itself.

## Persistent GitHub mode

From a checkout you own, run the following once after installing AKUMA.

    akuma install-checks .
    git diff --no-index /dev/null .github/workflows/akuma.yml

Review the new file, then add it to the repository using your normal review process. The installer will not overwrite an existing file. With GitHub Actions enabled, the workflow runs AKUMA on pushes, opened and updated pull requests, reopened PRs and PRs marked ready for review. See the check and job summary in GitHub. Remove the workflow through a reviewed change to turn it off.

The workflow installs AKUMA at a fixed revision in a separate directory. Project tests run in temporary offline Docker containers. Only contents read permission is requested. No PR comments, changes, branch protection or merge actions are posted. This template runs the supported module checks, not arbitrary enterprise build pipelines. It does not require a paid API. Hosted runner usage is subject to the repository's GitHub plan. Local mode avoids hosted runner usage.

The AKUMA repository exercises the same workflow on examples/watch. Separate CI jobs cover the full AKUMA test suite, offline repairs and upstream benchmarks.
