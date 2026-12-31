# Test center

Use a trusted checkout on a dedicated Docker host. Install from the
AKUMA repository in a fresh Python 3.11+ environment.

    python -m pip install .
    docker build -t akuma-runner:local containers
    docker build -f containers/languages.Dockerfile -t akuma-languages:local containers
    akuma studio --module-root ./examples/python

The second image is optional for Python. Click **Test center → Run all**.
The shipping sample fails at 500. Choose **Try a fix** and inspect the
module-relative diff. The original checkout stays unchanged. The report
continues to show the failure until the saved code actually changes.

## Use it while coding

Replace ./examples/python with your project path. A configured module
root always takes precedence over a GitHub selection. Without that flag,
the panel inspects the selected Studio snapshot and disables watching.
The initial scan only enumerates tests.

- **Run selected** checks specific suites. A partial selection cannot
  produce an overall pass.
- **Changed + failed** retries unsuccessful suites and reuses matching
  passes. **Run all** always runs fresh.
- **Watch changes** checks saved input snapshots every 15 seconds after
  each check while the panel stays open. It reuses unchanged results,
  including failures. Stopping leaves any current run to finish.
  Selecting another run mode or attempting a fix stops watching.
- **Try a fix** requires a matching failed snapshot and runner image.
  AKUMA reruns the baseline and tries up to eight candidate edits on
  disposable copies. A successful diff passed that suite. Review it
  independently before use. **Export JSON** saves the suite report.
  Check filenames and test names for private information before sharing.

The session keeps prior results in memory. Fewer completed checks or a
missing test file prevent an overall pass. Restarting Studio clears the
baseline. Equal counts cannot prove equivalent coverage. A recovery label
requires the same test identities. A regression label means a previously
passing module now fails. It does not identify the cause.

## Boundaries

Discovery stops above 200,000 files or 64 suites. Execution uses [Lab's
standalone module runners](LAB.md) for Python, Go, Java, JavaScript and
TypeScript with separate source limits. Only inputs included in those
snapshots trigger checks. External dependencies, cross-package imports,
ignored assets and unsupported tests may be missed. For complete projects
with prepared dependencies see [workspace verification](WORKSPACE.md).

For shared code across packages, see the [package impact walkthrough](AFFECTED.md#cross-package-dependency-graph) under **What could break?**.
