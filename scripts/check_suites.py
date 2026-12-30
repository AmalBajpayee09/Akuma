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
                # Reuse the same trusted checkout for a shared Python package.
                for name in ("cart", "offers"):
                    (root / name / "__init__.py").write_text("")
                    (root / name / "pricing.py").write_text("from shared import free\n")
                    (root / name / "test_pricing.py").write_text(
                        f"from {name}.pricing import free\ndef test_edge(): assert free(500)\n"
                    )
                helper = root / "shared.py"
                helper.write_text("def free(x): return x >= 500\n")
                (root / "test_unrelated.py").write_text(
                    "def test_outside(): assert True\n"
                )
                page.click("#depOpen")
                page.click("#depMark")
                expect(page.locator("#depStatus")).to_contain_text("Remembered")
                helper.write_text("def free(x): return x > 500\n")
                page.click("#depDiff")
                expect(page.locator("#depStatus")).to_contain_text(
                    "2/3 test files linked"
                )
                expect(page.locator("#depResults")).to_contain_text(
                    "shared.py → cart/pricing.py → cart/test_pricing.py"
                )
                assert page.locator("#modal").evaluate(
                    "e=>e.scrollWidth <= e.clientWidth"
                )
                with page.expect_download() as event:
                    page.get_by_text("Export evidence", exact=True).click()
                plan = json.loads(event.value.path().read_text())
                assert plan["selection"] == [
                    "cart/test_pricing.py",
                    "offers/test_pricing.py",
                ]
                if "--docker" in sys.argv:
                    page.get_by_text("Compare with full", exact=True).click()
                    expect(page.locator("#depResults")).to_contain_text(
                        "Only failing in full run · 0", timeout=60000
                    )
                    with page.expect_download() as event:
                        page.get_by_text("Export evidence", exact=True).click()
                    audit = json.loads(event.value.path().read_text())
                    assert (
                        len(audit["quick"]["failures"]) == 2
                        and not audit["drift"]
                        and audit["full"]["passed"] == 1
                    )
                    print(
                        "Shared helper triggered both package failures. Full suite matched, one unrelated test passed."
                    )
                helper.write_text("def free(x): return True\n")
                page.get_by_text("Run linked tests", exact=True).click()
                expect(page.locator("#depStatus")).to_contain_text("Files changed")
                print(
                    "Dependency paths, mobile layout, JSON and stale execution guard passed"
                )
                (root / "price.js").write_text("exports.price=5")
                (root / "cart.test.js").write_text('require("./price")')
                (root / "other.test.js").write_text("")
                page.select_option("#depLanguage", "javascript")
                page.click("#depDiff")
                expect(page.locator("#depStatus")).to_contain_text(
                    "Remember current files"
                )
                page.click("#depMark")
                expect(page.locator("#depStatus")).to_contain_text("Remembered")
                (root / "price.js").write_text("exports.price=6")
                page.click("#depDiff")
                expect(page.locator("#depResults")).to_contain_text(
                    "price.js → cart.test.js"
                )
                expect(page.locator("#depStatus")).to_contain_text(
                    "1/2 test files linked"
                )
                page.select_option("#depLanguage", "go")
                expect(page.locator("#depResults")).to_be_empty()
                expect(page.locator("#depPaths")).to_have_value("")
                print("Native dependency selection and separate baselines passed")
                page.click("#depBack")
                page.click("#guardOpen")
                expect(page.locator("#guardLive")).to_contain_text("stopped")
                page.click('[data-guard="history"]')
                expect(page.locator("#guardLive")).to_contain_text("No saved checks")
                assert page.locator("#modal").evaluate(
                    "e=>e.scrollWidth <= e.clientWidth"
                )
                if "--docker" in sys.argv:
                    helper.unlink()
                    first = root / "cart/pricing.py"
                    second = root / "offers/pricing.py"
                    first.write_text("def free(x): return x > 500\n")
                    second.write_text(
                        "from cart.pricing import free as eligible\ndef free(x): return eligible(x) and x < 500\n"
                    )
                    before = (first.read_bytes(), second.read_bytes())
                    page.click('[data-guard="check"]')
                    expect(page.locator("#guardResults")).to_contain_text(
                        "Scratch fix · VERIFIED", timeout=120000
                    )
                    with page.expect_download() as event:
                        page.get_by_text("Download scratch patch").click()
                    diff = event.value.path().read_text()
                    assert "a/cart/pricing.py" in diff and "a/offers/pricing.py" in diff
                    assert before == (first.read_bytes(), second.read_bytes())
                    page.click('[data-guard="history"]')
                    expect(page.locator("#guardResults")).to_contain_text(
                        "failures returned"
                    )
                    expect(page.get_by_text("Download scratch patch")).to_have_count(0)
                    print(
                        "Joint repair verified with individual edit rollbacks and history"
                    )
                    first.write_text("def free(x): return x >= 500\n")
                    second.write_text("from cart.pricing import free\n")
                    page.click('[data-guard="start"]')
                    try:
                        expect(page.locator("#guardLive")).to_contain_text("starting")
                        page.click("#guardBack")
                        page.click("#guardOpen")
                        for _ in range(35):
                            page.click('[data-guard="history"]')
                            expect(page.locator("#guardLive")).to_contain_text(
                                "Local evidence"
                            )
                            if (
                                "Checkout · PASS"
                                in page.locator("#guardResults").inner_text()
                            ):
                                break
                            page.wait_for_timeout(1000)
                        else:
                            raise AssertionError(
                                "Worker never reported the repaired snapshot"
                            )
                    finally:
                        page.click('[data-guard="stop"]')
                    expect(page.locator("#guardLive")).to_contain_text("stop requested")
                    print("Detached worker checked recovered checkout and stopped")
                assert not errors, errors
                browser.close()
                print("Test center mobile scan, selection and evidence passed")
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    main()
