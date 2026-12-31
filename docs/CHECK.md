# AKUMA Check

Plan a change without starting a build, installing packages or executing tests.

```sh
akuma check --repo examples/python --plan --changed pricing.py
akuma check --repo . --report eslint:lint.json --report junit:tests.xml --json
```

The first command uses static discovery and the Python package graph. Repeat
`--changed` for multiple repository-relative files. A full scope means to run
the whole suite. The JSON selection is advisory. Discovery recognizes standard
pytest filenames and root npm test scripts. It does not check tool installation.

For the second command, supply existing ESLint JSON and JUnit XML files under
the repository. Either report can be used independently. ESLint paths must
identify existing files in this checkout. JUnit requires named cases with
unique suite/class/name combinations. UTF-8 XML declarations are supported.
DTD, CDATA, comments, unsupported outcome tags and inconsistent counts are
rejected. Limits include 8 reports, 2 MB each, and 5,000 combined records.

Exit 0 means planning or import completed without reported errors. Exit 1
indicates external failures or errors. Exit 2 means inputs were blocked.
Warnings and skips are informational. Check never verifies a passing build.
Imported evidence may be stale. Its SHA-256 identifies report bytes only.
The inventory digest covers indexed files only. Raw messages, failure bodies
and logs are omitted. Review paths and identifiers before sharing output.
Text output shows up to 20 non-passing records per report. Use JSON for all.
