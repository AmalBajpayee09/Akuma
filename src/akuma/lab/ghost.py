"""Local browser checks only for user-reviewed, self-contained HTML."""

from typing import Literal

import httpx

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from akuma.core.models import digest


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["click", "fill", "expect"]
    selector: str = Field(min_length=1, max_length=160)
    value: str = Field(default="", max_length=500)


def ghost(page_file, journey, trusted, *, port=None):
    if port is not None and (type(port) is not int or not 1024 <= port <= 65535):
        raise ValueError("invalid port")
    origin = f"http://127.0.0.1:{port}/" if port else None
    if (
        not trusted
        or (not port and page_file.stat().st_size > 1000000)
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
    html = page_file.read_bytes() if not port else None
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
            requests = []

            def serve(route, request, seen=requests):
                req = route.request
                if (
                    not origin
                    or not req.url.startswith(origin)
                    or req.method != "GET"
                    or len(seen) >= 80
                ):
                    return route.abort()
                seen.append(req.url)
                try:
                    with httpx.stream(
                        "GET",
                        req.url,
                        trust_env=False,
                        follow_redirects=False,
                        timeout=3,
                    ) as response:
                        if 300 <= response.status_code < 400:
                            return route.abort()
                        data = bytearray()
                        for block in response.iter_bytes(65536):
                            data.extend(block)
                            if len(data) > 2000000:
                                return route.abort()
                        return route.fulfill(
                            status=response.status_code,
                            body=bytes(data),
                            content_type=response.headers.get(
                                "content-type", "application/octet-stream"
                            ),
                        )
                except httpx.HTTPError:
                    return route.abort()

            ctx.route("**/*", serve)
            ctx.route_web_socket("**/*", lambda ws: ws.close())
            page = ctx.new_page()
            page.set_default_timeout(3000)
            errors = []
            page.on("pageerror", lambda _, log=errors: log.append(True))
            i = 0
            row = {"width": w, "height": h, "verdict": "FAIL"}
            try:
                if origin:
                    response = page.goto(
                        origin, wait_until="domcontentloaded", timeout=10000
                    )
                    assert response and response.ok
                else:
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
                row["requests"] = len(requests)
                row["page_errors"] = len(errors)
                results.append(row)
                ctx.close()
        browser.close()
    return {
        "feature": "ghost",
        "verdict": "PASS" if all(r["verdict"] == "PASS" for r in results) else "FAIL",
        "page_sha256": digest(html) if html is not None else None,
        "origin": origin,
        "runs": results,
    }
