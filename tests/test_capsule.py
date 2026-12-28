import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest
from typer.testing import CliRunner

from akuma.core.service import run_project
from akuma.evidence.capsule import ReplayBlocked, export, load, replay
from akuma.interfaces.cli import app


@pytest.mark.parametrize("mode", ["analyze", "repair"])
def test_replay(project, tmp_path, mode):
    run = run_project(
        project,
        True,
        mode=mode,
        reproduce=True,
        candidate=Path("examples/inclusive.diff") if mode == "repair" else None,
    )
    archive = tmp_path / "proof.zip"
    cli = CliRunner()
    assert (
        cli.invoke(
            app, ["capsule", "export", "--run-id", run.run_id, "--out", str(archive)]
        ).exit_code
        == 0
    )
    with pytest.raises(FileExistsError):
        export(run.run_id, archive)
    with pytest.raises(ReplayBlocked):
        replay(archive, project)
    fresh = replay(archive, project, True)
    assert fresh.run_id != run.run_id and fresh.verdict == run.verdict
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "different revision",
        ],
        cwd=project,
        check=True,
    )
    with pytest.raises(ReplayBlocked):
        replay(archive, project, True)
    with ZipFile(archive) as z:
        contents = {k: z.read(k) for k in z.namelist()}
    assert not any(k.endswith(".py") for k in contents)
    for key in ["../escape", "results.json", "run.json", "manifest.json", "/absolute"]:
        broken = tmp_path / "broken.zip"
        with ZipFile(broken, "w") as z:
            for k, v in {**contents, key: b"{}"}.items():
                z.writestr(k, v)
        with pytest.raises(ValueError):
            load(broken)
    assert not (tmp_path / "escape").exists()
