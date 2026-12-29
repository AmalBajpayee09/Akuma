"""Read pinned Git blobs without checking out or running upstream code on the host."""

import json
import subprocess
import tempfile
from pathlib import Path

from akuma.lab import engine, languages

PROJECTS = {
    "go": ("kubernetes/kubernetes", "70d3cc986aa8221cd1dfb1121852688902d3bf53"),
    "java": ("apache/commons-lang", "29ccc7665f3bc5d84155a3092ab2209a053324e6"),
    "typescript": ("microsoft/vscode", "fabdb6a30b49f79a7aba0f2ad9df9b399473380f"),
    "javascript": ("lodash/lodash", "f299b52f39486275a9e6483b60a410e06520c538"),
    "python": ("python/cpython", "fdb81425a9ad683f8c24bf5cbedc9b96baf00cd2"),
}


def check(language, folder):
    name, sha = PROJECTS[language]
    root = folder / "module"
    root.mkdir()
    gitdir = folder / "objects"

    def git(*args):
        return subprocess.check_output(
            ["git", "--git-dir", str(gitdir), *args], timeout=180
        )

    git("init", "--bare", "-q")
    git(
        "fetch",
        "-q",
        "--depth=1",
        "--no-tags",
        "https://github.com/" + name + ".git",
        sha,
    )
    assert git("rev-parse", "FETCH_HEAD").decode().strip() == sha
    paths = (
        git("ls-tree", "-r", "-z", "--name-only", sha).decode().strip("\0").split("\0")
    )

    def read(path):
        return git("show", sha + ":" + path)

    if language == "python":
        for module in ("colorsys", "textwrap"):
            (root / ("pinned_" + module + ".py")).write_bytes(
                read("Lib/" + module + ".py")
            )
            tests = read("Lib/test/test_" + module + ".py").decode()
            tests = tests.replace(
                "import colorsys\n", "import pinned_colorsys as colorsys\n"
            ).replace("from textwrap import", "from pinned_textwrap import")
            assert "pinned_" + module in tests
            (root / ("test_" + module + ".py")).write_text(tests)
        probe = root / "test_control.py"
        control = "def test_control():\n    assert 2 == 3\n"

        def verify():
            result = engine.trial(engine.read(root), engine.image_id())
            return {
                "verdict": result["verdict"],
                "passed": result.get("passed"),
                "total": result.get("total"),
                "snapshot": result["snapshot"],
                "reason": result.get("reason"),
            }
    else:
        if language == "go":
            prefix = "staging/src/k8s.io/apimachinery/pkg/util/sets/"
            for path in paths:
                if (
                    path.startswith(prefix)
                    and path.endswith(".go")
                    and "/" not in path[len(prefix) :]
                ):
                    (root / Path(path).name).write_bytes(read(path))
            # Keep package identity for the external sets_test package without pulling the monorepo toolchain.
            (root / "go.mod").write_text(
                "module k8s.io/apimachinery/pkg/util/sets\n\ngo 1.23\n"
            )
            probe = root / "control_test.go"
            control = 'package sets\nimport "testing"\nfunc TestControl(t *testing.T){t.Fatal("negative control")}\n'
        elif language == "java":
            (root / "BitField.java").write_bytes(
                read("src/main/java/org/apache/commons/lang3/BitField.java")
            )
            (
                root / "FieldTest.java"
            ).write_text("""import org.apache.commons.lang3.BitField;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
public class FieldTest {
    final BitField bits = new BitField(12);
    @Test void extract(){assertEquals(3,bits.getValue(15));}
    @Test void clear(){assertEquals(3,bits.clear(15));}
    @Test void set(){assertEquals(15,bits.set(3));}
}""")
            probe = root / "ControlTest.java"
            control = "public class ControlTest { @org.junit.jupiter.api.Test void check(){throw new AssertionError();} }"
        else:
            ts = language == "typescript"
            if ts:
                (root / "numbers.ts").write_bytes(read("src/vs/base/common/numbers.ts"))
                header = 'import {clamp} from "./numbers.ts";'
                ext = ".ts"
            else:
                (root / "lodash.js").write_bytes(read("lodash.js"))
                header = 'import lib from "./lodash.js"; const {clamp}=lib;'
                ext = ".mjs"
            (root / ("numbers.test" + ext)).write_text(
                header
                + """
import test from "node:test";
import assert from "node:assert/strict";
for (const [n,want] of [[-1,0],[0,0],[3,3],[10,10],[12,10]]) {
  test(String(n),()=>assert.equal(clamp(n,0,10),want));
}
"""
            )
            probe = root / ("control.test" + ext)
            control = 'import test from "node:test";test("negative",()=>{throw Error("negative control")});'

        def verify():
            result = languages.verify(root, language)
            return {
                **result["runs"][0],
                "verdict": result["verdict"],
                "snapshot": result["snapshot"],
                "image": result["image"],
            }

    clean = verify()
    print(
        name,
        sha,
        "tracked",
        len(paths),
        "selected",
        len(list(root.iterdir())),
        "baseline",
        clean,
        flush=True,
    )
    assert clean["verdict"] == "PASS" and clean["passed"] >= 2
    probe.write_text(control)
    negative = verify()
    print(name, "negative", negative, flush=True)
    assert negative["verdict"] == "FAIL" and negative["passed"] == clean["passed"]
    return {
        "repo": name,
        "sha": sha,
        "tracked": len(paths),
        "baseline": clean,
        "negative": negative,
    }


if __name__ == "__main__":
    results = {}
    for language in PROJECTS:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                results[language] = check(language, Path(tmp))
            except (
                AssertionError,
                OSError,
                ValueError,
                subprocess.SubprocessError,
                RuntimeError,
                KeyError,
            ) as exc:
                print(language, type(exc).__name__, flush=True)
    Path("language-results.json").write_text(json.dumps(results, indent=2))
    assert set(results) == set(PROJECTS)
