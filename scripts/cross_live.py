"""Docker-only cross-language regression, repair and whole-repository checks."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from akuma.lab import mono, poly

SYNC = "fe3591bd8a96873abc98bb9d2d5c62f27efca3e9"
VSCODE = "fabdb6a30b49f79a7aba0f2ad9df9b399473380f"


def upstream(folder):
    objects = folder / "repo.git"
    root = folder / "tree"
    root.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "--git-dir", str(objects), *args], timeout=60
        )

    git("init", "--bare", "-q")
    git(
        "fetch",
        "-q",
        "--depth=1",
        "--no-tags",
        "https://github.com/golang/sync.git",
        SYNC,
    )
    assert git("rev-parse", "FETCH_HEAD").decode().strip() == SYNC
    paths = (
        git("ls-tree", "-r", "-z", "--name-only", SYNC).decode().strip("\0").split("\0")
    )
    for name in paths:
        file = root / name
        assert file.resolve().is_relative_to(root)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(git("show", SYNC + ":" + name))
    result = mono.verify(root)
    print("golang/sync", SYNC, result, flush=True)
    assert result["scanned"] == len(paths) and len(result["modules"]) == 1
    assert result["modules"][0]["test_files"] == sum(
        p.endswith("_test.go") for p in paths
    )
    assert result["verdict"] == "PASS"
    from akuma.lab.affected import review

    audit = review(root, ["errgroup/errgroup.go"], compare=True, language="go")
    print(
        "impact golang/sync",
        audit["scope"],
        audit["matched"],
        audit["test_files"],
        audit["quick"]["passed"],
        audit["full"]["passed"],
        audit["verdict"],
        flush=True,
    )
    assert audit["selection"] and "semaphore/semaphore_test.go" in audit["selection"]
    assert (
        audit["verdict"] == "PASS" and audit["missed"] == [] and audit["drift"] == []
    ), audit
    assert 0 < audit["quick"]["passed"] < audit["full"]["passed"]
    return {**result, "impact": audit}


def fixtures():
    with urlopen(
        "https://raw.githubusercontent.com/microsoft/vscode/"
        + VSCODE
        + "/src/vs/base/common/numbers.ts",
        timeout=30,
    ) as response:
        numbers = response.read(500000)
    assert numbers.count(b"modulo + (index") == 1
    return {
        "python": (
            "cart.py",
            b"def free(n): return n >= 5\n",
            "test_cart.py",
            b"from cart import free\ndef test_boundary():assert free(5)\ndef test_lower():assert not free(4)\n",
            "pytest.ini",
            b"[pytest]\n",
        ),
        "typescript": (
            "numbers.ts",
            numbers,
            "numbers.test.ts",
            b"""import {rot} from "./numbers.ts";
import test from "node:test";
import assert from "node:assert/strict";
test("negative",()=>assert.equal(rot(-1,5),4));
test("positive",()=>assert.equal(rot(2,5),2));
""",
            "package.json",
            b'{"type":"module"}',
        ),
        "javascript": (
            "cart.js",
            b"exports.free = n => n >= 5;\n",
            "cart.test.js",
            b"""const {free}=require("./cart.js");
const test=require("node:test"),assert=require("node:assert/strict");
test("boundary",()=>assert.equal(free(5),true));
test("lower",()=>assert.equal(free(4),false));
""",
            "package.json",
            b"{}",
        ),
        "java": (
            "Cart.java",
            b"class Cart { static boolean free(int n){return n >= 5;} }\n",
            "CartTest.java",
            b"""import org.junit.jupiter.api.Test;
class CartTest {
@Test void boundary(){ org.junit.jupiter.api.Assertions.assertTrue(Cart.free(5)); }
@Test void lower(){ org.junit.jupiter.api.Assertions.assertFalse(Cart.free(4)); }
}
""",
            "pom.xml",
            b"<project/>",
        ),
        "go": (
            "cart.go",
            b"package cart\nfunc Free(n int) bool { return n >= 5 }\n",
            "cart_test.go",
            b'package cart\nimport "testing"\nfunc TestBoundary(t *testing.T){if !Free(5){t.Fail()}}\nfunc TestLower(t *testing.T){if Free(4){t.Fail()}}\n',
            "go.mod",
            b"module example.org/cart\n\ngo 1.23\n",
        ),
    }


def exercise(root):
    rows = {}
    for lang, (file, data, test, checks, marker, config) in fixtures().items():
        folder = root / lang
        folder.mkdir()
        for name, raw in ((file, data), (test, checks), (marker, config)):
            (folder / name).write_bytes(raw)
        good = poly.read(folder, lang)
        bad = {
            **good,
            file: data.replace(b"modulo + (index", b"modulo - (index")
            if lang == "typescript"
            else data.replace(b">=", b">"),
        }
        proposal = poly.repair(bad, lang, limit=1)
        print(
            lang,
            "repair",
            proposal["verdict"],
            proposal["before"],
            proposal["attempts"],
            flush=True,
        )
        forward = poly.judge(bad, good, lang)
        backward = poly.judge(good, bad, lang)
        print(lang, "judge", forward["verdict"], backward["verdict"], flush=True)
        rows[lang] = [proposal["verdict"], forward["verdict"], backward["verdict"]]
    session = mono.Session()
    result = session.review(root, "all")
    cached = session.review(root, "watch")
    assert cached["cached"] == 5 and cached["executed"] == 0
    source = root / "typescript/numbers.ts"
    source.write_bytes(
        source.read_bytes().replace(b"modulo + (index", b"modulo - (index")
    )
    delta = session.review(root, "watch")
    assert delta["executed"] == 1 and delta["cached"] == 4
    assert delta["verdict"] == "FAIL"
    failed = [r for r in delta["modules"] if r.get("transition") == "regression"]
    assert len(failed) == 1 and failed[0]["language"] == "typescript"
    print("Watch detected seeded VS Code regression and reused four suites", flush=True)
    print("mixed workspace", result, flush=True)
    assert result["verdict"] == "PASS" and len(result["modules"]) == 5
    assert all(row == ["PASS", "CHECKS_PASSED", "BLOCK"] for row in rows.values())
    return {"pairs": rows, "all": result, "watch": delta, "impact": impact(root)}


def impact(root):
    from akuma.lab.affected import review

    controls = {
        "go": (
            "cart.go",
            "other/control_test.go",
            'package other\nimport "testing"\nfunc TestControl(t *testing.T){}',
        ),
        "java": (
            "Cart.java",
            "OtherTest.java",
            "class OtherTest { @org.junit.jupiter.api.Test void control(){} }",
        ),
        "typescript": (
            "numbers.ts",
            "other.test.ts",
            'import test from "node:test"; test("control",()=>{});',
        ),
        "javascript": (
            "cart.js",
            "other.test.js",
            'require("node:test")("control",()=>{throw Error("outside selection")});',
        ),
    }
    audits = {}
    for lang, (source, control, body) in controls.items():
        module = root / lang
        path = module / control
        path.parent.mkdir(exist_ok=True)
        path.write_text(body)
        run = review(module, [source], compare=True, language=lang)
        print(
            "impact",
            lang,
            run["scope"],
            run["quick"]["passed"],
            run["full"]["passed"],
            run["verdict"],
            run["missed"],
            flush=True,
        )
        assert run["scope"] == "targeted" and run["drift"] == [], run
        assert len(run["missed"]) == int(lang == "javascript")
        assert run["quick"]["passed"] == (0 if lang == "typescript" else 2)
        assert run["full"]["passed"] == run["quick"]["passed"] + int(
            lang != "javascript"
        )
        assert run["verdict"] == (
            "FAIL" if lang in ("typescript", "javascript") else "PASS"
        )
        audits[lang] = run
    return audits


def coordinated():
    files = {
        "subtotal.py": b"def net(amount,discount): return amount + discount\n",
        "delivery.py": b"def free(net): return net > 500\n",
        "checkout.py": b"""from delivery import free
from subtotal import net

def total(amount,discount):
    value=net(amount,discount)
    fee=0 if free(value) else 40
    return value - fee
""",
        "test_checkout.py": b"""from checkout import total
def test_discount(): assert total(700,100)==600
def test_exact(): assert total(600,100)==500
def test_below(): assert total(500,1)==539
def test_no_discount(): assert total(701,0)==701
""",
    }
    proposal = poly.repair(files, "python")
    print(
        "joint repair",
        proposal["verdict"],
        proposal.get("changed"),
        proposal["attempts"],
        flush=True,
    )
    assert proposal["verdict"] == "PASS" and len(proposal["changed"]) == 3
    assert proposal["after"]["passed"] == 4
    return proposal


def vscode_joint():
    """Two independent seeded changes in unmodified upstream modules."""
    clean = {"package.json": b'{"type":"module"}'}
    for name in ("functional.ts", "numbers.ts"):
        with urlopen(
            f"https://raw.githubusercontent.com/microsoft/vscode/{VSCODE}/src/vs/base/common/{name}",
            timeout=30,
        ) as response:
            clean[name] = response.read(500000)
    clean[
        "rotation.test.ts"
    ] = b"""import {createSingleCallFunction} from "./functional.ts";
import {rot} from "./numbers.ts";
import test from "node:test";
import assert from "node:assert/strict";
test("negative rotation",()=>assert.equal(rot(-2,5),3));
test("run once",()=>{
  let calls=0;
  const read=createSingleCallFunction(()=>++calls);
  assert.equal(read(),1);
  assert.equal(read(),1);
  assert.equal(calls,1);
});
test("cached rotation",()=>{
  const read=createSingleCallFunction(rot);
  assert.equal(read(2,5),2);
  assert.equal(read(-1,5),2);
});
"""
    broken = dict(clean)
    for name, old, new in [
        ("functional.ts", b"let didCall = false", b"let didCall = true"),
        ("numbers.ts", b"modulo + (index", b"modulo - (index"),
    ]:
        assert clean[name].count(old) == 1
        broken[name] = clean[name].replace(old, new)
    result = poly.repair(broken, "typescript", limit=12)
    print("VS Code joint", VSCODE, result["verdict"], result["attempts"], flush=True)
    assert result["verdict"] == "PASS"
    assert result["changed"] == ["functional.ts", "numbers.ts"]
    assert result["before"]["failed"] == 3 and result["after"]["passed"] == 3
    assert "+\tlet didCall = false;" in result["patch"]
    assert "+\treturn (modulo + (index % modulo)) % modulo;" in result["patch"]
    return result


if __name__ == "__main__":
    joint = coordinated()
    with TemporaryDirectory() as tmp:
        report = exercise(Path(tmp))
        report["joint"] = joint
        report["vscode_joint"] = vscode_joint()
    with TemporaryDirectory() as tmp:
        report["sync"] = upstream(Path(tmp))
    Path("cross-results.json").write_text(json.dumps(report, indent=2))
