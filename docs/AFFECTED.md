# What could break?

Open Studio with a trusted Python checkout and the [local runner](TEST_CENTER.md).

    akuma studio --module-root ./my-project

1. Open **Test center → What could break?** Select **Remember current files** before editing. This saves hashes in memory for this Studio process.
2. Save changes in your editor. **Find saved edits** compares the indexed Python snapshot with the remembered one. The baseline stays fixed until you replace it. Alternatively enter one repository-relative path per line and click **Trace impact**.
3. Read a path from left to right. For example, a change to `shop/rate.py` reaches `shop/cart.py` through a relative import. The checkout test imports cart, so AKUMA proposes `test_checkout.py`.
4. **Run linked tests** runs the proposed test files. **Compare with full** runs the same Python snapshot again without the filter. The panel lists failures seen only in the full run and counts selected cases whose outcomes disagree. A changed snapshot requires a fresh plan. Download JSON for paths, image ID, case differences, run IDs and durations.

## Terminal

    akuma affected examples/python --changed pricing.py
    akuma affected ./my-project -c shop/rate.py -c shop/cart.py --compare --out impact.json

Planning does not require Git, Docker or a model. Supply 1–128 root-relative paths with forward slashes. Existing output files are protected. Add `--run` to execute in Docker, or `--compare` for an audit. Each chosen scope runs twice. If every test is selected or selection is uncertain, only the full snapshot runs and both fields describe the same execution. For execution, exits 0, 1 and 2 indicate pass, finding/inconclusive and setup/input error respectively. A plan alone has no test verdict.

For a clean trusted checkout, `akuma test --repo . --trusted-local --base COMMIT_SHA` also uses the graph. That command executes code on your host. Use Docker for the comparison workflow. Targeted checks are never used to approve a repair.

## How to read the graph

Python syntax trees supply imports, relative imports and package initializers. Resolution considers the repository root, a src layout and the importing directory. Reverse traversal handles cycles, includes indirect dependents and returns one shortest explanation per matched test file for up to 50 files. The explanation list is capped independently of selection.

Common reasons for a full run include a changed config or missing file, an uncovered change, fixture hooks, wildcard imports, recognized dynamic loading, syntax errors and excessive argument length. A fallback offers **Run full check**. The graph has a 60,000-edge budget and uses the existing inventory limits of 5,000 files, 20 MB total and 500 KB per file. Select a smaller project if indexing fails.

This is static Python analysis. Import aliases at runtime, injected plugins, test discovery overrides, external dependencies, data files and generated code can defeat selection. The full comparison covers indexed Python and supported configuration only. It is not an enterprise build. Compare on a runnable Python root. Independent packages with conflicting import names may need separate checks. Test Center's five-language module watcher remains separate. File names and failure IDs can be private, so inspect exports before sharing.
