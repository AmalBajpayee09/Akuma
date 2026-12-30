# Diff Lens

Save [lens.html](../src/akuma/interfaces/lens.html) with GitHub's Download raw file button, then open it in a modern browser. Studio also links to it from the sample screen. Select **Loop limit** and try the previous and next integers. The result differs at 2 alone.

## Review a change

1. Copy the output of `git diff` or `git diff --cached`, or open a UTF-8 patch under 500 KB. Use a GitHub PR's Files changed view to identify relevant files. Keep the unified hunk headers.
2. Click **Find inputs**. Select a comparison by destination file and line. Step through neighboring values. **First flip** returns to the closest differing integer to zero, breaking ties toward the smaller integer.
3. Save a Markdown note for a reviewer or download the modeled cases as JSON. Both describe the selected comparison. Exports can contain names and values from your patch. Inspect them before sharing.

For the shipping sample, expand **Turn this into an AKUMA test**, enter `pricing.ships_free`, select **Adopt the new behavior** and save the rule. From the checkout with [Lab installed](LAB.md), use the path to your downloaded file.

    akuma counterexample examples/python --rules akuma-rule.json

The original fixture should fail at 500. Only use this export when the function takes one integer and returns the modeled boolean directly. A loop guard or nested condition generally needs a hand-written test. Select the intended behavior independently of the patch author.

## Scope and evidence

The browser processes text locally, with no dependencies or source execution. It looks for adjacent single-line replacements in unified diff hunks with the same identifier and surrounding text. It supports selected returns, if conditions, loop guards and bare comparisons with signed decimal integers up to 12 digits. It ignores many other edits. The parser is textual and can match code inside comments or multiline strings. Always inspect the source.

For an integer comparison against a constant, truth can change only at the constant or immediately adjacent to it. Evaluating zero, both constants and their neighbors therefore finds the nearest disagreement when one exists. This assumes mathematical integers, without coercion, overflow or type changes. The result says nothing about whether the branch is reached, a test passes or a change is correct.

Two historical diff checks on 29 December 2026 used [VS Code #246604](https://github.com/microsoft/vscode/pull/246604) at quickDiffWidget.ts line 297 and [Kubernetes #35274](https://github.com/kubernetes/kubernetes/pull/35274) at disruption.go line 72. They identified 0 and 2 respectively. No upstream application code was executed in either check.

Run the browser checks with `python scripts/check_lens.py` after installing the browser extra and Playwright Chromium. Add `--docker` with the runner built to verify the exported shipping rule against both versions.

## Terminal and automatic reviews

    git diff | akuma lens
    git diff --cached | akuma lens --json
    akuma lens examples/inclusive.diff

Use UTF-8 input. The command reads a file or standard input and only emits
Markdown or JSON. Exit 0 means analysis completed, including when no supported
changes were found. Empty, oversized or unreadable input exits 2. A patch
without complete unified hunks may produce no findings.

The [GitHub App](GITHUB_APP.md) includes a Diff Lens table in eligible
COMMENT reviews when it finds a flip. No separate comment is posted and
the table never changes the test verdict. This uses GitHub's PR patch, which
may cover other languages than the module under test. Both interfaces limit
output to five examples within 500,000 bytes of patch text. The App checks
the first 100 files. Binary and omitted patches, unsafe display paths,
multi-line changes and unsupported syntax can be missed. CLI and App support
simple ASCII paths for Python, JavaScript, TypeScript, Java and Go.

## GitHub Action

Copy [diff-lens.yml](../.github/workflows/diff-lens.yml) to the same path in
your repository. Keep the full commit pin when copying. Remove push from
the trigger list to review PRs only. On GitHub-hosted Ubuntu the action
uses Python 3 and the GitHub CLI already on the runner. It needs a GitHub
connection and uses the workflow token. The subject repository stays
off the runner unless another step checks it out.

Open Actions, select AKUMA Diff Lens, then open the run summary. The table
shows up to 50 examples (five per file), test-like paths and source patch
counts. PRs page through up to 3,000 paths. Pushes check the first 100.
Supported patches have a 500,000 byte per-file and 20 MB combined budget.
Test paths are a naming heuristic and say nothing about test coverage. The action exposes findings (displayed count) and limited (known
omissions or caps). A zero count or false limited flag does not establish
full coverage. No PR comment, merge or repair is requested. If either
revision moved during a PR check, use the latest event. A push run examines
only its last commit. Branch deletions are skipped. For opt-in comments and
verified draft repairs use the [App](GITHUB_APP.md).
