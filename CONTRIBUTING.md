# Contributing

Use Python 3.11 or 3.12 and Node 24. In an activated virtual environment run
`python -m pip install .`, then `python -m pytest -q`. Use a fresh install after
packaging changes. For editable development use `python -m pip install -e .`.
The optional browser setup is in README. Run `python scripts/check_dashboard.py`
to check an actual loopback server and browser. Run `python scripts/benchmark.py`
for the offline benchmark.

Describe the observable failure, expected behavior, regression test and platforms
checked. Keep fixes scoped, avoid hidden network calls and preserve baseline tests.
Use public or synthetic examples only. Exclude tokens, machine-specific logs and private projects.
Preserve licenses and attribution for any third-party materials. Original Akuma code uses the MIT license.
