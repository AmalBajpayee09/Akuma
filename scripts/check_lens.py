"""Test the standalone file from the installed package, with no browser network."""

import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from akuma.interfaces import studio
from akuma.lab import engine


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 360, "height": 780})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.context.set_offline(True)
        page.goto(Path(studio.__file__).with_name("lens.html").as_uri())
        expect(page.locator("#pivot")).to_have_text("total = 500")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#minus")
        expect(page.locator("#state")).to_contain_text("Same result at 499")
        page.click("#reset")
        page.get_by_text("Turn this into an AKUMA test").click()
        page.fill("#target", "pricing.ships_free")
        page.click("#rule")
        expect(page.locator("#hint")).to_contain_text("Choose")
        page.select_option("#truth", "after")
        with page.expect_download() as saved:
            page.click("#rule")
        rule = engine.Rule.model_validate_json(saved.value.path().read_bytes())
        assert (500, True) in rule.examples and (499, False) in rule.examples
        with page.expect_download() as note:
            page.click("#export")
        assert "total = 500" in note.value.path().read_text(encoding="utf8")
        with page.expect_download() as vectors:
            page.click("#vectors")
        assert {"x": 500, "before": False, "after": True} in json.loads(
            vectors.value.path().read_bytes()
        )["cases"]
        # Compare the selected witness to exhaustive enumeration on small domains.
        count = page.evaluate("""() => {
          let n=0;
          for(const a in ops) for(const b in ops)
          for(let i=-3;i<=3;i++) for(let j=-3;j<=3;j++){
            const t=pair('return x '+a+' '+i,'return x '+b+' '+j);
            const x=[0,-1,1,-2,2,-3,3,-4,4].find(v=>ops[a](v,i)!==ops[b](v,j));
            if(t?.first.x!==x) throw Error('witness mismatch');
            n++;
          }
          return n;
        }""")
        assert count == 3136
        page.fill("#patch", "@@ -1 +1 @@\n-return amount > 0\n+return amount >= 0.1")
        expect(page.locator("#result")).to_be_hidden()
        page.click("#run")
        expect(page.locator("#status")).to_contain_text("No supported")
        patch = """--- a/a.go
+++ b/a.go
@@ -4 +5 @@
-for i := 0; i < 2; i++ {
+for i := 0; i < 3; i++ {
--- a/file.ts
+++ b/<b>bad</b>.ts
@@ -77 +79 @@
-for (let j = start; j !== end; j >= 0 ? j-- : j = last) {
+for (let j = start; j !== end; j > 0 ? j-- : j = last) {
"""
        page.set_input_files(
            "#file",
            {
                "name": "sample.patch",
                "mimeType": "text/plain",
                "buffer": patch.encode(),
            },
        )
        expect(page.locator("#pick option")).to_have_count(2)
        expect(page.locator("#pivot")).to_have_text("i = 2")
        page.select_option("#pick", "1")
        expect(page.locator("#pivot")).to_have_text("j = 0")
        assert "<b>" not in page.locator("#preview").text_content()
        assert ":79" in page.locator("#pick").text_content()
        page.click("#clear")
        expect(page.locator("#result")).to_be_hidden()
        assert not errors, errors
        browser.close()
    print("Offline browser passed", count, "comparison pairs")
    if "--docker" in sys.argv:
        files = engine.read("examples/python")
        result = engine.counterexample(files, rule)
        assert (
            result["verdict"] == "FAIL"
            and result["counterexample"]["smallest"]["input"] == 500
        )
        files["pricing.py"] = files["pricing.py"].replace(
            b"total > 500", b"total >= 500"
        )
        assert engine.counterexample(files, rule)["verdict"] == "PASS"
        print(
            "Exported rule reproduced 500 and verified the corrected fixture in Docker"
        )


if __name__ == "__main__":
    main()
