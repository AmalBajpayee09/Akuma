"""Exercise the installed runner inside a disposable Linux container."""

import json
import subprocess
import tempfile
from pathlib import Path

from akuma import run_project
from akuma.runtime.runner import command, execute

CHECKS = """
import os, pathlib, socket
def test_identity():
    assert os.getuid()==65534 and os.getgid()==65534
    status=dict(line.split(':',1) for line in pathlib.Path('/proc/self/status').read_text().splitlines() if ':' in line)
    assert int(status['CapEff'],16)==0
    assert int(status['NoNewPrivs'])==1
    assert int(status["Seccomp"])==2
    import resource
    assert resource.getrlimit(resource.RLIMIT_NOFILE)==(256,256)
def test_network():
    assert {name for _,name in socket.if_nameindex()}=={'lo'}
def test_mounts():
    assert not pathlib.Path('/var/run/docker.sock').exists()
    assert not pathlib.Path('/input/.git').exists()
    assert os.statvfs('/input').f_flag & os.ST_RDONLY
    assert os.statvfs("/tmp").f_flag & os.ST_NOEXEC
    assert os.statvfs('/').f_flag & os.ST_RDONLY
    pathlib.Path('/tmp/scratch').write_text('ok')
def test_limits():
    root=pathlib.Path('/sys/fs/cgroup')
    assert int((root/'memory.max').read_text())==512*1024*1024
    assert int((root/'pids.max').read_text())==96
    quota,period=map(int,(root/'cpu.max').read_text().split())
    assert quota==period
"""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        root.chmod(0o755)
        path = root / "test_controls.py"
        path.write_text(CHECKS)
        r = run_project(root, docker=True)
        print(
            json.dumps(
                {
                    "status": r.status,
                    "reason": r.reason,
                    "checks": [(c.id, c.status) for c in r.cases],
                }
            ),
            flush=True,
        )
        assert r.status == "PASSED" and len(r.cases) == 4
        path.write_text("def test_wait():\n    import time\n    time.sleep(60)\n")
        argv = command("pytest", True, root)
        meta, _ = execute(argv, root, 3)
        assert meta["timeout"] and meta["exit_code"] != 0
        assert not subprocess.check_output(
            ["docker", "ps", "-aq", "--filter", "name=" + argv[5]]
        ).strip()
        print("Timeout and container removal confirmed")


if __name__ == "__main__":
    main()
