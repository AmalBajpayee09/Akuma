import shutil
import subprocess

import pytest


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "evidence"))
    root = tmp_path / "project"
    shutil.copytree("examples/python", root)
    for args in [["init", "-q"], ["add", "."], ["commit", "-qm", "fixture"]]:
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            cwd=root,
            check=True,
        )
    return root
