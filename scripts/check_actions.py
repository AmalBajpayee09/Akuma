"""Disposable authenticated write checks. No persistent data or external accounts."""

import json
import os
import secrets
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import ClassVar

from akuma.lab.ghost import ghost


class App(BaseHTTPRequestHandler):
    calls: ClassVar[list] = []

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"""<input type="checkbox" id="agree"><select id="plan"><option>trial</option><option>dev</option></select>
        <button id="save">Save</button><output id="result"></output>
        <script>save.onclick=async()=>{if(agree.checked) result.innerText=await(await fetch('/profile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan:plan.value})})).text()}</script>""")

    def do_POST(self):
        if (
            self.path != "/profile"
            or self.headers.get("Authorization")
            != "Bearer " + os.environ["AKUMA_GHOST_AUTH"]
        ):
            self.send_error(403)
            return
        self.calls.append(
            json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        )
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Saved")


if __name__ == "__main__":
    os.environ["AKUMA_GHOST_AUTH"] = secrets.token_hex(16)
    with (
        tempfile.TemporaryDirectory() as temp,
        ThreadingHTTPServer(("127.0.0.1", 0), App) as server,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            path = Path(temp) / "journey.json"
            path.write_text(
                json.dumps(
                    [
                        {"action": "check", "selector": "#agree"},
                        {"action": "select", "selector": "#plan", "value": "dev"},
                        {"action": "click", "selector": "#save"},
                        {"action": "expect", "selector": "#result", "value": "Saved"},
                    ]
                )
            )
            for allow in [[], ["POST /profile"]]:
                result = ghost(
                    None,
                    path,
                    True,
                    port=server.server_port,
                    auth="bearer",
                    actions=allow,
                )
                assert result["verdict"] == ("PASS" if allow else "FAIL"), result
                assert App.calls == ([{"plan": "dev"}] * 2 if allow else [])
                assert os.environ["AKUMA_GHOST_AUTH"] not in str(result)
                print("Allowed routes", allow, result, flush=True)
        finally:
            server.shutdown()
