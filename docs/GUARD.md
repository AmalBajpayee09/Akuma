# Diagnose a workspace

Use **Test center → Diagnose workspace** after opening a trusted checkout
with `akuma studio --module-root ./project`. Follow the [Docker setup](TEST_CENTER.md)
first. Choose one language and click **Diagnose now**. No API key is needed.

## What the result means

The checkout verdict always describes the files on disk. If the checkout fails,
AKUMA tries up to eight changes or combinations in scratch copies. The bundled
search covers common operator, boolean and stale binding mistakes. It can
coordinate edits in up to four files. Tests and recognized manifests stay fixed.

A verified proposal needs the same test identities to pass twice. AKUMA then
removes each file's edits separately. Each removal must bring back at least one
original failure without introducing a new one. For a single file, the original
failing run already supplies this evidence. Review the file, changed lines and
number of returning failures. This gives evidence for the proposed edit in
that snapshot. Several different implementations can satisfy the same tests.

Download the patch from a fresh check and review it. AKUMA never applies it.
A passing candidate leaves the checkout marked failed until you edit it and
run another check. Stale snapshots, changed images and missing case identities
prevent verification. A lower test count than a recent passing check blocks
a verified proposal. Inspect removed tests before clearing history.

## Terminal

    akuma guard ./project
    akuma guard ./project --language javascript --limit 0
    akuma guard ./project --action start --interval 5
    akuma guard ./project --action status
    akuma guard ./project --action history
    akuma guard ./project --action stop
    akuma guard ./project --action forget

Repeat the same language option on every command for that worker.
The default is python. The other values are javascript, typescript, go and java.
A check exits 0 for a passing checkout, 1 for failing or inconclusive tests
and 2 for setup or input errors. A zero search limit runs diagnostics only.

## Background checks and local data

Start explicitly from Studio or the CLI. A separate local process polls the
indexed workspace and checks on two matching observations. Closing Studio
does not stop it. It uses Docker resources until stopped. A stop request
invalidates the registration. A running trial can finish before exit.
No login service is installed. After a reboot or crash check the last contact
time, stop the stale registration and start again. Stop before moving a project.

The most recent 20 reports per resolved path and language live in
`$AKUMA_HOME/repair-memory.sqlite3` (default `~/.akuma`). Keep this directory
outside the project. The Guard history includes relative paths, file hashes,
module names, counts, image IDs and hashed identifiers for recurring failures.
It omits source and patch text. Regular runner evidence has separate retention.
A fresh diagnosis can regenerate a patch for review. Use **Past checks** to
see changed paths, past matches and transitions. Forget clears only this
workspace's Guard reports for the selected language.

## Scope

Use one shared test environment. For example two Python packages can import
one another under a common root and run under the same pytest configuration.
The scanner lists discovered test-bearing modules. The runner uses the
root snapshot and root configuration. Nested build configurations and
dependency installation are outside this workflow. Go needs one module.
Native results use runner case IDs and cannot prove that every individual
file ran. Other languages and unsupported tests are counted outside scope.
Use [Test center](TEST_CENTER.md) for separate suites and independent builds.
A passing result covers only the indexed snapshot.
