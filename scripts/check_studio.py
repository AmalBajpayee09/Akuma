"""Installed Studio browser check. Uses only the bundled sample."""

import json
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
                click("issue-open")
                ai = page.locator("#issueAI")
                expect(ai).not_to_be_checked()
                ai.check()
                expect(page.locator("#issueAIInfo")).to_be_visible()
                expect(page.locator("#issueAIInfo")).to_contain_text("three rounds")
                memory = page.locator("#issueMemory")
                expect(memory).not_to_be_checked()
                expect(page.locator("#issueMemoryOptions")).to_contain_text(
                    "renamed functions"
                )
                memory.check()
                ai.uncheck()
                expect(memory).to_be_hidden()
                expect(memory).not_to_be_checked()
                expect(page.locator("#issueAIInfo")).to_be_hidden()
                page.locator("#issueStart").click()
                expect(page.locator("#issueError")).to_contain_text("Enter a GitHub")
                page.locator("#issueURL").fill("https://example.org/bad")
                page.locator("#issueStart").click()
                expect(page.locator("#issueError")).to_contain_text(
                    "optionally a full commit"
                )
                page.locator("#issueURL").fill("")
                page.locator("#issueText").fill("Shipping is broken")
                page.locator("#issueStart").click()
                expect(page.locator("#issueError")).to_contain_text("explicit example")
                if os.getenv("AKUMA_TEST_BATTLE") == "1":
                    page.locator("#issueText").fill(
                        "Shipping should be free for orders of ₹500 or more."
                    )
                    page.locator("#issueStart").click()
                    expect(page.locator("#issueResult")).to_contain_text(
                        "Reproduced · patch passed", timeout=120000
                    )
                    expect(page.locator("#issueResult")).to_contain_text("pricing.py:1")
                    print("English shipping report matched pricing.py", flush=True)
                    for element, expected in [
                        ("issueTest", "subject(500)"),
                        ("issuePatch", "total >= 500"),
                        ("issueProof", '"verdict": "PASS"'),
                    ]:
                        with page.expect_download() as saved:
                            page.locator("#" + element).click()
                        assert expected in saved.value.path().read_text(encoding="utf8")
                    page.locator("#issueBack").click()
                    expect(page.locator("#issueForm")).to_be_visible()
                    print(
                        "Issue reproduction, automatic repair and three downloads passed",
                        flush=True,
                    )
                    page.locator("#issueBooking").click()
                    panel = page.locator("#issueExperiments")
                    expect(panel).to_contain_text(
                        "Both edits were needed", timeout=120000
                    )
                    expect(panel.locator("li")).to_have_count(3)
                    expect(panel).to_contain_text("booking.book → policy.valid")
                    with page.expect_download() as saved:
                        page.locator("#issueProof").click()
                    report = json.loads(saved.value.path().read_text(encoding="utf8"))
                    assert report["attempts"] == ["FAIL", "FAIL", "PASS"]
                    assert report["after"]["passed"] == report["after"]["total"] == 4
                    assert report["patch"].count("--- a/") == 2
                    print(
                        "Booking in Docker, both controls failed, joint patch passed 4/4",
                        flush=True,
                    )
                click("close")
                click("source-open")
                expect(page.get_by_label("Python source", exact=True)).to_have_count(2)
                bundle = {
                    "format": "akuma-source-1",
                    "path": "pricing.py",
                    "requirement": "ships_free should return true for 502.",
                    "candidates": [
                        "def ships_free(total): return total in (500,501)",
                        "def ships_free(total): return total >= 500",
                    ],
                }
                page.locator("#duelImport").set_input_files(
                    {
                        "name": "duel.json",
                        "mimeType": "application/json",
                        "buffer": json.dumps(bundle).encode(),
                    }
                )
                expect(page.locator("#battleRule")).to_have_value(bundle["requirement"])
                if os.getenv("AKUMA_TEST_BATTLE") == "1":
                    page.locator("#startBattle").click()
                    expect(page.locator("#battleBoard")).to_contain_text(
                        "wins", timeout=120000
                    )
                    page.locator("#reveal").click()
                    expect(page.locator("#battleBoard .winner")).to_contain_text(
                        "Source 2"
                    )
                    print(
                        "Code Duel imported both full files, verified Source 2 in Docker",
                        flush=True,
                    )
                click("close")
                click("battle-open")
                page.set_viewport_size({"width": 390, "height": 844})
                expect(page.locator(".player")).to_have_count(2)
                page.locator("#addPlayer").click()
                expect(page.locator(".player")).to_have_count(3)
                page.locator("#startBattle").click()
                expect(page.locator("#battleError")).to_contain_text(
                    "distinct agent names"
                )
                page.get_by_label("Remove patch").last.click()
                assert page.locator("dialog").evaluate(
                    "(e)=>e.scrollWidth<=e.clientWidth"
                )
                shot("battle-mobile")
                page.set_viewport_size({"width": 1400, "height": 930})
                shot("battle")
                if os.getenv("AKUMA_TEST_BATTLE") == "1":
                    page.locator("#startBattle").click()
                    board = page.locator("#battleBoard")
                    expect(board).to_contain_text("wins", timeout=120000)
                    expect(board).to_contain_text("Fails at 502")
                    expect(board).not_to_contain_text("Inclusive")
                    expect(board).not_to_contain_text("Two values")
                    change_map = board.locator(".behavior")
                    expect(change_map.locator("option")).to_have_count(2)
                    search = change_map.get_by_label("Search checks")
                    search.fill("502")
                    expect(change_map.locator(".mapDetail")).to_contain_text(
                        "Regressed"
                    )
                    expect(change_map.locator(".mapDetail")).to_contain_text(
                        "Still passing"
                    )
                    change_map.locator("select").select_option("B")
                    expect(change_map.locator(".mapDetail")).to_contain_text(
                        "Input 502"
                    )
                    change_map.locator("summary").click()
                    expect(change_map.locator("pre")).to_contain_text("subject(502)")
                    page.locator("#reveal").click()
                    expect(board.locator(".winner")).to_contain_text("Inclusive")
                    with page.expect_download() as md:
                        page.locator("#scorecard").click()
                    scorecard = md.value.path().read_text(encoding="utf8")
                    assert "WINNER" in scorecard and "Inclusive" not in scorecard
                    with page.expect_download() as data:
                        page.locator("#evidence").click()
                    report = json.loads(data.value.path().read_bytes())
                    assert all(r["score"]["tests"] == 3 for r in report["candidates"])
                    assert "Inclusive" not in str(report)
                    shot("battle-results")
                    print(
                        "Agent Battles passed blind scoring, 502, reveal and both exports",
                        flush=True,
                    )
                    page.locator("#editBattle").click()
                    expect(page.locator(".player")).to_have_count(2)
                click("close")
                click("lab")
                expect(page.locator("#left")).to_have_value(
                    Path("examples/inclusive.diff").read_text()
                )
                expect(page.locator("#rule")).to_have_value(
                    re.compile("pricing.ships_free")
                )
                if os.getenv("AKUMA_TEST_BATTLE") == "1":
                    page.locator("#left").fill(
                        Path("examples/lab/incorrect.diff").read_text()
                    )
                    click("impact")
                    panel = page.locator("#labResult .behavior")
                    expect(panel).to_be_visible(timeout=120000)
                    panel.locator(".mapFilter.fixed").click()
                    expect(panel.locator(".tiles button")).to_have_count(2)
                    panel.locator(".mapFilter.regressed").click()
                    panel.get_by_label("Search checks").fill("502")
                    expect(panel.locator(".mapDetail")).to_contain_text("Input 502")
                    expect(panel.locator(".mapDetail")).to_contain_text("Before · pass")
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.locator("dialog").evaluate(
                        "(el)=>el.scrollWidth<=el.clientWidth"
                    )
                    page.set_viewport_size({"width": 1400, "height": 930})
                    print(
                        "Behaviour map passed battle comparison, pytest detail, patch filters and mobile width",
                        flush=True,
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
                shot("candidate")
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
                page.set_viewport_size({"width": 1400, "height": 930})
                shot("failure")
                page.set_viewport_size({"width": 390, "height": 844})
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
