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


def test_large_go_log_preserves_status_and_tail():
    import os
    import subprocess
    import tempfile

    if os.name == "nt":
        return
    with tempfile.TemporaryDirectory() as tmp:
        script = (
            profile["compact"]("go test ./...")
            .replace("/work/exit", tmp + "/status")
            .replace("/opt/public-fixtures", tmp + "/absent")
        )
        mock = """go() {
        awk 'BEGIN { for(i=0;i<100000;i++) print "ordinary noisy output is ignored including large diffs between Kubernetes objects" }'
        echo '--- FAIL: TestRead (0.4s)'
        echo 'panic: test timed out after 5m0s'
        echo '    read_test.go:42: missing metadata'
        echo 'FAIL k8s.io/broken 2s'
        echo 'ok k8s.io/good 1s'
        return 1
        }
        """
        run = subprocess.run(
            ["sh", "-ec", mock + script],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert run.returncode == 1 and len(run.stdout) < 500
        assert "TestRead" in run.stdout and "AKUMA_PACKAGE_STREAM_END" in run.stdout
        assert "read_test.go:42: missing metadata" in run.stdout
        assert profile["interruptions"](run.stdout) == {
            "k8s.io/broken": "go-test-timeout"
        }
        assert profile["packages"](run.stdout) == {
            "k8s.io/good": "pass",
            "k8s.io/broken": "failed",
        }


def test_continuation_scope():
    cmd = [PROFILES["kubernetes"]]
    profile["configure"](cmd, "kubernetes", True)
    assert "export KUBEADM_PATH=" in cmd[-1] and "go build -mod=vendor" in cmd[-1]
    assert (
        "test/list" in cmd[-1]
        and "./cmd/kubeadm/test/cmd" in cmd[-1]
        and "staging/src/k8s.io" in cmd[-1]
    )
    assert "set -- ./..." not in cmd[-1]
    script = cmd[-1]
    assert "gitVersion=v1.32.0" in script and "k8s.io/component-base/version" in script
    assert (
        script.index("etcd --data-dir=")
        < script.index("/health")
        < script.index("go test ")
    )
    assert "http://127.0.0.1:2379" in script and "trap 'kill" in script
    import os
    import subprocess

    if os.name != "nt":
        subprocess.run(["sh", "-n"], input=script, text=True, check=True)


def test_focused_kubernetes_packages():
    cmd = [PROFILES["kubernetes"]]
    profile["configure"](cmd, "kubernetes", True, True)
    script = cmd[-1]
    assert "go list " not in script and "for dir in staging" not in script
    assert "set -- " + " ".join(profile["FOCUS"]) in script
    assert "go build -mod=vendor -p 4" in script
    assert "go test -mod=vendor -count=1 -p 1" in script
    assert "gitCommit=70d3cc9" in script and "buildDate=$built" in script
    assert "gitTreeState=archive" in script
    assert "-timeout=900s" in script


def test_service_limits_stay_failed():
    log = """FAIL k8s.io/cli 1s
DETAIL k8s.io/cli TestInit no default routes found, cannot use unspecified bind address
FAIL k8s.io/api 300s
DETAIL k8s.io/api panic: test timed out after 5m0s
FAIL k8s.io/other 2s
DETAIL k8s.io/other test assertion failed
DETAIL k8s.io/truncated"""
    assert profile["interruptions"](log) == {
        "k8s.io/cli": "no-default-route",
        "k8s.io/api": "go-test-timeout",
    }
    assert list(profile["packages"](log).values()) == ["failed"] * 3
