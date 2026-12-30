# A first review in AKUMA

Open the website and click **See why 501 fails**. Both patches agree on
499 and 500. Patch A only accepts 500. Try the next number, then export
the test. For a patch you've written, open **Diff Lens** and paste a Git
diff. No sign-in, model or installation is needed for either exercise.

## Plan checks for a trusted folder

Click **Check my project** and choose the folder. Your browser may call
this an upload. The planner uses relative names only and makes no network
requests. Save a JSON checklist or try the bundled monorepo sample.
Paths can reveal project names. Inspect exports before sharing.
Plan one package at a time above 100,000 files. Generated and dependency
directories such as node_modules and vendor are filtered after selection.

These are 15 selected open-source workflows from the
[Stack Overflow 2026 technology survey](https://survey.stackoverflow.co/2026/technology/data).
The survey measures extensive use, not daily active users.

| Workflow | Markers | Suggestions |
| --- | --- | --- |
| Docker, Kubernetes | Dockerfile, Compose, Kustomization | Build checks, config, rendering |
| npm, pnpm, Yarn | package.json, lockfiles | Package tests |
| Vite, Webpack | Config files | Builds |
| pip, uv | Requirements and uv.lock | Dependency consistency |
| Cargo, Gradle, Maven, NuGet | Rust, JVM and .NET manifests | Tests |
| Make, CMake | Makefile and CMakeLists.txt | Test target or configure |

Check scripts before running them. These hints use filenames, assume
standard targets and may miss parent workspace configuration. AKUMA
doesn't install these tools, run their scripts from the page or replace
their build systems. For actual local execution see [Lab](LAB.md).
For review without a per-review API fee see [VS Code](../editor/README.md)
and [GitHub Action](DIFF_LENS.md). Compute and hosting limits still apply.

## Reproduce the evidence

- Run the website benchmark to compare the smallest disagreements against
  a brute-force oracle for 3,136 synthetic predicates.
- Run `node web/workspace.test.cjs` for 15 profiles and 100,000 paths.
- Run `python scripts/bench_review.py` for one and 3,000 simulated files.
- With authenticated GitHub CLI use `python scripts/bench_review.py --live`
  and `node scripts/bench_workspace.cjs`. See [public workflow logs](https://github.com/AmalBajpayee09/Akuma/actions/workflows/evidence.yml)
  for real PRs and path inventories. The latter record tree IDs and exclude
  network time. Neither benchmark runs the full upstream test suites.
