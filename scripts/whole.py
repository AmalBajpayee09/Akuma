"""Full pinned checkout scans and native test attempts on ephemeral Docker hosts."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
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


def main(profile, folder, services=False, remaining=False, focused=False):
    if focused and not remaining:
        raise ValueError("focused checks require continuation")
    if remaining and (not services or profile != "kubernetes"):
        raise ValueError("continuation requires the Kubernetes services profile")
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
    public_fixtures = {}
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
        # Only regular files from this verified, hard-coded public tree.
        # Private CLI snapshots keep the normal credential filters.
        if (
            services
            and profile == "kubernetes"
            and mode == b"100644"
            and name.endswith((b".pem", b".key"))
            and any(part in name.split(b"/") for part in (b"testdata", b"fixtures"))
        ):
            public_fixtures[name.decode()] = data
        count += 1
        tests += name.endswith((b"_test.go", b".test.ts", b".test.js"))
    report = {
        "repository": repo,
        "scope": "three previously failing packages"
        if focused
        else "kubeadm CLI, root from test/list and all staging modules"
        if remaining
        else "full command",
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
    elif not services:
        subprocess.run(["docker", "pull", image], check=True, timeout=240)
    if services:
        import enterprise

        image = enterprise.prepare(profile, folder, public_fixtures)
        report["public_test_fixtures"] = len(public_fixtures)
        report["services"] = "etcd" if profile == "kubernetes" else "electron"
        save()
    from akuma.lab import workspace

    original = workspace.execute

    # Pinned public fixtures can require a non-loopback interface.
    isolated = profile == "vscode" or services
    # Use an empty, gateway-less internal bridge with no other endpoints.
    # Fail closed if the daemon lacks isolated gateway mode.
    bridge = "akuma-test-" + uuid.uuid4().hex
    if isolated:
        subprocess.run(
            [
                "docker",
                "network",
                "create",
                "--internal",
                "--driver=bridge",
                "--opt=com.docker.network.bridge.gateway_mode_ipv4=isolated",
                "--opt=com.docker.network.bridge.enable_icc=false",
                bridge,
            ],
            check=True,
            timeout=30,
        )

    def public_run(*args):
        if isolated:
            argv = args[0]
            index = argv.index("--network=none")
            argv[index : index + 1] = ["--network=" + bridge, "--dns=127.0.0.1"]
            argv[-1] = (
                "set -eu\nif grep -q '^[^[:space:]]*[[:space:]]*00000000[[:space:]]' /proc/net/route; then exit 80; fi\n"
                + argv[-1]
            )
        if profile == "kubernetes":
            # Only on disposable benchmark hosts. A cold full Go build exceeds
            # the bounded in-memory scratch space. --rm drops this anonymous
            # Docker volume. Never mount a host cache or reuse across projects.
            argv = args[0]
            argv.insert(argv.index("--workdir=/work"), "--volume=/var/tmp")
            argv[-1] = argv[-1].replace(
                "GOCACHE=/work/cache", "GOCACHE=/var/tmp/cache GOTMPDIR=/var/tmp"
            )
        if services:
            enterprise.configure(args[0], profile, remaining, focused)
        meta, log = original(*args)
        if services and profile == "vscode":
            import collections
            import re

            lines = collections.deque(
                (
                    row[:340]
                    for row in log.splitlines()
                    if re.search(
                        r"Cannot find|Cannot load|ERR_MODULE|Error:|\d+\) ", row
                    )
                ),
                maxlen=24,
            )
            report["desktop_diagnostics"] = list(lines)
            print("DESKTOP", json.dumps(list(lines)), flush=True)
        if services and profile == "kubernetes":
            rows = enterprise.packages(log)
            report["stream_complete"] = "AKUMA_PACKAGE_STREAM_END" in log
            report["failure_context"] = [
                line[:900] for line in log.splitlines() if line.startswith("DETAIL ")
            ]
            print(
                "FAILURE EXAMPLES",
                json.dumps(report["failure_context"][:6]),
                flush=True,
            )
            report["interruptions"] = enterprise.interruptions(log)
            print("INTERRUPTIONS", report["interruptions"], flush=True)
            report["packages"] = rows
            print(
                "STREAM COMPLETE",
                report["stream_complete"],
                "KUBEADM CLI",
                rows.get("k8s.io/kubernetes/cmd/kubeadm/test/cmd"),
                flush=True,
            )
            report["observed_counts"] = {
                s: list(rows.values()).count(s) for s in ("pass", "build", "failed")
            }
            report["possibly_truncated"] = len(log.encode()) >= 6000000
            print("PACKAGE COUNTS", report["observed_counts"], flush=True)
            print(
                "FIRST FAILURES",
                [n for n, status in rows.items() if status != "pass"][:15],
                flush=True,
            )
            save()
        # Only these two public benchmark checkouts. Never emit private workspace logs.
        print(
            "PUBLIC SAMPLE", json.dumps(log[:1400] + " ... " + log[-1800:]), flush=True
        )
        return meta, log

    workspace.execute = public_run
    try:
        result = verify(
            root,
            profile,
            image,
            (2700 if services else 1500) if profile == "kubernetes" else 900,
            11264,
        )
    finally:
        workspace.execute = original
        if isolated:
            subprocess.run(["docker", "network", "rm", bridge], check=True, timeout=30)
            report["network"] = (
                "dedicated internal isolated bridge without a default route"
            )
    if remaining and (
        not report["stream_complete"]
        or "k8s.io/kubernetes/cmd/kubeadm/test/cmd" not in report["packages"]
    ):
        result["verdict"] = "INCONCLUSIVE"
    if focused and set(report.get("packages", {})) != set(enterprise.FOCUS):
        result["verdict"] = "INCONCLUSIVE"
    report["execution"] = result
    print("NATIVE", result, flush=True)
    save()
    if result["verdict"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(
            sys.argv[1],
            Path(folder),
            "--services" in sys.argv[2:],
            "--remaining" in sys.argv[2:],
            "--focused" in sys.argv[2:],
        )
