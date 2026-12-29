"""Full pinned checkout scans and native test attempts on ephemeral Docker hosts."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from akuma.lab.workspace import verify

PROJECTS = {
    "kubernetes": (
        "kubernetes/kubernetes",
        "70d3cc986aa8221cd1dfb1121852688902d3bf53",
        "golang:1.23.12-bookworm",
    ),
    "vscode": (
        "microsoft/vscode",
        "fabdb6a30b49f79a7aba0f2ad9df9b399473380f",
        "akuma-vscode:local",
    ),
}


def main(profile, folder):
    repo, sha, image = PROJECTS[profile]
    root = folder / "source"
    subprocess.run(["git", "init", "-q", str(root)], check=True)

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null", *args],
            timeout=180,
        )

    git(
        "fetch",
        "--depth=1",
        "--no-tags",
        "-q",
        "https://github.com/" + repo + ".git",
        sha,
    )
    assert git("rev-parse", "FETCH_HEAD").decode().strip() == sha
    git("checkout", "--detach", "-q", sha)
    rows = git("ls-tree", "-rz", sha).rstrip(b"\0").split(b"\0")
    count = tests = submodules = restored = 0
    for row in rows:
        meta, name = row.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if kind != b"blob":
            submodules += 1
            continue
        path = root / name.decode()
        data = str(path.readlink()).encode() if mode == b"120000" else path.read_bytes()
        if (
            mode != b"120000"
            and hashlib.sha1(
                b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False
            ).hexdigest()
            != oid.decode()
        ):
            # Checkout attributes may convert line endings. Restore the exact pinned bytes.
            data = git("cat-file", "blob", oid.decode())
            path.write_bytes(data)
            restored += 1
        assert (
            hashlib.sha1(
                b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False
            ).hexdigest()
            == oid.decode()
        )
        count += 1
        tests += name.endswith((b"_test.go", b".test.ts", b".test.js"))
    report = {
        "repository": repo,
        "revision": sha,
        "verified_blobs": count,
        "restored": restored,
        "submodules": submodules,
        "test_files_in_tree": tests,
    }
    print("TREE", report, flush=True)

    def save():
        Path(profile + ".json").write_text(json.dumps(report, indent=2))

    save()
    if profile == "vscode":
        build = folder / "image"
        shutil.copytree("containers/upstream", build)
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(root / name, build / name)
        subprocess.run(
            ["docker", "build", "-t", image, str(build)], check=True, timeout=420
        )
    else:
        subprocess.run(["docker", "pull", image], check=True, timeout=240)
    from akuma.lab import workspace

    original = workspace.execute

    def public_run(*args):
        if profile == "kubernetes":
            # Only on disposable benchmark hosts. A cold full Go build exceeds
            # the bounded in-memory scratch space. --rm drops this anonymous
            # Docker volume. Never mount a host cache or reuse across projects.
            argv = args[0]
            argv.insert(argv.index("--workdir=/work"), "--volume=/var/tmp")
            argv[-1] = argv[-1].replace(
                "GOCACHE=/work/cache", "GOCACHE=/var/tmp/cache GOTMPDIR=/var/tmp"
            )
        meta, log = original(*args)
        # Only these two public benchmark checkouts. Never emit private workspace logs.
        print(
            "PUBLIC SAMPLE", json.dumps(log[:1400] + " ... " + log[-1800:]), flush=True
        )
        return meta, log

    workspace.execute = public_run
    try:
        result = verify(
            root, profile, image, 1500 if profile == "kubernetes" else 900, 11264
        )
    finally:
        workspace.execute = original
    report["execution"] = result
    print("NATIVE", result, flush=True)
    save()
    if result["verdict"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(sys.argv[1], Path(folder))
