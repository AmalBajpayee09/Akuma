import json
import tomllib
from pathlib import Path

from typer.testing import CliRunner

from akuma.core.models import Run
from akuma.interfaces.cli import app


def test_packaging_and_evidence_agree():
    root = Path(__file__).resolve().parents[1]
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))[
        "project"
    ]["version"]
    assert Run.model_fields["version"].default == version
    cli = CliRunner()
    result = cli.invoke(app, ["--version"])
    assert result.exit_code == 0 and result.stdout.strip() == "AKUMA " + version
    assert json.loads(cli.invoke(app, ["doctor"]).stdout)["akuma"] == version
    for name in ["Start-Akuma.sh", "Start-Akuma.cmd", "docs/BETA.md", "CHANGELOG.md"]:
        assert (root / name).is_file()
