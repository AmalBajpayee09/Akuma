"""Installed Studio browser check. Uses only the bundled sample."""

import os
import re
import socket
import subprocess
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "0"
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        proc = subprocess.Popen(
            ["akuma", "studio", "--no-open-browser", "--port", str(port)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, "AKUMA_HOME": tmp},
        )
        try:
            url = next(
                line.split()[-1]
                for line in proc.stdout
                if "Private Studio link" in line
            )
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1400, "height": 930})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)

                def shot(name):
                    if folder := os.getenv("STUDIO_SHOTS"):
                        page.screenshot(
                            path=str(Path(folder) / (name + ".png")), full_page=True
                        )

                def click(a):
                    page.locator(f'[data-a="{a}"]').first.click(timeout=10000)

                expect(page.locator(".hero")).to_be_visible(timeout=12000)
                with page.expect_popup() as opened:
                    page.get_by_text("Open Diff Lens").click()
                expect(opened.value.locator("#pivot")).to_have_text("total = 500")
                opened.value.close()
                shot("welcome")
                click("lab")
                expect(page.locator("#left")).to_have_value(
                    Path("examples/inclusive.diff").read_text()
                )
                expect(page.locator("#rule")).to_have_value(
                    re.compile("pricing.ships_free")
                )
                click("jump-7")
                expect(page.locator('[data-a="monorepo"]')).to_be_disabled()
                expect(page.locator('[data-a="repair-module"]')).to_be_disabled()
                page.locator("#repairLanguage").select_option("go")
                page.locator("#language").select_option("typescript")
                click("jump-6")
                expect(page.locator('[data-a="timeline"]')).to_be_disabled()
                expect(page.locator("#source")).to_have_value("pricing.py")
                expect(page.locator("#record")).to_be_empty()
                click("ghost")
                expect(page.locator("#labResult")).to_contain_text(
                    "390 × 844 · PASS", timeout=30000
                )
                with page.expect_download() as report:
                    click("lab-save")
                assert report.value.path().stat().st_size > 80
                click("judge")
                expect(page.locator("#labResult")).to_contain_text("Check the rule")
                click("close")
                click("repos")
                expect(page.locator("dialog")).to_contain_text("Continue with GitHub")
                click("close")
                click("repair")
                expect(page.locator("h1")).to_have_text("Fix verified", timeout=45000)
                click("replay")
                expect(page.locator("#content")).to_contain_text(
                    "Replay passed", timeout=45000
                )
                shot("verified")
                for a in ("card", "json", "patch", "capsule"):
                    with page.expect_download() as down:
                        click(a)
                    assert down.value.path().stat().st_size > 60
                page.set_viewport_size({"width": 390, "height": 844})
                shot("mobile")
                assert page.evaluate("document.body.scrollWidth<=innerWidth")
                click("analyze")
                expect(page.locator("h1")).to_have_text("Tests failed", timeout=30000)
                click("history")
                expect(page.locator(".entry")).to_have_count(3)
                click("guide")
                expect(page.locator("h1")).to_have_text("Workspace setup")
                click("bot-settings")
                expect(page.locator("#botRun")).to_have_text(
                    "akuma github-app OWNER/REPO --language python"
                )
                page.locator("#botLang").select_option("go")
                page.locator("#botComments").check()
                page.locator("#botDrafts").check()
                expect(page.locator("#botCheck")).to_have_text(
                    "akuma github-app OWNER/REPO --check"
                )
                expect(page.locator("#botRun")).to_have_text(
                    "akuma github-app OWNER/REPO --language go --comments --drafts"
                )
                click("close")
                assert not errors, errors
                print("Studio browser smoke passed", flush=True)
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    main()
