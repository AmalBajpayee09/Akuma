# What could break?

Open Studio with a trusted standalone module and the [local runner](TEST_CENTER.md).

    akuma studio --module-root ./my-project

1. Open **Test center → What could break?** Choose a language. Select **Remember current files** before editing. This saves hashes in memory for this Studio process.
2. Save changes in your editor. **Find saved edits** compares the indexed snapshot for that language with the remembered one. The baseline stays fixed until you replace it. Alternatively enter one repository-relative path per line and click **Trace impact**.
3. Read a path from left to right. For example, a change to `shop/rate.py` reaches `shop/cart.py` through a relative import. The checkout test imports cart, so AKUMA proposes `test_checkout.py`.
4. **Run linked tests** runs the proposed test files. **Compare with full** runs the same module snapshot again without the filter. The panel lists failures seen only in the full run and counts selected cases whose outcomes disagree. A changed snapshot requires a fresh plan. Download JSON for paths, image ID, case differences and repeated run results.

## What gets selected?

| Language | Dependency clues | Docker selection |
| --- | --- | --- |
| Python (default) | Python syntax tree | pytest files |
| JavaScript and TypeScript | Relative imports, re-exports and literal require calls | Node test or spec files |
| Go | Same directory and imports under the root go.mod module | Whole test packages, including other tests in a linked package |
| Java | Type names in source text | JUnit classes by filename and package, after compiling all sources |

The four additional languages use the languages image in the setup guide. Choose one self-contained module with up to 2,000 indexed files, 2 MB per file and 20 MB total. The TypeScript snapshot includes JavaScript. Node must be able to execute the sources directly. No dependency installation, bundler, Maven or Gradle step runs. The Studio language picker requires a local module root. Each language has its own in-memory baseline.

These paths estimate impact. Text matching can pick up comments and miss indirect imports, reflection, generated sources or runtime configuration. Detected ambiguity, dynamic imports and unresolved relative paths trigger full checks. A full check covers the indexed module and supported runner only. Native case IDs are hashed. Duplicate names, incomplete discovery or unstable results can prevent comparison. In that case the export uses null for missed and drift, and a confirmed failure still blocks a pass.

## Terminal

    akuma affected examples/python --changed pricing.py
    akuma affected ./frontend --language typescript -c src/cart.ts --compare
    akuma affected ./service --language go -c pricing/rate.go --run
    akuma affected ./backend --language java -c src/Rate.java
    akuma affected ./lib --language javascript -c index.js
    akuma affected ./my-project -c shop/rate.py -c shop/cart.py --compare --out impact.json

Planning does not require Git, Docker or a model. Supply 1–128 root-relative paths with forward slashes. Existing output files are protected. Add `--run` to execute in Docker, or `--compare` for an audit. Each chosen scope runs twice. If every test is selected or selection is uncertain, only the full snapshot runs and both fields describe the same execution. For execution, exits 0, 1 and 2 indicate pass, finding/inconclusive and setup/input error respectively. A plan alone has no test verdict.

For a clean trusted Python checkout, `akuma test --repo . --trusted-local --base COMMIT_SHA` also uses the graph. That command executes code on your host. Use Docker for the comparison workflow. Targeted checks are never used to approve a repair.

## Python graph details

Python syntax trees supply imports, relative imports and package initializers. Resolution considers the repository root, a src layout and the importing directory. Reverse traversal handles cycles, includes indirect dependents and returns one shortest explanation per matched test file for up to 50 files. The explanation list is capped independently of selection.

Common reasons for a full run include a changed config or missing file, an uncovered change, fixture hooks, wildcard imports, recognized dynamic loading, syntax errors and excessive argument length. A fallback offers **Run full check**. The graph has a 60,000-edge budget and uses the existing inventory limits of 5,000 files, 20 MB total and 500 KB per file. Select a smaller project if indexing fails.

This is static Python analysis. Import aliases at runtime, injected plugins, test discovery overrides, external dependencies, data files and generated code can defeat selection. The full comparison covers indexed Python and supported configuration only. It is not an enterprise build. Compare on a runnable Python root. Independent packages with conflicting import names may need separate checks. Test Center's five-language module watcher remains separate. File names and failure IDs can be private, so inspect exports before sharing.

## Cross-package dependency graph

From the repository root, try the bundled example without Docker.

    akuma affected examples/package-impact -c libs/rates/tax.py --packages

A change in `libs/rates` reaches `services/cart` and then `apps/shop`.
File mode finds one linked test. Package mode includes both shop tests
and leaves the independent admin test out. Add `--compare` with the
Python Docker image prepared to audit the selection against all three.

In Studio, open **Test center → What could break?** with the workspace
root selected. Choose **Include all tests in affected packages** before
tracing edits. The panel shows up to 100 dependency links. Export JSON
for the complete `package_graph`. Its `consumers` map points from each
dependency to its direct users. The `affected` list includes changed
packages and their transitive consumers, including cycles. The `tests`
list is the package candidate set. Check `scope`, `fallback` and
`selection` for the actual execution plan. An empty selection runs the
full indexed snapshot. Missing changes, recognized dynamic imports,
ambiguous nested Python roots and excessive target lists force that fallback.

Package boundaries are inferred from indexed paths. Go uses the containing
directory. Other languages group by the first folder, or the first two
under apps, services, libs, packages and src. Root files belong to a single
group named `.`. Nested Python src layouts contribute additional import
candidates. The graph uses each language's dependency clues above. It
does not resolve package manager aliases, install dependencies, configure
Python import paths or join separate build environments. Each plan covers
one language in one runnable snapshot. Independent suite watch caches
and repair verification keep their existing scope.
