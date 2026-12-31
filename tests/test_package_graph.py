import json

import pytest
from typer.testing import CliRunner

from akuma.intelligence import graph, native
from akuma.interfaces.cli import app
from akuma.lab import affected

SHARED = "packages/money/src/money/rate.py"
FILES = {
    SHARED: b"rate = 2",
    "libs/cart/src/cart/price.py": b"from money.rate import rate",
    "apps/shop/test_price.py": b"from cart.price import rate",
    "apps/shop/test_ui.py": b"",
    "apps/admin/test_login.py": b"",
}


def test_package_cli(tmp_path):
    for name, body in FILES.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    result = CliRunner().invoke(
        app, ["affected", str(tmp_path), "-c", SHARED, "--packages"]
    )
    assert result.exit_code == 0, result.output
    plan = json.loads(result.output)
    assert plan["package_graph"]["consumers"] == {
        "packages/money": ["libs/cart"],
        "libs/cart": ["apps/shop"],
    }
    assert plan["package_graph"]["affected"] == [
        "apps/shop",
        "libs/cart",
        "packages/money",
    ]
    assert plan["selection"] == ["apps/shop/test_price.py", "apps/shop/test_ui.py"]
    assert graph.analyze(FILES, [SHARED])["selection"] == ["apps/shop/test_price.py"]


def test_package_compare_uses_expanded_targets(tmp_path, monkeypatch):
    calls = []

    def trial(files, language, image, targets):
        calls.append(targets)
        return {"verdict": "PASS", "cases": {"a": "pass"}, "runs": []}

    monkeypatch.setattr(affected, "trial", trial)
    monkeypatch.setattr(affected.poly, "image_for", lambda lang: "img")
    affected.review(tmp_path, [SHARED], files=FILES, package_scope=True, compare=True)
    assert calls == [["apps/shop/test_price.py", "apps/shop/test_ui.py"], []]


@pytest.mark.parametrize(
    "extra",
    [
        {"misc.py": b"__import__(name)"},
        {"libs/duplicate/src/money/rate.py": b""},
    ],
)
def test_package_uncertainty(extra):
    result = graph.analyze({**FILES, **extra}, [SHARED], package_scope=True)
    assert result["fallback"] and not result["selection"]


def test_native_cycle_and_disconnected_package():
    files = {
        "packages/a/a.ts": b'import "../b/b"',
        "packages/b/b.ts": b'import "../a/a"',
        "apps/web/app.test.ts": b'import "../../packages/b/b"',
        "apps/web/view.test.ts": b"",
        "apps/admin/admin.test.ts": b"",
    }
    report = native.analyze(
        files, ["packages/a/a.ts"], "typescript", package_scope=True
    )
    assert report["package_graph"]["affected"] == [
        "apps/web",
        "packages/a",
        "packages/b",
    ]
    assert report["selection"] == ["apps/web/app.test.ts", "apps/web/view.test.ts"]


def test_package_budget():
    files = {**FILES, **{f"apps/shop/test_{i}.py": b"" for i in range(256)}}
    result = graph.analyze(files, [SHARED], package_scope=True)
    assert "Selection exceeds argument budget" in result["fallback"]
    assert result["scope"] == "full"


def test_studio_package_plan_and_stale_snapshot(tmp_path):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from akuma.interfaces.api import create_app
    from akuma.interfaces.studio import Studio

    for name, body in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(body)
    studio = Studio(module_root=tmp_path)
    studio.project = SimpleNamespace(id="demo")
    token = "x" * 36
    with TestClient(
        create_app(studio, token, studio=True), base_url="http://127.0.0.1:8765"
    ) as client:
        client.headers["Authorization"] = "Bearer " + token
        job = {
            "project": "demo",
            "mode": "dependencies",
            "selected": [SHARED],
            "package_scope": True,
        }
        plan = client.post("/lab", json=job).json()
        assert plan["selection"] == ["apps/shop/test_price.py", "apps/shop/test_ui.py"]
        (tmp_path / SHARED).write_bytes(b"rate = 3")
        job.update(source=plan["snapshot"], dependency_action="run")
        assert client.post("/lab", json=job).status_code == 409


def test_go_nested_packages():
    files = {
        "go.mod": b"module demo",
        "internal/rates/r.go": b"package rates",
        "internal/cart/c_test.go": b'package cart\nimport "demo/internal/rates"',
        "internal/admin/a_test.go": b"package admin",
    }
    plan = native.analyze(files, ["internal/rates/r.go"], "go", package_scope=True)
    assert plan["package_graph"]["affected"] == ["internal/cart", "internal/rates"]
    assert plan["selection"] == ["internal/cart/c_test.go"]
