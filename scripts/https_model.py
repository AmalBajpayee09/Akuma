"""Exercise the HTTPS chat adapter against a live loopback Ollama instance."""

import http.client
import os
import secrets
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from akuma.providers.http import Chat
from akuma.repair.boundary import Choice


def main():
    key = secrets.token_hex(32)
    endpoint = "/v1/chat/completions"

    class Gateway(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if (
                self.path != endpoint
                or not 0 < size <= 4096
                or self.headers.get("Authorization") != "Bearer " + key
            ):
                self.send_error(403)
                return
            upstream = http.client.HTTPConnection("127.0.0.1", 11434, timeout=90)
            try:
                upstream.request(
                    "POST",
                    endpoint,
                    self.rfile.read(size),
                    {"Content-Type": "application/json"},
                )
                response = upstream.getresponse()
                self.send_response(response.status)
                self.end_headers()
                self.wfile.write(response.read(65537))
            finally:
                upstream.close()

    with (
        tempfile.TemporaryDirectory() as tmp,
        HTTPServer(("127.0.0.1", 0), Gateway) as server,
    ):
        cert, private = Path(tmp) / "tls.pem", Path(tmp) / "key.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-subj",
                "/CN=localhost",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-keyout",
                private,
                "-out",
                cert,
                "-days",
                "1",
            ],
            check=True,
            stderr=subprocess.DEVNULL,
        )
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, private)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.dict(
                os.environ,
                SSL_CERT_FILE=str(cert),
                AKUMA_API_KEY=key,
                AKUMA_CHAT_URL=f"https://127.0.0.1:{server.server_port}{endpoint}",
            ):
                client = Chat("openai", "qwen2.5-coder:1.5b")
                reply = client.complete(
                    {
                        "messages": [
                            {
                                "role": "user",
                                "content": 'Choose the Python operator for x greater than or equal to 500. Return only JSON with one key "operator" and the operator string as its value.',
                            }
                        ]
                    },
                    100,
                    Choice,
                )
                assert (
                    reply.operator == ">="
                    and client.usage.get("completion_tokens", 0) > 0
                )
                print("Hosted Ollama HTTPS chat verified", client.usage)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
