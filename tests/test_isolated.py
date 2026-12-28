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
