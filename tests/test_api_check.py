import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from typer.testing import CliRunner

from akuma.interfaces.cli import app


@pytest.fixture
def service():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302 if self.path == "/redirect" else 200)
            if self.path == "/redirect":
                self.send_header("Location", "/other")
            self.end_headers()
            self.wfile.write(
                b"x" * 65537 if self.path == "/large" else b'{"private":true}'
            )

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(
            target=server.serve_forever, args=(0.03,), daemon=True
        )
        thread.start()
        try:
            yield ["api-check", "--port", str(server.server_port), "--path"], seen
        finally:
            server.shutdown()
            thread.join(2)


@pytest.mark.parametrize(
    ("path", "expected", "code"),
    [
        ("/ok", '{"private":true}', 0),
        ("/ok", '{"private":1}', 1),
        ("/large", "null", 2),
        ("/redirect", "null", 1),
        ("//example.org", "{}", 2),
        ("/../admin", "{}", 2),
        ("/health?key=test", "{}", 2),
        ("/ok", "invalid", 2),
    ],
)
def test_probe(service, path, expected, code, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    args, seen = service
    result = CliRunner().invoke(app, [*args, path, "--expect-json", expected])
    assert result.exit_code == code, (result.output, result.exception)
    assert "private" not in result.output
    assert seen == ([path] if code != 2 or path == "/large" else [])


def test_roundtrip(service, tmp_path):
    args, _ = service
    dest = tmp_path / "obs.json"
    call = [*args, "/ok", "--expect-status", "404", "--out", str(dest)]
    runner = CliRunner()
    assert runner.invoke(app, call).exit_code == 1
    before = dest.read_bytes()
    assert runner.invoke(app, call).exit_code == 2
    assert dest.read_bytes() == before
    check = ["check", "--repo", str(tmp_path), "--report", "api:obs.json", "--json"]
    result = runner.invoke(app, check)
    assert result.exit_code == 1
    assert not json.loads(result.stdout)["executed"]
    dest.write_text(before.decode().replace("FAIL", "PASS"))
    assert runner.invoke(app, check).exit_code == 2


def test_markers_and_ghost(tmp_path):
    (tmp_path / "test_app.py").write_text("""
raise RuntimeError()
@pytest.mark.api
def test_one(): pass
@pytest.mark.browser()
async def test_two(): pass
""")
    runs = [
        {"width": 1366, "height": 768, "verdict": "PASS"},
        {"width": 390, "height": 844, "verdict": "FAIL"},
    ]
    dest = tmp_path / "ghost.json"
    doc = {"feature": "ghost", "runs": runs, "verdict": "FAIL", "origin": "hidden"}
    dest.write_text(json.dumps(doc))
    args = ["check", "--repo", str(tmp_path), "--report", "ghost:ghost.json", "--json"]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 1
    assert "hidden" not in result.stdout
    assert json.loads(result.stdout)["marked_test_files"] == {
        "api": ["test_app.py"],
        "browser": ["test_app.py"],
    }
    dest.write_text(json.dumps({**doc, "verdict": "PASS"}))
    assert CliRunner().invoke(app, args).exit_code == 2


@pytest.mark.parametrize("tool", ["api-junit", "browser-junit"])
def test_labeled_junit(tmp_path, tool):
    (tmp_path / "a.xml").write_text('<testsuite><testcase name="case"/></testsuite>')
    result = CliRunner().invoke(
        app, ["check", "--repo", str(tmp_path), "--report", tool + ":a.xml", "--json"]
    )
    assert result.exit_code == 0
    assert json.loads(result.stdout)["reports"][0]["tool"] == tool
