# renderer/dev_server.py
"""
Local HTTP server for the ForgeUI sandbox.

Serves the generated HTML on localhost with a random free port.
Used as a context manager so it auto-shuts-down when done.

    with SandboxServer(html) as server:
        # server.url → "http://127.0.0.1:54321"
        playwright_page.goto(server.url)
"""

import http.server
import socket
import threading


class SandboxServer:
    """Context-managed local HTTP server that serves a single HTML page."""

    def __init__(self, html_content: str):
        self.html_content = html_content
        self._server: http.server.HTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int | None = None

    def __enter__(self) -> "SandboxServer":
        # Let the OS pick a free port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("", 0))
            self.port = s.getsockname()[1]

        html_bytes = self.html_content.encode("utf-8")

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(inner_self):
                inner_self.send_response(200)
                inner_self.send_header("Content-Type", "text/html; charset=utf-8")
                inner_self.send_header("Content-Length", str(len(html_bytes)))
                inner_self.send_header("Access-Control-Allow-Origin", "*")
                inner_self.end_headers()
                inner_self.wfile.write(html_bytes)

            def log_message(inner_self, fmt, *args):
                pass  # Suppress request logging

        self._server = http.server.HTTPServer(("127.0.0.1", self.port), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *args):
        if self._server:
            self._server.shutdown()
        if self._thread:
            self._thread.join(timeout=5)
        self._server = None
        self._thread = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"
