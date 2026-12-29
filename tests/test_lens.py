import json
from itertools import product

from typer.testing import CliRunner

from akuma.interfaces.cli import app
from akuma.lab import lens

PATCH = "@@ -1,2 +10,2 @@\n def free(n):\n-    return n > 500\n+    return n >= 500\n"


def test_all_integer_operator_pairs():
    order = [0, -1, 1, -2, 2, -3, 3, -4, 4]
    for a, b, i, j in product(lens.OPS, lens.OPS, range(-3, 4), range(-3, 4)):
        result = lens.witness(f"if x {a} {i}:", f"if x {b} {j}:")
        expected = next(
            (x for x in order if lens.OPS[a](x, i) != lens.OPS[b](x, j)), None
        )
        assert (result and result["input"]) == expected


def test_context_and_limits():
    for a, b in [
        ("return n >= 3", "return x > 3"),
        ("if n > 1:", "if n >= 1: other()"),
        ("x > 0", "x > 0.1"),
        ("# n > 2", "# n >= 2"),
        ("x > 2", "x >= 3"),
    ]:
        assert lens.witness(a, b) is None
    for name in ["foo.md", "@team.py", "x|y.py", "x\nline.py", "<b>.py"]:
        assert not lens.analyze([{"filename": name, "patch": PATCH}])["findings"]
    assert not lens.analyze(
        [{"filename": "a.py", "patch": PATCH.replace("10,2", "10,3")}]
    )["findings"]
    report = lens.analyze([{"filename": "a.py", "patch": PATCH}] * 6)
    assert report["limited"] and len(report["findings"]) == 5
    assert lens.analyze([{"filename": "a.py"}])["limited"]


def test_lens_cli(tmp_path):
    raw = "--- a/a.py\n+++ b/a.py\n" + PATCH
    runner = CliRunner()
    result = runner.invoke(app, ["lens"], input=raw)
    assert (
        result.exit_code == 0
        and "a.py:11" in result.output
        and "n = 500" in result.output
    )
    path = tmp_path / "sample.diff"
    path.write_bytes(raw.replace("\n", "\r\n").encode())
    result = runner.invoke(app, ["lens", str(path), "--json"])
    assert result.exit_code == 0
    finding = json.loads(result.output)["findings"][0]
    assert finding["input"] == 500 and not finding["before"] and finding["after"]
    for bad in [b"", b"\xff", b"x" * (lens.LIMIT + 1)]:
        assert runner.invoke(app, ["lens"], input=bad).exit_code == 2
