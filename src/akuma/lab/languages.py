"""Read-only, bounded native test runs for standalone modules."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from akuma.lab.engine import fingerprint
from akuma.runtime.runner import command, execute

SUFFIXES = {
    "javascript": (".js", ".mjs", ".cjs"),
    "typescript": (".ts", ".mts", ".cts", ".js", ".mjs", ".cjs"),
    "java": (".java",),
    "go": (".go",),
}


def snapshot(repo, language):
    root = repo.resolve(strict=True)
    if (
        not root.is_dir()
        or root in (Path.home(), root.parent)
        or language not in SUFFIXES
    ):
        raise ValueError("invalid module")
    files = {}
    size = 0
    for base, dirs, names in os.walk(root):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in {"vendor", "node_modules", "dist", "target", "build", "out"}
            and not (Path(base) / d).is_symlink()
        ]
        for name in names:
            path = Path(base) / name
            key = path.relative_to(root).as_posix()
            if not (
                key.endswith(SUFFIXES[language])
                or (key == "package.json" and language in ("javascript", "typescript"))
                or (key == "go.mod" and language == "go")
            ):
                continue
            if (
                path.is_symlink()
                or not path.is_file()
                or not path.resolve().is_relative_to(root)
                or not re.fullmatch(r"[\w./-]+", key)
                or path.stat().st_size > 2000000
            ):
                raise ValueError("unsupported source")
            data = path.read_bytes()
            size += len(data)
            if size > 20000000 or len(files) >= 2000:
                raise ValueError("select a smaller module")
            files[key] = data
    if not files:
        raise ValueError("no sources")
    return files


DRIVER = r"""
import os,sys,subprocess,pathlib,shutil,json,re,hashlib
mode=sys.argv[1]
shutil.copytree('/input','/tmp/module',copy_function=shutil.copyfile)
os.chdir('/tmp/module')
def run(*args):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
def paths(pattern):
    return sorted('./'+str(p) for p in pathlib.Path('.').rglob(pattern))
def number(regex):
    match=re.search(regex,r.stdout,re.M)
    return int(match[1]) if match else 0
if mode=='go':
    os.environ.update(GOCACHE='/build/cache',GOTMPDIR='/build',GO111MODULE='on' if os.path.isfile('go.mod') else 'off')
    r=run('go','test','-vet=off','-count=1','-json','./...')
    rows=[json.loads(x) for x in r.stdout.splitlines() if x.startswith('{')]
    ids=[x['Package']+'::'+x['Test'] for x in rows if x.get('Test') and x.get('Action') in ('pass','fail','skip')]
    passed,failed,skipped=[sum(1 for row in rows if row.get('Action')==s and row.get('Test')) for s in ('pass','fail','skip')]
elif mode=='java':
    jar='/usr/share/java/junit-platform-console-standalone.jar'
    if run('javac','-J-Xmx192m','-proc:none','-cp',jar,'-d','/tmp/classes',*paths('*.java')).returncode:
        sys.exit(2)
    r=run('java','-Xmx192m','-jar',jar,'--disable-ansi-colors','--details=summary','--reports-dir=/tmp/reports','--class-path=/tmp/classes','--scan-class-path')
    passed,failed,skipped=[number(r'\[\s*(\d+) tests '+s) for s in ('successful','failed','skipped')]
    from xml.etree import ElementTree
    ids=[case.get("classname","")+"::"+case.get("name","") for report in pathlib.Path("/tmp/reports").glob("*.xml") for case in ElementTree.parse(report).iter("testcase")]
    skipped+=number(r'\[\s*(\d+) tests aborted')
else:
    tests=[f for f in paths('*') if re.search(r'(?:\.test\.|\.spec\.)[cm]?[jt]s$',f)]
    if not tests: sys.exit(2)
    r=run('node','--test','--test-reporter=tap',*tests)
    ids=re.findall(r"^(?:not )?ok [0-9]+ - (.+)$",r.stdout,re.M)
    passed,failed,skipped=[number('^# '+s+r' (\d+)') for s in ('pass','fail','skipped')]
    skipped+=number('^# todo (\\d+)')+number('^# cancelled (\\d+)')
verdict='FAIL' if failed else 'PASS' if passed and not skipped and not r.returncode else 'INCONCLUSIVE'
suite=hashlib.sha256(json.dumps(sorted(ids)).encode()).hexdigest() if ids and len(ids)==passed+failed+skipped else None
print(json.dumps(dict(suite=suite,passed=passed,failed=failed,skipped=skipped,verdict=verdict)))
"""


def verify(repo: Path, language: str):
    return check(snapshot(repo, language), language, image_id())


def image_id():
    image = (
        subprocess.check_output(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                "{{.Id}}",
                "akuma-languages:local",
            ],
            timeout=10,
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("invalid image")
    return image


def check(files, language, image):
    if (
        language not in SUFFIXES
        or not re.fullmatch("sha256:[0-9a-f]{64}", image)
        or not files
    ):
        raise ValueError("invalid module")
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        # Keep the host parent private. Only mount a child traversable by UID 65534.
        root = Path(tmp).resolve() / "input"
        root.mkdir()
        root.chmod(0o755)
        for name, data in files.items():
            path = root / name
            if (
                not path.resolve().is_relative_to(root)
                or path == root
                or not re.fullmatch(r"[\w./-]+", name)
                or ".." in Path(name).parts
            ):
                raise ValueError("invalid module path")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o644)
            for parent in path.parents:
                if parent == root:
                    break
                parent.chmod(0o755)
        for _ in range(2):
            argv = command("pytest", True, root)
            argv = argv[: argv.index("akuma-runner:local")]
            if language == "go":
                argv.append("--tmpfs=/build:rw,nosuid,nodev,exec,size=220m,mode=1777")
            meta, output = execute(
                [*argv, image, "-I", "-c", DRIVER, language], root, 150
            )
            if meta["exit_code"] or meta["timeout"]:
                runs.append(
                    {
                        "verdict": "INCONCLUSIVE",
                        "exit_code": meta["exit_code"],
                        "reason": "timeout"
                        if meta["timeout"]
                        else "check image, compilation and test discovery",
                    }
                )
                break
            runs.append(json.loads(output))
    return {
        "feature": "verify",
        "language": language,
        "image": image,
        "snapshot": fingerprint(files),
        "files": len(files),
        "runs": runs,
        "verdict": runs[0]["verdict"]
        if len(runs) == 2 and runs[0] == runs[1]
        else "INCONCLUSIVE",
    }
