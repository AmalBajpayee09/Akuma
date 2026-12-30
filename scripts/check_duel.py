"""Exercise the offline website and optionally verify exported cases in Docker."""

import json
import sys
import tempfile
from pathlib import Path

from build_duel import ROOT, build
from playwright.sync_api import expect, sync_playwright

from akuma.lab import duel, engine
from akuma.lab.patch import apply


def main():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        page_path = build(Path(tmp))
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 970})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.context.set_offline(True)
        page.goto(page_path.as_uri())
        expect(page.locator("#verdict")).to_have_text("Patch B matches")
        expect(page.locator("#x")).to_have_value("501")
        if "--shot" in sys.argv:
            page.screenshot(path="/tmp/duel.png", full_page=True)

        def download(selector):
            with page.expect_download() as event:
                page.click("#" + selector)
            return event.value.path().read_bytes()

        page.click("#localGuide summary")
        expect(page.locator("#localGuide pre")).to_contain_text(
            "akuma studio --module-root"
        )
        page.click("#samplePlan")
        expect(page.locator("#plan")).to_contain_text("pnpm test")
        assert len(json.loads(download("savePlan"))) == 4
        page.locator("#folder").set_input_files(str(ROOT / "examples/node"))
        expect(page.locator("#plan")).to_contain_text("npm test")
        page.click("#measure")
        expect(page.locator("#score")).to_contain_text("3136 / 3136")
        page.click("#tour")
        expect(page.locator("#x")).to_have_value("501")
        replay = download("share")
        rule = engine.Rule.model_validate_json(download("ruleFile"))
        assert (501, True) in rule.examples
        test = download("pytest")
        compile(test, "test_duel.py", "exec")
        assert b"501 | true | false | true" in download("note")
        page.click("#next")
        expect(page.locator("#x")).to_have_value("502")
        page.click('[data-index="1"]')
        expect(page.locator("#verdict")).to_have_text("Patch A matches")
        page.click('[data-index="3"]')
        expect(page.locator("#verdict")).to_have_text("Neither matches")
        page.locator("#file").set_input_files(
            {"name": "duel.json", "mimeType": "application/json", "buffer": replay}
        )
        expect(page.locator("#x")).to_have_value("501")
        page.fill("#a", "total > 499")
        expect(page.locator("#proof")).to_be_hidden()
        page.click("#run")
        expect(page.locator("#verdict")).to_have_text("Both match")
        for bad in [
            "total > 500.1",
            "other > 500",
            "alert(1)",
            "total >= 500 || true",
            "total > 1e3",
        ]:
            page.fill("#a", bad)
            page.click("#run")
            expect(page.locator("#error")).not_to_be_empty()
            expect(page.locator("#proof")).to_be_hidden()
        page.click("#reset")
        page.set_viewport_size({"width": 360, "height": 800})
        for i in range(4):
            page.click(f'[data-index="{i}"]')
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.click("#sourceMode")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.fill("#sourcePath", "../bad.py")
        page.click("#bundle")
        expect(page.locator("#sourceStatus")).to_contain_text("relative")
        page.click("#restoreSource")
        bundle = duel.Bundle.model_validate_json(download("bundle"))
        assert bundle.path == "pricing.py" and len(bundle.candidates) == 2
        fake = {
            "feature": "source-duel",
            "outcome": "WINNER",
            "target": "pricing.ships_free",
            "baseline": {"label": "baseline", "verdict": "FAIL"},
            "candidates": [
                {"label": "A", "verdict": "FAIL"},
                {"label": "B", "verdict": "PASS"},
            ],
        }
        page.locator("#reportFile").set_input_files(
            {
                "name": "result.json",
                "mimeType": "application/json",
                "buffer": json.dumps(fake).encode(),
            }
        )
        expect(page.locator("#reportResult")).to_contain_text("WINNER")
        page.click("#logicMode")
        assert not errors, errors
        page.get_by_text("Diff Lens", exact=True).first.click()
        expect(page.locator("#pivot")).to_have_text("total = 500")
        browser.close()
        print(
            "Offline Patch Duel, replay, exports, validation and mobile checks passed",
            flush=True,
        )
    if "--docker" in sys.argv:
        base = engine.read(ROOT / "examples/python")
        report = duel.evaluate_bundle(base, bundle)
        assert report["winners"] == ["B"] and report["candidates"][0]["counterexample"][
            "smallest"
        ]["input"] == [502]
        print("Full-file bundle tested in Docker, B wins at 502", flush=True)
        image = engine.image_id()
        for path, expected in [
            ("lab/incorrect.diff", "FAIL"),
            ("inclusive.diff", "PASS"),
        ]:
            candidate = apply(base, (ROOT / "examples" / path).read_bytes())
            outcome = engine.trial(candidate, image, rule)
            assert outcome["verdict"] == expected, outcome
            if expected == "FAIL":
                assert outcome["counterexample"]["smallest"]["input"] == 501
            candidate["test_duel.py"] = test
            assert engine.trial(candidate, image)["verdict"] == expected
            print("Verified rule and generated pytest", path, expected, flush=True)


if __name__ == "__main__":
    main()
