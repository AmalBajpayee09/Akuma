"""Run a complete sanitized source tree in a prepared local toolchain image."""

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

from akuma.runtime.runner import command, execute

PROFILES = {
    "python": "python -m pytest -q",
    "node": "npm test --workspaces --if-present --include-workspace-root",
    "go": "go test -mod=vendor -count=1 ./...",
    "maven": "mvn -o -B -Dmaven.repo.local=/work/home/.m2/repository test",
    "gradle": "gradle --offline --no-daemon test",
    "kubernetes": """set -- ./...
for dir in staging/src/k8s.io/*; do
  if [ -f "$dir/go.mod" ]; then set -- "$@" "./$dir/..."; fi
done
go test -mod=vendor -count=1 -p 4 -timeout=120s "$@" """,
    "vscode": "node /opt/compile.cjs && npm run test-node -- --reporter dot",
}
SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".ssh",
    ".aws",
    ".kube",
    ".venv",
    "node_modules",
    "__pycache__",
    ".gradle",
    ".m2",
    ".npmrc",
    ".netrc",
    ".pypirc",
    ".yarnrc.yml",
    ".docker",
}
PREP = """set -eu
mkdir -p /work/home /work/tree /work/tmp
export HOME=/work/home TMPDIR=/work/tmp GOCACHE=/work/cache GOMODCACHE=/work/home/go/pkg/mod GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local npm_config_offline=true PIP_NO_INDEX=1 GRADLE_USER_HOME=/work/home/.gradle
cp -R /input/. /work/tree/
cd /work/tree
if [ -d /opt/akuma/home ]; then cp -R /opt/akuma/home/. /work/home/; fi
if [ -d /opt/akuma/node_modules ]; then ln -s /opt/akuma/node_modules node_modules; fi
if [ -d /opt/akuma/wheels ]; then python -m pip install --no-index --find-links=/opt/akuma/wheels --require-hashes --target=/work/python -r requirements.txt; export PYTHONPATH=/work/python; fi
"""


def stage(root, dest):
    root = root.resolve(strict=True)
    if (
        not root.is_dir()
        or root in (root.parent, Path.home())
        or dest.resolve().is_relative_to(root)
    ):
        raise ValueError("select a checkout")
    dest.mkdir()
    dest.chmod(0o755)
    h = hashlib.sha256()
    files = size = links = 0

    def fail(e):
        raise e

    for base, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith(".env"))
        for name in sorted(names + dirs):
            if (
                name in SKIP
                or name.startswith(".env")
                or name.endswith((".pem", ".p12", ".key"))
            ):
                continue
            path = Path(base) / name
            rel = path.relative_to(root)
            out = dest / rel
            if path.is_symlink():
                value = os.readlink(path)
                if os.path.isabs(value) or not path.resolve().is_relative_to(root):
                    raise ValueError("external link")
                out.symlink_to(value, target_is_directory=path.is_dir())
                data = value.encode()
                links += 1
                mode = b"L"
            elif path.is_dir():
                out.mkdir()
                out.chmod(0o755)
                continue
            elif path.is_file() and path.stat().st_size <= 128_000_000:
                data = path.read_bytes()
                out.write_bytes(data)
                mode = b"X" if path.stat().st_mode & 0o111 else b"F"
                out.chmod(0o755 if mode == b"X" else 0o644)
            else:
                raise ValueError("unsupported file")
            files += 1
            size += len(data)
            if files > 200000 or size > 2_000_000_000:
                raise ValueError("tree limit")
            h.update(
                mode + rel.as_posix().encode() + b"\0" + hashlib.sha256(data).digest()
            )
    if not files:
        raise ValueError("empty snapshot")
    return {"files": files, "links": links, "bytes": size, "snapshot": h.hexdigest()}


def verify(repo, profile, image, timeout=900, memory=4096):
    if (
        profile not in PROFILES
        or not re.fullmatch(r"[a-z0-9][a-z0-9./:_-]{0,180}", image)
        or not 30 <= timeout <= 3600
        or not 1024 <= memory <= 12288
    ):
        raise ValueError("invalid workspace settings")
    ident = (
        subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image],
            timeout=10,
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )
    if not re.fullmatch("sha256:[a-f0-9]{64}", ident):
        raise ValueError("invalid image")
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp).resolve() / "input"
        info = stage(repo, dest)
        argv = command("pytest", True, dest)
        argv = argv[: argv.index("--workdir=/tmp")]
        opts = {
            "--cpus": "4",
            "--memory": f"{memory}m",
            "--memory-swap": f"{memory}m",
            "--pids-limit": "512",
            "--ulimit": "nofile=4096:4096",
        }
        argv = [
            arg.split("=")[0] + "=" + opts[arg.split("=")[0]]
            if arg.split("=")[0] in opts
            else arg
            for arg in argv
        ]
        argv.extend(
            [
                f"--tmpfs=/work:rw,nosuid,nodev,exec,size={memory * 3 // 4}m,mode=1777",
                "--workdir=/work",
                "--entrypoint=/bin/sh",
                ident,
                "-c",
                PREP + PROFILES[profile],
            ]
        )
        meta, output = execute(argv, Path(temp), timeout)
        output = re.sub(r"\x1b\[[0-9;]*m", "", output)
        verdict = (
            "INCONCLUSIVE"
            if meta["timeout"]
            else "FAIL"
            if meta["exit_code"]
            else "PASS"
        )
        summary = {
            "feature": "workspace",
            "profile": profile,
            "image": ident,
            **info,
            **meta,
            "verdict": verdict,
        }
        if profile in ("go", "kubernetes"):
            summary.update(
                packages_passed=len(re.findall(r"^ok\s+", output, re.MULTILINE)),
                packages_failed=len(re.findall(r"^FAIL\s+", output, re.MULTILINE)),
            )
        if profile == "vscode":
            for count, key in re.findall(
                r"(\d+) (passing|failing|pending|transpiled)\b", output
            ):
                summary[key] = int(count)
        summary["diagnostics"] = [
            key
            for key in (
                "no space left",
                "out of memory",
                "cannot find module",
                "permission denied",
                "no such file",
                "timed out",
                "connection refused",
                "not found",
                "build failed",
                "no tests ran",
                "missing script",
                "no workspaces found",
                "no tests found",
            )
            if key in output.lower()
        ]
        if verdict == "PASS" and (
            ("packages_passed" in summary and not summary["packages_passed"])
            or (profile == "vscode" and not summary.get("passing"))
            or "no tests found" in summary["diagnostics"]
        ):
            summary["verdict"] = "INCONCLUSIVE"
        return summary
