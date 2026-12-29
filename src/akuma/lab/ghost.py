"""Local browser checks only for user-reviewed, self-contained HTML."""

import os
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from akuma.core.models import digest


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["click", "fill", "expect", "check", "select", "press"]
    selector: str = Field(min_length=1, max_length=160)
    value: str = Field(default="", max_length=500)


def target(port=None, site=None, auth="none"):
    if site is not None and (
        port is not None
        or not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?/?", site)
    ):
        raise ValueError("use one trusted HTTPS origin")
    if auth not in ("none", "bearer", "cookie"):
        raise ValueError("invalid auth")
    if auth != "none" and not (site or port):
        raise ValueError("authentication needs an explicit app")
    if site:
        return str(httpx.URL(site.rstrip("/") + "/"))
    if port is not None and (type(port) is not int or not 1024 <= port <= 65535):
        raise ValueError("invalid port")
    return f"http://127.0.0.1:{port}/" if port else None


def permissions(actions):
    allowed = set()
    for item in actions or ():
        if (
            not re.fullmatch(r"(POST|PUT|PATCH|DELETE) /[A-Za-z0-9_/-]{1,200}", item)
            or "//" in item
        ):
            raise ValueError("specify one method and exact path")
        allowed.add(tuple(item.split(" ")))
    return allowed


def ghost(
    page_file, journey, trusted, *, port=None, site=None, auth="none", actions=()
):
    allowed = permissions(actions)
    if allowed and (not trusted or auth == "none"):
        raise ValueError("actions need an authorized session")
    origin = target(port, site, auth)
    headers = {}
    if auth != "none":
        value = os.environ.get("AKUMA_GHOST_AUTH", "")
        if not re.fullmatch(r"[ -~]{1,4096}", value) or not value.strip():
            raise ValueError("missing test session")
        headers = (
            {"Authorization": "Bearer " + value}
            if auth == "bearer"
            else {"Cookie": value}
        )

    if (
        not trusted
        or (not origin and page_file.stat().st_size > 1000000)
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
    html = page_file.read_bytes() if not origin else None
    results = []
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(
                env={k: v for k, v in os.environ.items() if k != "AKUMA_GHOST_AUTH"}
            )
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
            writes = []
            blocked = []

            def serve(route, request, seen=requests, sent=writes, denied=blocked):
                req = route.request
                if not origin or not req.url.startswith(origin) or len(seen) >= 80:
                    return route.abort()
                seen.append(req.url)
                content = None
                outgoing = headers.copy()
                if req.method != "GET":
                    key = (req.method, req.url[len(origin) - 1 :])
                    content = req.post_data_buffer or b""
                    kind = (
                        req.headers.get("content-type", "")
                        .split(";")[0]
                        .strip()
                        .lower()
                    )
                    if (
                        key not in allowed
                        or len(sent) >= 10
                        or len(content) > 64000
                        or (
                            content
                            and kind
                            not in (
                                "application/json",
                                "application/x-www-form-urlencoded",
                                "text/plain",
                            )
                        )
                    ):
                        denied.append(True)
                        return route.abort()
                    sent.append({"action": " ".join(key), "ok": False})
                    outgoing["Origin"] = origin.rstrip("/")
                    if kind:
                        outgoing["Content-Type"] = kind

                try:
                    with httpx.stream(
                        req.method,
                        req.url,
                        content=content,
                        headers=outgoing,
                        trust_env=False,
                        follow_redirects=False,
                        timeout=3,
                    ) as response:
                        if req.method != "GET":
                            sent[-1]["ok"] = response.is_success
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
                    if not response or not response.ok:
                        raise AssertionError("app unavailable or unauthorized")
                else:
                    page.set_content(html.decode(), wait_until="domcontentloaded")
                for i, s in enumerate(steps, 1):
                    item = page.locator(s.selector)
                    if s.action == "click":
                        item.click()
                    elif s.action == "select":
                        item.select_option(s.value)
                    elif s.action == "check":
                        item.check()
                    elif s.action == "press":
                        item.press(s.value)
                    elif s.action == "fill":
                        item.fill(s.value)
                    else:
                        expect(item).to_be_visible(timeout=3000)
                        expect(item).to_contain_text(s.value, timeout=3000)
                if (
                    not errors
                    and not blocked
                    and all(x["ok"] for x in writes)
                    and (not allowed or writes)
                ):
                    row["verdict"] = "PASS"
            except (Error, AssertionError):
                row["failed_step"] = i
            finally:
                row["writes"] = writes
                row["blocked_writes"] = len(blocked)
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
        "auth": auth,
        "runs": results,
    }
