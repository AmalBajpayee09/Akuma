"""A self-contained loopback-only fixture with no external navigation."""

import http.client
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


class Checkout(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"""<button onclick="fetch('/quote/500').then(r=>r.json()).then(q=>document.querySelector('output').textContent=q.free?'Free':'Paid')">Quote</button><output></output>"""
            )
            return
        if not self.path.startswith("/quote/"):
            self.send_error(404)
            return
        total = self.path[7:]
        ok = total.isdecimal() and len(total) < 10
        self.send_response(200 if ok else 400)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps(
                {"free": int(total) >= 500} if ok else {"error": "invalid total"}
            ).encode()
        )


@pytest.fixture
def port():
    with HTTPServer(("127.0.0.1", 0), Checkout) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=2)


@pytest.mark.api
@pytest.mark.parametrize(
    "total,status,body",
    [
        ("499", 200, {"free": False}),
        ("500", 200, {"free": True}),
        ("-1", 400, {"error": "invalid total"}),
    ],
)
def test_api(port, total, status, body):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        client.request("GET", "/quote/" + total)
        response = client.getresponse()
        assert response.status == status
        assert json.loads(response.read()) == body
    finally:
        client.close()


@pytest.mark.browser
def test_browser(port):
    from playwright.sync_api import expect, sync_playwright

    origin = f"http://127.0.0.1:{port}"
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, timeout=10000)
        try:
            page = browser.new_page(service_workers="block")
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            page.goto(origin, timeout=5000)
            page.get_by_role("button", name="Quote").click(timeout=5000)
            expect(page.locator("output")).to_have_text("Free", timeout=5000)
        finally:
            browser.close()
