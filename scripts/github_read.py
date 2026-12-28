"""Read-only GitHub integration check against this workflow's pinned source."""

import os
import tempfile
import httpx
from pathlib import Path
from akuma.interfaces.github import GitHub

gh = GitHub()
gh.client = httpx.Client(
    base_url="https://api.github.com",
    headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]},
    timeout=30,
)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "source"
    sha, _, _ = gh.download(
        {"name": os.environ["GITHUB_REPOSITORY"], "branch": os.environ["GITHUB_SHA"]},
        root,
    )
    assert sha == os.environ["GITHUB_SHA"]
    name = "src/akuma/interfaces/github.py"
    assert (root / name).read_bytes() == Path(name).read_bytes()
    print("GitHub archive matched workflow revision", sha)
gh.close()
