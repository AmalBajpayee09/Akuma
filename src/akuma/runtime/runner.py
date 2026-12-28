import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from akuma.testing.adapters import PYTEST


def command(adapter, docker, root):
    if adapter == "pytest":
        argv = ["python" if docker else sys.executable, "-B", "-c", PYTEST]
    elif adapter == "npm":
        argv = [
            "npm.cmd" if os.name == "nt" and not docker else "npm",
            "--silent",
            "--offline",
            "test",
        ]
    else:
        raise ValueError("unsupported adapter")
    if not docker:
        return argv
    # A prepared local image must contain Python, pytest and (optionally) Node.
    return [
        "docker",
        "run",
        "--pull=never",
        "--rm",
        "--name",
        "akuma-" + uuid.uuid4().hex,
        "--network=none",
        "--read-only",
        "--log-driver=none",
        "--env=PYTHONHASHSEED=0",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--cpus=1",
        "--memory=512m",
        "--pids-limit=96",
        "--ulimit=nofile=256:256",
        "--ipc=none",
        "--memory-swap=512m",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=128m",
        "--env=HOME=/tmp",
        "--env=PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--mount",
        f"type=bind,src={root},dst=/input,readonly",
        "--workdir=/tmp",
        "--entrypoint=python",
        "akuma-runner:local",
        "-I",
        "-c",
        WRAPPER,
        *argv,
    ]


def execute(argv, cwd, timeout, cancel=None):
    env = {
        k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ
    }
    env.update(
        HOME=str(cwd),
        USERPROFILE=str(cwd),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTHONHASHSEED="0",
        PYTHONIOENCODING="utf-8",
    )
    data = bytearray()

    def drain(pipe):
        while block := pipe.read(8192):
            data.extend(
                block[
                    : max(0, (6000000 if argv[0] == "docker" else 262144) - len(data))
                ]
            )

    start = time.monotonic()
    proc = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=os.name != "nt",
    )
    thread = threading.Thread(target=drain, args=(proc.stdout,), daemon=True)
    thread.start()
    timed_out = False
    try:
        while proc.poll() is None:
            if cancel is not None and cancel.is_set():
                raise KeyboardInterrupt
            remaining = timeout - (time.monotonic() - start)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            try:
                proc.wait(timeout=min(remaining, 0.1))
            except subprocess.TimeoutExpired:
                continue
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        if proc.poll() is None:
            if argv[0] == "docker":
                try:
                    subprocess.run(
                        ["docker", "rm", "-f", argv[5]], timeout=5, capture_output=True
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True
                )
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            proc.wait()
        thread.join(timeout=1)
    return dict(
        exit_code=proc.returncode,
        timeout=timed_out,
        duration_ms=int((time.monotonic() - start) * 1000),
    ), data.decode(errors="replace")


def read_result(root: Path, name):
    p = root / name
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 2000000:
        raise ValueError("missing or oversized result")
    return p.read_bytes()


# Fixed container entrypoint runs in a size-limited tmpfs. Only the input is mounted.
WRAPPER = """
import base64,json,pathlib,shutil,subprocess,sys
shutil.copytree('/input','/tmp/project',copy_function=shutil.copyfile)
root=pathlib.Path('/tmp/project')
paths=[p.relative_to(root) for p in root.rglob('*') if p.is_file()]
rc=subprocess.call(sys.argv[1:],cwd=root)
for rel in paths:
    path=root/rel
    if path.is_symlink() or not path.is_file() or path.stat().st_size>500000 or path.read_bytes()!=(pathlib.Path('/input')/rel).read_bytes():
        sys.exit(3)
if sys.argv[1]=='python':
    payload=[]
    for name in ('.cases.json','.result.xml'):
        p=root/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>2000000:sys.exit(3)
        payload.append(base64.b64encode(p.read_bytes()).decode())
    print('AKUMA_RESULT='+json.dumps(payload))
sys.exit(rc)
"""
