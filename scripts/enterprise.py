"""Service-backed integration checks for pinned disposable benchmark hosts."""

import re
import subprocess

KUBE_IMAGE = """FROM registry.k8s.io/etcd:3.5.16-0 AS server
FROM golang:1.23.12-bookworm
COPY --from=server /usr/local/bin/etcd /usr/local/bin/etcd
RUN etcd --version
"""

DESKTOP_IMAGE = """FROM akuma-vscode:local
USER root
RUN apt-get update && apt-get install -y --no-install-recommends xvfb xauth libgtk-3-0 libasound2 libnss3 libgbm1 libxss1 libxtst6 libdrm2 libxkbcommon0 libx11-xcb1 fonts-liberation && rm -rf /var/lib/apt/lists/*
RUN node /opt/akuma/node_modules/electron/install.js
RUN npm_config_disturl=https://electronjs.org/headers npm_config_runtime=electron npm_config_target=32.2.6 npm_config_build_from_source=true npm rebuild @vscode/sqlite3 --foreground-scripts
USER 65534:65534
"""


def prepare(profile, folder):
    image = f"akuma-{profile}:services"
    recipe = KUBE_IMAGE if profile == "kubernetes" else DESKTOP_IMAGE
    work = folder / "empty"
    work.mkdir()
    subprocess.run(
        ["docker", "build", "-f", "-", "-t", image, str(work)],
        input=recipe.encode(),
        check=True,
        timeout=420,
    )
    return image


def configure(argv, profile):
    if profile == "kubernetes":
        # Upstream's integration framework starts local etcd for each suite.
        argv[-1] = (
            argv[-1]
            .replace("set -- ./...", "etcd --version\nset -- ./...")
            .replace("-timeout=120s", "-timeout=300s")
        )
        return
    # Only the pinned, disposable Docker job runs the desktop test binary.
    argv[-1] = argv[-1].replace(
        "npm run test-node -- --reporter dot",
        """xvfb-run -a /opt/akuma/node_modules/electron/dist/electron test/unit/electron/index.js --disable-dev-shm-usage --no-sandbox --disable-gpu --reporter dot --crash-reporter-directory=/work/crashes""",
    )
    argv.remove("--ipc=none")
    argv.insert(argv.index("--workdir=/work"), "--shm-size=256m")


def packages(log):
    rows = {}
    for line in log.splitlines():
        match = re.match(r"^(ok|FAIL)[ \t]+(k8s\.io/[^\s]+)(.*)$", line)
        if match:
            state, name, extra = match.groups()
            rows[name] = (
                "pass"
                if state == "ok"
                else "build"
                if "[build failed]" in extra
                else "failed"
            )
    return rows
