import json

import pytest
from typer.testing import CliRunner

from akuma.intelligence.native import analyze
from akuma.interfaces.cli import app
from akuma.lab import affected, languages

JS = {
    "rate.js": b"",
    "cart.js": b'exports.rate=require("./rate")',
    "cart.test.js": b'require("./cart")',
    "other.spec.js": b"",
}


@pytest.mark.parametrize(
    "lang,files,chain",
    [
        ("javascript", JS, ["rate.js", "cart.js", "cart.test.js"]),
        (
            "typescript",
            {
                "rate.ts": b"",
                "lib/index.ts": b'export {rate} from "../rate.js"',
                "rate.test.ts": b'import {rate} from "./lib"',
                "other.spec.ts": b"",
            },
            ["rate.ts", "lib/index.ts", "rate.test.ts"],
        ),
        (
            "java",
            {
                "Rate.java": b"class Rate {}",
                "Cart.java": b"class Cart { Rate rate; }",
                "CartTest.java": b"Cart c;",
                "OtherTests.java": b"",
            },
            ["Rate.java", "Cart.java", "CartTest.java"],
        ),
        (
            "go",
            {
                "go.mod": b"module local",
                "rate/rate.go": b"package rate",
                "cart.go": b'package cart\nimport (\n "local/rate"\n)',
                "cart_test.go": b"package cart",
                "other/o_test.go": b"package other",
            },
            ["rate/rate.go", "cart.go", "cart_test.go"],
        ),
    ],
)
def test_native_cli(tmp_path, lang, files, chain):
    for name, data in files.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    result = CliRunner().invoke(
        app, ["affected", str(tmp_path), "--language", lang, "-c", chain[0]]
    )
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert plan["selection"] == [chain[-1]] and plan["chains"] == [chain]
    assert analyze(files, [chain[0], "deleted"], lang)["scope"] == "full"


@pytest.mark.parametrize(
    "body",
    [
        b"import(name)",
        b"require( name )",
        b'require("./rate"+name)',
        b'import "./missing"',
        b'import "@app/lib"',
    ],
)
def test_unresolved(body):
    assert analyze({**JS, "extra.js": body}, ["rate.js"], "javascript")["fallback"]


def test_package_selection():
    files = {"a_test.go": b"", "b_test.go": b"", "other/c_test.go": b""}
    assert analyze(files, ["a_test.go"], "go")["selection"] == [
        "a_test.go",
        "b_test.go",
    ]


@pytest.mark.parametrize("ambiguous", [False, True])
def test_native_compare(tmp_path, monkeypatch, ambiguous):
    image = "sha256:" + "a" * 64
    monkeypatch.setattr(languages, "image_id", lambda: image)
    calls = []

    def fake(argv, root, timeout):
        compile(argv[-3], "driver", "exec")
        selected = json.loads(argv[-1])
        calls.append(selected)
        cases = {"cart": "pass"}
        if not selected:
            cases["other"] = "fail"
        return {"exit_code": 0, "timeout": False}, json.dumps(
            {
                "verdict": "PASS" if selected else "FAIL",
                "cases": {} if ambiguous else cases,
            }
        )

    monkeypatch.setattr(languages, "execute", fake)
    result = affected.review(
        tmp_path, ["rate.js"], compare=True, files=JS, language="javascript"
    )
    assert calls == [["cart.test.js"]] * 2 + [[], []]
    assert result["verdict"] == "FAIL"
    assert result["missed"] == (None if ambiguous else ["other"])
    with pytest.raises(ValueError):
        languages.check(JS, "javascript", image, targets=["--help"])
