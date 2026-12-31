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

## API and browser workflows

Run these from the repository root. Planning scans standard Python test files
for direct function decorators such as `@pytest.mark.api` and
`@pytest.mark.browser`. Aliases, inherited and dynamically assigned marks
are outside this static scan. No browser or HTTP service starts during planning.

```sh
akuma check --repo examples/web --plan
python -m pytest examples/web -m api --junitxml=api.xml
akuma check --report api-junit:api.xml
```

Use `browser-junit:FILE` for a browser suite. The label is supplied by the
caller. Check cannot verify the origin or freshness of imported files.
With the browser extra and Chromium installed, try the reviewed local demo:

```sh
akuma ghost examples/lab/checkout.html examples/lab/journey.json --trusted-local --out ghost.json
akuma check --report api-junit:api.xml --report ghost:ghost.json --json
```

Ghost imports expect the current desktop and phone pair. Only viewport names
and outcomes are included in findings. Keep original exports private.

### Check a running local test service

If your own app serves GET /health on 127.0.0.1:8080, use:

```sh
akuma api-check --port 8080 --path /health --expect-status 200 --out health.json
akuma check --report api:health.json
```

Select only routes you trust to be safe to read. The command sends one GET,
ignores environment proxies and does not follow redirects. Ports 1024–65535
and paths up to 200 characters containing letters, digits, slash, hyphen
and underscore are supported. No credentials or query strings. Timeout is
five seconds total with a three-second network inactivity limit.

Optionally compare the full UTF-8 JSON response with `--expect-json true`
or another JSON value. Object key order and whitespace are ignored. Numeric
representations such as 1 and 1.0 are distinct. Use small, non-sensitive
expectations only. Encoded responses and JSON bodies over 64 KiB are blocked
when comparing. Without a JSON assertion only the status is checked.
The output contains status codes, comparison outcome and verdict, omitting
the URL, response body and expected JSON. Use a new output filename each run.
Exit 0 indicates a match, 1 a mismatch and 2 a blocked check or write error.
