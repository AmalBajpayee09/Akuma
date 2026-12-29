import runpy
from pathlib import Path

from akuma.lab.workspace import PROFILES

profile = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "enterprise.py"))


def test_go_packages():
    report = profile["packages"](
        "ok  \tk8s.io/foo\t0.01s\nFAIL\tk8s.io/bar [build failed]\nFAIL\tk8s.io/api\t4.00s\nFAIL\n"
    )
    assert report == {
        "k8s.io/foo": "pass",
        "k8s.io/bar": "build",
        "k8s.io/api": "failed",
    }
    cmd = ["--network=none", PROFILES["kubernetes"]]
    profile["configure"](cmd, "kubernetes")
    assert "etcd --version" in cmd[-1] and "./..." in cmd[-1] and "staging" in cmd[-1]


def test_desktop():
    cmd = [
        "--network=none",
        "--read-only",
        "--ipc=none",
        "--workdir=/work",
        PROFILES["vscode"],
    ]
    profile["configure"](cmd, "vscode")
    assert "test/unit/electron/index.js" in cmd[-1] and "test-node" not in cmd[-1]
    assert "--network=none" in cmd and "--read-only" in cmd and "--shm-size=256m" in cmd
