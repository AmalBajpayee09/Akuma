"""Controlled faults in pinned upstream packages. Run only on disposable Docker hosts."""

import json
import subprocess
import tempfile
from pathlib import Path

from akuma import run_project
from akuma.core.models import digest
from akuma.evidence.capsule import export, replay
from akuma.intelligence.graph import analyze
from akuma.lab import engine
from akuma.lab.affected import review

PROJECTS = {
    "jinja": ("pallets/jinja", "3.1.6", "15206881c006c79667fe5154fe80c01c65410679"),
    "django": ("django/django", "5.2.1", "bc833e8883db4a333a6485d91637b78c85e2b13b"),
}


def target(values, observe="value"):
    first, *extra = [dict(argument=k, expected=v) for k, v in values]
    return dict(reproduction=first, held_out=extra, observe=observe)


def prepare(name, src, root):
    revision = PROJECTS[name][2]

    def git(*args):
        return subprocess.check_output(["git", "-C", str(src), *args], timeout=30)

    if git("rev-parse", "HEAD").decode().strip() != revision:
        raise ValueError("wrong source revision")

    def copy(path, dest=None, mutation=None):
        data = git("show", f"{revision}:{path}")
        if mutation:
            before, after = mutation
            assert data.count(before) == 1
            data = data.replace(before, after)
        out = root / (dest or path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)

    if name == "jinja":
        mutations = {
            "filters.py": (b"elif bytes < base:", b"elif bytes <= base:"),
            "environment.py": (b"if size == 0:", b"if size < 0:"),
        }
        for path in sorted((src / "src/jinja2").glob("*.py")):
            copy(
                "src/jinja2/" + path.name,
                "jinja2/" + path.name,
                mutations.get(path.name),
            )
        for part in (
            "conftest",
            "test_filters",
            "test_tests",
            "test_lexnparse",
            "test_core_tags",
        ):
            copy(f"tests/{part}.py")
        tests = """from jinja2.filters import do_filesizeformat
from jinja2.environment import create_cache
def test_unit():
    assert do_filesizeformat(1000) == '1.0 kB'
def test_disabled():
    assert type(create_cache(0)).__name__ == 'NoneType'
"""
        spec = target(
            [(1000, "1.0 kB"), (1, "1 Byte"), (999, "999 Bytes"), (2000, "2.0 kB")]
        )
        spec["additional"] = [
            target(
                [(0, "NoneType"), (-1, "dict"), (1, "LRUCache"), (64, "LRUCache")],
                "type",
            )
        ]
    else:
        copy("django/__init__.py")
        for part in (
            "__init__",
            "version",
            "regex_helper",
            "functional",
            "inspect",
            "termcolors",
            "lorem_ipsum",
        ):
            copy(
                f"django/utils/{part}.py",
                mutation=(b"if count > c:", b"if count < c:")
                if part == "lorem_ipsum"
                else None,
            )
        for part in ("inspect", "termcolors", "lorem_ipsum"):
            copy(f"tests/utils_tests/test_{part}.py", f"tests/test_{part}.py")
        tests = """from django.utils.lorem_ipsum import words
def test_count():
    assert words(2) == 'lorem ipsum'
"""
        spec = target(
            [
                (2, "lorem ipsum"),
                (1, "lorem"),
                (3, "lorem ipsum dolor"),
                (4, "lorem ipsum dolor sit"),
            ]
        )
    (root / "test_examples.py").write_bytes(tests.encode())
    spec.update(
        revision=revision,
        hashes={
            p.relative_to(root).as_posix(): digest(p.read_bytes())
            for p in root.rglob("*.py")
        },
    )
    path = root.parent / "spec.json"
    path.write_text(json.dumps(spec))
    return path


def main():
    for name, (repo, tag, revision) in PROJECTS.items():
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "source"
            root = Path(tmp) / "snapshot"
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--quiet",
                    "--depth=1",
                    "--branch",
                    tag,
                    "https://github.com/" + repo + ".git",
                    str(src),
                ],
                check=True,
                timeout=120,
            )
            spec = prepare(name, src, root)
            if name == "django":
                path = "django/utils/lorem_ipsum.py"
                # Static only, separate from the small mutated Docker fixture.
                library = {}
                for prefix in ("django", "tests/utils_tests"):
                    for key, data in engine.read(src / prefix).items():
                        if key.endswith(".py"):
                            library[prefix + "/" + key] = data
                graph = analyze(library, [path])
                print(
                    "Django static graph",
                    graph["files"],
                    graph["edges"],
                    graph["matched"],
                    graph["fallback"],
                    flush=True,
                )
                assert graph["files"] > 500 and graph["matched"] > 0
                audit = review(root, [path], compare=True)
                print(
                    "Django seeded impact",
                    audit["scope"],
                    audit["chains"],
                    audit["fallback"],
                    audit["quick"],
                    audit["full"],
                    flush=True,
                )
                assert audit["verdict"] == "FAIL"
                assert (
                    audit["quick"]["failures"]
                    and not audit["missed"]
                    and not audit["drift"]
                )
                assert [path, "tests/test_lorem_ipsum.py"] in audit["chains"]
            r = run_project(
                root,
                docker=True,
                mode="repair",
                spec=spec,
                provider="ollama",
                model="qwen2.5-coder:1.5b",
            )
            attempts = [e["lines"] for e in r.events if e["stage"] == "EVALUATE"]
            print(
                json.dumps(
                    dict(
                        repo=repo,
                        revision=revision,
                        mutated=True,
                        baseline=len(r.cases),
                        failed=[c.id for c in r.cases if c.status != "pass"][:10],
                        attempts=attempts,
                        regression=len(r.regression),
                        challenge=len(r.challenger),
                        verdict=r.verdict,
                        reason=r.reason,
                        exit_codes=[
                            e["exit_code"] for e in r.events if "exit_code" in e
                        ],
                    )
                ),
                flush=True,
            )
            assert r.verdict == "VERIFIED"
            assert len(r.cases) >= (150 if name == "jinja" else 25)
            assert r.candidate_diff.count("--- a/") == (2 if name == "jinja" else 1)
            archive = Path(tmp) / "proof.zip"
            subprocess.run(
                ["akuma", "verify", "--run-id", r.run_id], check=True, timeout=30
            )
            export(r.run_id, archive)
            again = replay(archive, root, docker=True, spec=spec)
            assert again.verdict == "VERIFIED" and again.provider == "reviewed"
            print(repo, "fresh Docker replay passed", flush=True)


if __name__ == "__main__":
    main()
