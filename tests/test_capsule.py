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


def test_oracle_consistency_even_with_updated_manifest(project, tmp_path):
    import json

    from akuma.core.models import digest

    run = run_project(
        project, True, mode="repair", candidate=Path("examples/inclusive.diff")
    )
    original = tmp_path / "original.zip"
    export(run.run_id, original)
    with ZipFile(original) as archive:
        files = {n: archive.read(n) for n in archive.namelist() if n != "manifest.json"}
    for field, value in [
        ("commit", "1" * 40),
        ("files", {}),
        ("baseline", []),
        ("environment", {}),
        ("probe_hash", "0" * 64),
    ]:
        oracle = json.loads(files["oracle.json"])
        oracle[field] = value
        raw = json.dumps(oracle).encode()
        recorded = json.loads(files["run.json"])
        ref = next(a for a in recorded["artifacts"] if a["path"] == "oracle.json")
        ref.update(sha256=digest(raw), size=len(raw))
        changed = {
            **files,
            "run.json": json.dumps(recorded).encode(),
            "oracle.json": raw,
        }
        altered = tmp_path / (field + ".zip")
        with ZipFile(altered, "w") as archive:
            for name, data in changed.items():
                archive.writestr(name, data)
            archive.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "schema_version": 1,
                        "hashes": {k: digest(v) for k, v in changed.items()},
                    }
                ),
            )
        if field == "probe_hash":
            with pytest.raises(ReplayBlocked, match="challenger contract"):
                replay(altered, project, True)
        else:
            with pytest.raises(ValueError, match="oracle differs"):
                load(altered)
