"""Real Studio and disposable test modules. Add --docker on a prepared host."""

import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        root = Path(folder) / "shop"
        for name in ("cart", "offers"):
            module = root / name
            module.mkdir(parents=True)
            (module / "pytest.ini").write_text("[pytest]\n")
            (module / "pricing.py").write_text(
                "def free(total):\n    return total >= 500\n"
            )
            (module / "test_pricing.py").write_text(
                "from pricing import free\n\ndef test_edge():\n    assert free(500)\n    assert not free(499)\n    assert free(501)\n"
            )
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        proc = subprocess.Popen(
            [
                "akuma",
                "studio",
                "--module-root",
                str(root),
                "--no-open-browser",
                "--port",
                str(port),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, "AKUMA_HOME": folder},
        )
        try:
            url = next(
                line.split()[-1]
                for line in proc.stdout
                if "Private Studio link" in line
            )
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 390, "height": 844})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                page.locator('[data-a="suites"]').first.click()
                summary = page.locator("#suiteSummary")
                expect(summary).to_contain_text("2 suites")
                assert page.locator("#modal").evaluate(
                    "e=>e.scrollWidth <= e.clientWidth"
                )

                def evidence():
                    with page.expect_download() as event:
                        page.click("#suiteSave")
                    return json.loads(event.value.path().read_text())

                assert evidence()["mode"] == "scan"
                page.click("#suiteSelected")
                expect(page.locator("#suiteLive")).to_contain_text("Select at least")
                page.locator("#suiteRows input").first.check()
                page.click("#suiteSelected")
                expect(summary).to_contain_text("INCONCLUSIVE", timeout=30000)
                if "--docker" in sys.argv:
                    expect(summary).to_contain_text("1 ran")
                    page.click("#suiteChanged")
                    expect(summary).to_contain_text("1 cached", timeout=30000)
                    assert evidence()["verdict"] == "PASS"
                    source = root / "cart/pricing.py"
                    broken = "def free(total):\n    return total > 500\n"
                    page.click("#suiteWatch")
                    expect(summary).to_contain_text("2 cached", timeout=30000)
                    source.write_text(broken)
                    expect(page.locator("#suiteRows")).to_contain_text(
                        "regression", timeout=50000
                    )
                    page.get_by_text("Try a fix", exact=True).click()
                    expect(page.locator("#suitePatch")).to_contain_text(
                        "Candidate passed", timeout=60000
                    )
                    with page.expect_download() as event:
                        page.get_by_text("Download diff", exact=True).click()
                    assert "+    return total >= 500" in event.value.path().read_text()
                    assert source.read_text() == broken
                    source.write_text(broken.replace("> ", ">= "))
                    page.click("#suiteChanged")
                    expect(page.locator("#suiteRows")).to_contain_text(
                        "recovered", timeout=30000
                    )
                    print(
                        "Real Docker watch, regression, verified proposal, untouched checkout and recovery passed"
                    )
                else:
                    assert evidence()["modules"][1]["execution"] == "skipped"
                assert not errors, errors
                browser.close()
                print("Test center mobile scan, selection and evidence passed")
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    main()
