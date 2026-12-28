"""Run against the installed wheel from the repository root with the browser extra."""

import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "AKUMA_HOME": tmp, "AKUMA_SERVER_TOKEN": token}
        proc = subprocess.Popen(
            [
                "akuma",
                "serve",
                "--repo",
                "examples/python",
                "--port",
                str(port),
                "--trusted-local",
                "--candidate",
                "examples/inclusive.diff",
            ],
            env=env,
        )
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1300, "height": 1000})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Server failed")
                    try:
                        with socket.create_connection(("127.0.0.1", port), 0.2):
                            break
                    except OSError:
                        time.sleep(0.1)
                page.goto(f"http://127.0.0.1:{port}")
                page.fill("#token", token)
                page.click("text=Connect")
                expect(page.locator("article")).to_contain_text("No runs yet")
                page.click("#repair")
                expect(page.locator("article .tag").first).to_have_text(
                    "VERIFIED", timeout=60000
                )
                expect(page.locator("pre")).to_contain_text("return total >= 500")
                with page.expect_download() as download:
                    page.click("text=Save JSON")
                report = json.loads(Path(download.value.path()).read_text())
                cli = json.loads(
                    subprocess.check_output(
                        ["akuma", "report", "--run-id", report["run_id"]], env=env
                    )
                )
                assert report == cli and report["verdict"] == "VERIFIED"
                if os.getenv("AKUMA_PREVIEW"):
                    page.screenshot(path=os.environ["AKUMA_PREVIEW"])
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.body.scrollWidth<=innerWidth")
                page.click("#start")
                expect(page.locator("article .tag").first).to_have_text(
                    "FAILED", timeout=30000
                )
                expect(page.locator("article")).to_contain_text("test_boundary")
                page.locator("aside button").last.click()
                expect(page.locator("article")).to_contain_text(report["run_id"])
                assert not errors, errors
                print(
                    "PASS: browser actions, history, mobile width and CLI evidence match",
                    report["run_id"],
                )
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    main()
