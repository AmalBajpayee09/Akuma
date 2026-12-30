# AKUMA Diff Lens for VS Code

Download the AKUMA VSIX artifact from a successful [editor check](https://github.com/AmalBajpayee09/Akuma/actions/workflows/editor.yml).
Unzip it, run **Extensions: Install from VSIX** and select the file.
Open a trusted Git project, edit a tracked integer comparison such as
`return total > 500` to `return total >= 500`, and save.
Click the beaker or run **AKUMA: Review Saved File Against HEAD**.
Open Problems to see the changed input and before/after results.
Edits clear the hints. Run again after switching branches or committing.

No account, model or Python runtime required for review. This is a local
snapshot of the saved file compared with HEAD. Includes staged changes.
Uses the built-in Git extension. Only simple isolated integer changes in
patches up to 500 KB qualify. A hint is a question, not a bug verdict.
GitHub may require login to download artifacts. To build from source,
run `node prepare.cjs` in editor then `npx @vscode/vsce package --no-dependencies`.
