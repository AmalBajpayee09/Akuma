# Map a repository

From an installed AKUMA checkout:

```sh
akuma understand --repo .
akuma understand --repo examples/package-impact -c libs/rates/tax.py
akuma understand --repo . --json --out map.json
akuma understand --repo . --out map.md
```

The package example connects the tax library to the cart service and then
the shop. It lists both shop test files. Package-wide suggestions can include
tests with no direct import. Repeat `--changed` for multiple files. Use
forward slashes and paths relative to the selected repository.

In Studio, start with `akuma studio --module-root examples/package-impact`.
Open **Test center → What could break? → Map repository**. Enter changed
paths before mapping if needed. The map uses the configured local root,
or the current Studio project when no module root is configured. Export
the full JSON from this panel. It does not use the language selector.

## What the map reads

- Language counts cover Python, JavaScript, TypeScript, Go and Java.
  Go and Java contribute inventory only to this command. Use the existing
  language-specific impact planner for their dependency analysis.
- Package boundaries use the closest supported manifest. With no manifest,
  AKUMA falls back to the existing folder-based package graph.
- Root package.json workspaces support literal folders and trailing
  single-level wildcards such as `apps/*`. The workspace list is separate
  from nested manifest detection. pnpm workspace file presence indicates
  the manager, without interpreting arbitrary YAML.
- Python uses static imports and nested src discovery. JavaScript and
  TypeScript use relative references, simple named package index/subpath
  conventions and nearest strict JSON tsconfig/jsconfig paths with up to
  one wildcard. Inheritance, JSON comments, conditional exports, custom
  loaders and runtime resolution are outside the supported subset.
- Frameworks, test files and route locations are hints from names, manifests,
  imports, literal Python decorators and simple app/router calls. ROUTE
  denotes an unspecified method. Prefixes, comments, dynamic paths and
  aliases can lead to missing or inaccurate results.

## How to read the result

A full recommendation means keep the full suite. Linked tests remain useful
for investigation but cannot prove complete coverage. A map does not run
tests, install dependencies or change the execution policy of check or gate.

The scan skips hidden paths, common build and dependency folders, symlinks,
sensitive-looking file names and unsupported paths. Files over 500,000 bytes
are skipped. Scan budgets include 100,000 entries, 5,000 indexed files,
20 MB of read data and 512 manifest roots. Results include up to 250 route
candidates. The snapshot covers indexed UTF-8 text with normalized BOM
and filename-only signals for lockfiles. It is not a Git commit identifier.
Review paths and route names before sharing. Output files use exclusive
creation. Use a new filename on each export.
