"""Exercise the local browser bridge with a disposable, developer-owned app."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from akuma.lab.ghost import ghost


class App(BaseHTTPRequestHandler):
    def do_GET(self):
        data = {
            "/": b'<input id="total"><button id="quote">Quote</button><output id="result"></output><script src="/app.js"></script>',
            "/app.js": b'quote.onclick=async()=>{result.innerText=await(await fetch("/price?total="+total.value)).text()}',
            "/price?total=500": b"Free shipping",
        }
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
        finally:
            server.shutdown()
