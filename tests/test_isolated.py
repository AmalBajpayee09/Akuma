import base64
import json

import pytest

from akuma.core import service
from akuma.core.models import digest
from akuma.providers.http import Chat
from akuma.repair import isolated
from akuma.runtime.runner import command, execute


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "evidence"))
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "formatting.py").write_bytes(
        b'def size(x):\n    if x <= limit():\n        return "low"\n    return "high"\n\ndef limit():return 7\n'
    )
    (root / "test_example.py").write_bytes(
        b'from formatting import size\ndef test_limit():\n    assert size(7) == "high"\ndef test_low():\n    assert size(2) == "low"\n'
    )
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            dict(
                revision="c" * 40,
                hashes={p.name: digest(p.read_bytes()) for p in root.iterdir()},
                reproduction=dict(argument=7, expected="high"),
                held_out=[
                    dict(argument=k, expected=v)
                    for k, v in [(6, "low"), (8, "high"), (10, "high")]
                ],
            )
        )
    )
    return root, spec


def test_spec_requires_isolation(bundle):
    root, spec = bundle
    with pytest.raises(ValueError):
        service.run_project(
            root, True, spec=spec, mode="repair", provider="ollama", model="example"
        )
    (root / "formatting.py").write_text("pass")
    result = service.run_project(
        root, docker=True, spec=spec, mode="repair", provider="ollama", model="example"
    )
    assert result.verdict == "INCONCLUSIVE" and not result.cases


def test_retry_with_own_fixture(bundle, monkeypatch):
    root, spec = bundle
    image = "sha256:" + "a" * 64
    monkeypatch.setattr(isolated, "image_id", lambda: image)
    monkeypatch.setattr(service.shutil, "which", lambda *args: "docker")

    def transport(argv, cwd, timeout):
        assert image in argv
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / f).read_bytes()).decode()
                for f in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service, "execute", transport)
    choices = iter([2, 1])

    def model(self, request, timeout, schema):
        assert "held_out" not in str(request)
        return schema(choice=next(choices))

    monkeypatch.setattr(Chat, "complete", model)
    result = service.run_project(
        root, docker=True, spec=spec, mode="repair", provider="ollama", model="example"
    )
    assert result.verdict == "VERIFIED", result
    assert [e["verdict"] for e in result.events if e["stage"] == "EVALUATE"] == [
        "REJECTED",
        "VERIFIED",
    ]
    assert "if x <= limit()" in (root / "formatting.py").read_text()


def test_joint_repair_replay_and_drift(bundle, monkeypatch):
    from akuma.evidence.capsule import ReplayBlocked, export, replay

    root, spec = bundle
    (root / "cache.py").write_bytes(
        b'def kind(x):\n    if x < 0:\n        return None\n    return "ok"\n'
    )
    (root / "test_kind.py").write_bytes(
        b'from cache import kind\ndef test_empty():\n    assert type(kind(0)).__name__ == "NoneType"\n'
    )
    manifest = json.loads(spec.read_text())
    manifest["hashes"] = {p.name: digest(p.read_bytes()) for p in root.iterdir()}
    manifest["additional"] = [
        dict(
            observe="type",
            reproduction=dict(argument=0, expected="NoneType"),
            held_out=[dict(argument=i, expected="str") for i in (-1, 1, 2)],
        )
    ]
    spec.write_text(json.dumps(manifest))
    monkeypatch.setattr(isolated, "image_id", lambda: "sha256:" + "b" * 64)
    monkeypatch.setattr(service.shutil, "which", lambda *a: "docker")

    def transport(argv, cwd, timeout):
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / f).read_bytes()).decode()
                for f in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service, "execute", transport)
    choices = iter([2, 1])
    monkeypatch.setattr(
        Chat,
        "complete",
        lambda self, request, timeout, schema: schema(choice=next(choices)),
    )
    result = service.run_project(
        root, docker=True, spec=spec, mode="repair", provider="ollama", model="example"
    )
    assert result.verdict == "VERIFIED", result
    assert result.candidate_diff.count("--- a/") == 2 and len(result.challenger) == 9
    assert [e["verdict"] for e in result.events if e["stage"] == "EVALUATE"] == [
        "REJECTED",
        "VERIFIED",
    ]
    from typer.testing import CliRunner

    from akuma.interfaces.cli import app

    result_cli = CliRunner().invoke(app, ["verify", "--run-id", result.run_id])
    assert (
        result_cli.exit_code == 0
        and json.loads(result_cli.stdout)["verdict"] == "VERIFIED"
    )
    archive = spec.with_suffix(".zip")
    export(result.run_id, archive)
    assert replay(archive, root, docker=True, spec=spec).verdict == "VERIFIED"
    with pytest.raises(ReplayBlocked):
        replay(archive, root, True)
    manifest["additional"][0]["held_out"][0]["expected"] = "bad"
    spec.write_text(json.dumps(manifest))
    with pytest.raises(ReplayBlocked):
        replay(archive, root, docker=True, spec=spec)
    assert manifest["hashes"] == {
        p.name: digest(p.read_bytes()) for p in root.iterdir()
    }


def test_container_policy(tmp_path):
    args = command("pytest", True, tmp_path)
    required = {
        "--network=none",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "--ipc=none",
        "--ulimit=nofile=256:256",
        "--memory-swap=512m",
        "--memory=512m",
        "--pids-limit=96",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=128m",
    }
    assert required <= set(args)
    assert args.count("--mount") == 1
    assert args[args.index("--mount") + 1].endswith(",dst=/input,readonly")


def test_incomplete_cloud_response(monkeypatch):
    from akuma.repair.boundary import Choice

    class Transport:
        status = 200

        def __init__(self, *args, **kwargs):
            pass

        def request(self, *args):
            pass

        def getresponse(self):
            return self

        def read(self, size):
            return (
                b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}'
            )

        def close(self):
            pass

    monkeypatch.setenv("AKUMA_API_KEY", "example")
    monkeypatch.setenv("AKUMA_CHAT_URL", "https://example.invalid/v1/chat/completions")
    monkeypatch.setattr("http.client.HTTPSConnection", Transport)
    with pytest.raises(ValueError, match="incomplete chat"):
        Chat("openai", "test").complete({}, 10, Choice)


def test_linked_repair_and_partial_refusal(tmp_path, monkeypatch):
    import runpy
    from pathlib import Path

    from akuma.intelligence.scan import inventory

    fixture = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/linked.py")
    )
    root, spec = fixture["prepare"](tmp_path, "d" * 40)
    monkeypatch.setenv("AKUMA_HOME", str(tmp_path / "evidence"))
    monkeypatch.setattr(isolated, "image_id", lambda: "sha256:" + "b" * 64)
    monkeypatch.setattr(service.shutil, "which", lambda *a: "docker")

    def transport(argv, cwd, timeout):
        meta, _ = execute(command("pytest", False, cwd), cwd, timeout)
        return meta, "AKUMA_RESULT=" + json.dumps(
            [
                base64.b64encode((cwd / f).read_bytes()).decode()
                for f in (".cases.json", ".result.xml")
            ]
        )

    monkeypatch.setattr(service, "execute", transport)
    monkeypatch.setattr(
        Chat, "complete", lambda self, request, timeout, schema: schema(choice=1)
    )
    r = service.run_project(
        root, docker=True, spec=spec, mode="repair", provider="ollama", model="example"
    )
    assert r.verdict == "VERIFIED" and len(r.challenger) == 6, r
    assert "+    return classify(quantity, 10)" in r.candidate_diff
    assert "+    if quantity < minimum:" in r.candidate_diff
    bundle = isolated.freeze_external(
        root,
        isolated.read_spec(spec, inventory(root)["files"]),
        r.diagnosis["locations"],
    )
    patch = tmp_path / "partial.diff"
    patch.write_bytes(bundle.swap.diff.encode())
    rejected = service.run_project(
        root, docker=True, spec=spec, mode="repair", candidate=patch
    )
    assert rejected.verdict == "REJECTED"
    assert not rejected.regression
    assert isolated.linked(root, bundle.parts[1]) is None
