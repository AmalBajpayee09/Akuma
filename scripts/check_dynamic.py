"""Exercise the local browser bridge with a disposable, developer-owned app."""

import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from akuma.lab.ghost import ghost


class App(BaseHTTPRequestHandler):
    expected = None
    foreign = None
    hits = 0

    def do_GET(self):
        if self.expected and self.headers.get(self.expected[0]) != self.expected[1]:
            self.send_error(401)
            return
        data = {
            "/": b'<input id="total"><button id="quote">Quote</button><output id="result"></output><script src="/app.js"></script>',
            "/app.js": b'quote.onclick=async()=>{result.innerText=await(await fetch("/price?total="+total.value)).text()}',
            "/price?total=500": b"Free shipping",
        }
        if self.path == "/" and self.foreign:
            data["/"] += f'<img src="http://127.0.0.1:{self.foreign}/blocked">'.encode()
        self.send_response(200 if self.path in data else 404)
        self.send_header(
            "Content-Type",
            "application/javascript" if self.path.endswith(".js") else "text/html",
        )
        self.end_headers()
        self.wfile.write(data.get(self.path, b""))


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), App) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = ghost(
                None, Path("examples/lab/journey.json"), True, port=server.server_port
            )
            print(result)
            assert result["verdict"] == "PASS" and all(
                row["requests"] >= 3 for row in result["runs"]
            )

            class Foreign(BaseHTTPRequestHandler):
                def do_GET(self):
                    App.hits += 1
                    self.send_error(403)

            with ThreadingHTTPServer(("127.0.0.1", 0), Foreign) as foreign:
                Thread(target=foreign.serve_forever, daemon=True).start()
                App.foreign = foreign.server_port
                try:
                    for mode in ("bearer", "cookie"):
                        token = secrets.token_hex(24)
                        value = token if mode == "bearer" else "session=" + token
                        os.environ["AKUMA_GHOST_AUTH"] = value
                        App.expected = (
                            ("Authorization", "Bearer " + value)
                            if mode == "bearer"
                            else ("Cookie", value)
                        )

                        def check(auth, port=server.server_port):
                            return ghost(
                                None,
                                Path("examples/lab/journey.json"),
                                True,
                                port=port,
                                auth=auth,
                            )

                        assert check("none")["verdict"] == "FAIL"
                        report = check(mode)
                        assert report["verdict"] == "PASS" and token not in str(report)
                        assert App.hits == 0
                        print(mode, report["verdict"], "foreign requests", App.hits)
                finally:
                    foreign.shutdown()
        finally:
            server.shutdown()
