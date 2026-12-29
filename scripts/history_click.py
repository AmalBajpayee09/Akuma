"""Replay real Click regressions in offline Docker with a fixed test oracle."""

import json
import subprocess
import tempfile
from pathlib import Path

from akuma.lab import poly

CASES = {
    2935: (
        "884af5c20fdc95c9c7352df35c37273391464fb9",
        "7c575d6b466a1e594d5d6df8f0a1c11d7359a821",
    ),
    3030: (
        "d1ba34cb322e7ff8bcdf21590a03cf8e7ccd73e5",
        "dc8e539775aab2b881d90cfd27e815d33df75918",
    ),
    3079: (
        "6a1c0d077311f180b356965914e2de5b9e0fdb44",
        "189068aa606b3b1042b312b7e964a1fbf915727e",
    ),
}
# Exercise the public interface on both releases. The new internal UNSET
# symbol used in the upstream tests cannot be imported on the old release.
DEFAULTS = b"""import click
from click.testing import CliRunner
import pytest
@pytest.mark.parametrize('default,expected',[('uPPer','uPPer'),(42,'42'),(False,'False'),(True,'upper'),(None,None)])
def test_flag_default(default,expected):
    @click.command()
    @click.option('--upper','case',flag_value='upper',default=default)
    @click.option('--lower','case',flag_value='lower')
    def choose(case):
        click.echo(repr(case), nl=False)
    result=CliRunner().invoke(choose,[])
    assert result.exit_code==0 and result.output==repr(expected)
"""


def replay(root, number):
    before, after = CASES[number]

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], timeout=90)

    git("init", "--bare", "-q")
    for ref in (before, after):
        git(
            "fetch",
            "--depth=1",
            "--no-tags",
            "-q",
            "https://github.com/pallets/click.git",
            ref,
        )
        assert git("rev-parse", "FETCH_HEAD").decode().strip() == ref
    if number == 3030:
        tests = {"test_flags.py": DEFAULTS}
    else:
        name, pattern = (
            (
                "test_shell_completion.py",
                "test_nested_group or test_group_command_same_option",
            )
            if number == 2935
            else (
                "test_defaults.py",
                "test_shared_param_prefers_first_default or test_basic_defaults",
            )
        )
        tests = {n: git("show", after + ":tests/" + n) for n in ("conftest.py", name)}
        tests["pytest.ini"] = f"[pytest]\naddopts = -k '{pattern}'\n".encode()

    def snapshot(ref):
        names = (
            git("ls-tree", "-r", "--name-only", ref, "src/click").decode().splitlines()
        )
        return {
            **tests,
            **{n[4:]: git("show", ref + ":" + n) for n in names if n.endswith(".py")},
        }

    old = snapshot(before)
    result = {"pr": number, "base": before, "head": after}
    if number == 2935:
        changes = {}
        candidate = poly.repair(old, "python", limit=3, verified=changes)
        result["autonomous"] = candidate["verdict"]
        result["attempts"] = candidate["attempts"]
        print("AUTONOMOUS", result, candidate["before"], flush=True)
    new = snapshot(after)
    judge = poly.judge(old, new, "python")
    reverse = poly.judge(new, old, "python")
    result.update(
        files=judge["changed"],
        forward=judge["verdict"],
        reverse=reverse["verdict"],
        before=judge["original"]["before"]["failed"],
        after=judge["original"]["after"]["passed"],
    )
    if number == 2935:
        result["matches_upstream"] = bool(changes) and all(
            new[k] == v[1] for k, v in changes.items()
        )
    print("CLICK", result, flush=True)
    Path(f"click-{number}.json").write_text(json.dumps(result, indent=2))
    assert (
        result["forward"] == "CHECKS_PASSED"
        and result["reverse"] == "BLOCK"
        and result["before"] > 0
    )
    if number == 2935:
        assert result["matches_upstream"]


if __name__ == "__main__":
    import sys

    with tempfile.TemporaryDirectory() as tmp:
        replay(Path(tmp), int(sys.argv[1]))
