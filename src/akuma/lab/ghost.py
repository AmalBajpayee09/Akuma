"""Local browser checks only for user-reviewed, self-contained HTML."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from akuma.core.models import digest


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["click", "fill", "expect"]
    selector: str = Field(min_length=1, max_length=160)
    value: str = Field(default="", max_length=500)


def ghost(page_file, journey, trusted):
    if (
        not trusted
        or page_file.stat().st_size > 1000000
        or journey.stat().st_size > 32000
    ):
        raise ValueError("review the local page first")
    steps = TypeAdapter(list[Step]).validate_json(journey.read_bytes())
    if (
        not 1 <= len(steps) <= 20
        or steps[-1].action != "expect"
        or any(s.action == "expect" and not s.value.strip() for s in steps)
    ):
        raise ValueError("end with an expected result")
    try:
        from playwright.sync_api import Error, expect, sync_playwright
    except ImportError as exc:
        raise RuntimeError("install browser extra") from exc
    html = page_file.read_bytes()
    results = []
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Error as exc:
            raise RuntimeError("install Chromium") from exc
        for w, h in [(1366, 768), (390, 844)]:
            ctx = browser.new_context(
                viewport={"width": w, "height": h},
                service_workers="block",
                accept_downloads=False,
                offline=True,
            )
            ctx.route("**/*", lambda route: route.abort())
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            page = ctx.new_page()
            page.set_default_timeout(3000)
            errors = []
            page.on("pageerror", lambda _, log=errors: log.append(True))
            i = 0
            row = {"width": w, "height": h, "verdict": "FAIL"}
            try:
                page.set_content(html.decode(), wait_until="domcontentloaded")
                for i, s in enumerate(steps, 1):
                    item = page.locator(s.selector)
                    if s.action == "click":
                        item.click()
                    elif s.action == "fill":
                        item.fill(s.value)
                    else:
                        expect(item).to_be_visible(timeout=3000)
                        expect(item).to_contain_text(s.value, timeout=3000)
                if not errors:
                    row["verdict"] = "PASS"
            except (Error, AssertionError):
                row["failed_step"] = i
            finally:
                row["page_errors"] = len(errors)
                results.append(row)
                ctx.close()
        browser.close()
    return {
        "feature": "ghost",
        "verdict": "PASS" if all(r["verdict"] == "PASS" for r in results) else "FAIL",
        "page_sha256": digest(html),
        "runs": results,
    }
