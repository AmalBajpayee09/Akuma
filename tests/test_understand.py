import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from akuma.intelligence.understand import understand
from akuma.interfaces.api import create_app
from akuma.interfaces.cli import app
from akuma.interfaces.studio import Studio


def write(root, files):
    for path, body in files.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(body, encoding="utf-8")


@pytest.fixture
def web(tmp_path):
    write(
        tmp_path,
        {
            "package.json": '{"workspaces":["packages/*","apps/*"],"packageManager":"pnpm@9"}',
            "packages/math/package.json": '{"name":"@demo/math"}',
            "packages/math/src/index.ts": "export const tax = 5",
            "apps/ui/package.json": '{"dependencies":{"next":"1","react":"1"},"devDependencies":{"vitest":"1"}}',
            "apps/ui/tsconfig.json": '{"compilerOptions":{"baseUrl":".","paths":{"@/*":["src/*"]}}}',
            "apps/ui/src/cart.ts": "import {tax} from '@demo/math'; export const total=tax;",
            "apps/ui/cart.test.tsx": "import {total} from '@/cart';",
            "apps/admin/package.json": "{}",
            "apps/admin/index.spec.js": "throw new Error()",
            "apps/ui/src/server.js": "router.get('/api/cart/:id', handle)",
        },
    )
    return tmp_path


def test_workspace(web):
    result = understand(web, ["packages/math/src/index.ts"])
    assert result["workspace_members"] == ["apps/admin", "apps/ui", "packages/math"]
    assert result["affected"] == ["apps/ui", "packages/math"]
    assert result["linked_tests"] == ["apps/ui/cart.test.tsx"]
    assert result["consumers"] == {"packages/math": ["apps/ui"]}
    assert result["package_managers"] == ["pnpm"]
    assert result["frameworks"] == ["Next.js", "React", "Vitest"]
    assert result["endpoints"][0]["path"] == "/api/cart/:id"
    assert not result["warnings"]


@pytest.mark.parametrize(
    "pattern,target,ref",
    [
        ("@lib/*", "packages/math/src/*", "@lib/index"),
        ("fees", "packages/math/src/index.ts", "fees"),
    ],
)
def test_alias_across_packages(web, pattern, target, ref):
    write(
        web,
        {
            "apps/ui/tsconfig.json": json.dumps(
                {"compilerOptions": {"baseUrl": "../..", "paths": {pattern: [target]}}}
            ),
            "apps/ui/src/cart.ts": "",
            "apps/ui/cart.test.tsx": f"import '{ref}'",
        },
    )
    result = understand(web, ["packages/math/src/index.ts"])
    assert result["linked_tests"] == ["apps/ui/cart.test.tsx"]
    assert not result["warnings"]


def test_nested_python(tmp_path):
    write(
        tmp_path,
        {
            "modules/rates/pyproject.toml": "[project]\nname='rates'",
            "modules/rates/src/rates/tax.py": "raise RuntimeError('must not execute')",
            "backend/pyproject.toml": "[project]\ndependencies=['fastapi>=0.1']",
            "backend/test_app.py": "from rates.tax import rate\n@app.get('/totals/{id}')\nasync def test_quote(): pass",
        },
    )
    data = understand(tmp_path, ["modules/rates/src/rates/tax.py"])
    assert data["affected"] == ["backend", "modules/rates"]
    assert data["linked_tests"] == ["backend/test_app.py"]
    assert data["frameworks"] == ["FastAPI", "pytest"]
    assert data["endpoints"] == [
        {
            "file": "backend/test_app.py",
            "method": "GET",
            "line": 2,
            "path": "/totals/{id}",
        }
    ]
    assert not data["executed"]


@pytest.mark.parametrize(
    "name,body",
    [
        ("package.json", "{"),
        ("pyproject.toml", "[["),
        ("tsconfig.json", '{"compilerOptions":{"paths":[]}}'),
        ("app.py", "def ???"),
        ("bad.js", "import(name)"),
        ("big.py", "x" * 500001),
    ],
)
def test_incomplete(tmp_path, name, body):
    write(tmp_path, {name: body, "test_app.py": ""})
    data = understand(tmp_path, ["test_app.py"])
    assert data["recommendation"] == "full"
    assert data["warnings"]


def test_ambiguity(web):
    write(web, {"apps/admin/package.json": '{"name":"@demo/math"}'})
    assert "Ambiguous workspace package" in understand(web)["warnings"]


def test_paths(tmp_path):
    write(
        tmp_path,
        {
            "app.py": "@app.get('/token/hidden')\ndef x(): pass",
            "node_modules/lib/a.js": "bad",
            "secrets.py": "private",
            "venv/main.py": "",
            "go.mod": "module test",
            "src/Other.java": "",
            "unit_test.go": "",
        },
    )
    data = understand(tmp_path)
    assert data["languages"] == {"Python": 1, "Java": 1, "Go": 1}
    assert "hidden" not in str(data)
    assert data["test_files"] == ["unit_test.go"]


def test_link(tmp_path):
    root = tmp_path / "project"
    write(tmp_path, {"outside.py": "import django", "project/main.py": ""})
    try:
        (root / "app.py").symlink_to(tmp_path / "outside.py")
    except OSError:
        pytest.skip("symlinks unavailable")
    assert understand(root)["frameworks"] == []


@pytest.mark.parametrize("bad", ["../x.py", "/etc/passwd", "C:/other.py"])
def test_reject_paths(tmp_path, bad):
    with pytest.raises(ValueError):
        understand(tmp_path, [bad])


def test_exports(web):
    runner = CliRunner()
    args = ["understand", "--repo", str(web), "-c", "apps/ui/src/cart.ts"]
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == understand(web, ["apps/ui/src/cart.ts"])
    dest = web / "map.md"
    assert runner.invoke(app, [*args, "--out", str(dest)]).exit_code == 0
    assert "## Linked tests" in dest.read_text(encoding="utf8")
    assert runner.invoke(app, [*args, "--out", str(dest)]).exit_code == 2


def test_studio(web):
    studio = Studio(module_root=web)
    studio.project = SimpleNamespace(id="demo")
    token = "x" * 36
    with TestClient(
        create_app(studio, token, studio=True), base_url="http://127.0.0.1:8765"
    ) as client:
        job = {
            "project": "demo",
            "mode": "understand",
            "selected": ["packages/math/src/index.ts"],
        }
        assert client.post("/lab", json=job).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        assert client.post("/lab", json=job).json() == understand(web, job["selected"])
        assert (
            client.post("/lab", json={**job, "selected": ["../bad"]}).status_code == 409
        )
        assert studio.busy is None


def test_unlinked_edit_cannot_hide_behind_a_hit(web):
    data = understand(web, ["apps/ui/src/server.js", "packages/math/src/index.ts"])
    assert data["linked_tests"] == ["apps/ui/cart.test.tsx"]
    assert data["recommendation"] == "full"
    assert "At least one change has no known test path" in data["warnings"]


def test_map_existing_fixture():
    from pathlib import Path

    report = understand(Path("examples/package-impact"), ["libs/rates/tax.py"])
    assert report["linked_tests"] == [
        "apps/shop/test_label.py",
        "apps/shop/test_total.py",
    ]
    assert report["affected"] == ["apps/shop", "libs/rates", "services/cart"]
    assert report["recommendation"] == "review linked tests"
