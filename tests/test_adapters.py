import shutil
import sys
from pathlib import Path

import pytest

from akuma.runtime.runner import command, execute
from akuma.testing.adapters import clean, coverage_summary, parse_pytest, parse_tap


def test_real_failure(tmp_path):
    shutil.copytree(Path("examples/python"), tmp_path, dirs_exist_ok=True)
    meta, _ = execute(command("pytest", False, tmp_path), tmp_path, 20)
    cases = parse_pytest(
        (tmp_path / ".cases.json").read_bytes(), (tmp_path / ".result.xml").read_bytes()
    )
    assert meta["exit_code"] == 1
    assert cases[0].signature.startswith("assertion:")
    assert cases[1].status == "pass"


def test_node(tmp_path):
    shutil.copytree("examples/node", tmp_path, dirs_exist_ok=True)
    # Include cold npm.cmd and Node startup in the Windows integration budget.
    timeout = 45 if sys.platform == "win32" else 15
    result, out = execute(command("npm", False, tmp_path), tmp_path, timeout)
    assert not result["timeout"], result
    assert result["exit_code"] == 0, result
    cases = parse_tap(out)
    assert [(case.id, case.status) for case in cases] == [("sum", "pass")]


def test_policy(tmp_path):
    argv = command("pytest", True, tmp_path)
    assert {
        "--network=none",
        "--cap-drop=ALL",
        "--user=65534:65534",
        "--pull=never",
    } <= set(argv)
    assert execute(
        [sys.executable, "-c", "import time; time.sleep(10)"], tmp_path, 0.1
    )[0]["timeout"]
    assert "private" not in clean("Authorization: private")
    with pytest.raises(ValueError):
        parse_tap("all good")
    assert (
        coverage_summary(
            '{"totals":{"covered_lines":3,"missing_lines":1,"num_statements":4}}'
        )["missing_lines"]
        == 1
    )
