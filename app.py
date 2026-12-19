"""Small standard-library web server for the standalone Research AI app."""

from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import threading
import time

import providers
import sources

ROOT = Path(__file__).resolve().parent
MAX_BODY = 16_384
RATE_WINDOW = 600
RATE_LIMIT = 10
_rate_lock = threading.Lock()
_requests = defaultdict(deque)


def api_response(path, body=None, client_ip="unknown"):
    if path == "/api/status":
        return 200, providers.status()
    if path != "/api/check":
        return 404, {"error": "Not found."}
    if not isinstance(body, dict):
        return 400, {"error": "Send a JSON object containing a claim."}
    claim = body.get("claim")
    if not isinstance(claim, str) or not claim.strip() or len(claim.strip()) > 1000:
        return 400, {"error": "Enter a claim of 1–1,000 characters."}
    if not providers.status()["ready"]:
        return 503, {"error": "Add GEMINI_API_KEY and GROQ_API_KEY to enable claim checking."}

    now = time.time()
    with _rate_lock:
        requests_for_ip = _requests[client_ip]
        while requests_for_ip and now - requests_for_ip[0] > RATE_WINDOW:
            requests_for_ip.popleft()
        if len(requests_for_ip) >= RATE_LIMIT:
            return 429, {"error": "Too many checks. Wait a few minutes and try again."}
        requests_for_ip.append(now)
        if len(_requests) > 5000:
            _requests.clear()

    try:
        papers, search_warnings = sources.search_all(claim.strip())
        result = providers.check_claim(claim.strip(), papers, search_warnings)
        return 200, result
    except Exception as exc:
        logging.error("Claim check failed (%s).", type(exc).__name__)
        return 502, {"error": "The check failed. Review server configuration and try again."}


class Handler(BaseHTTPRequestHandler):
    def _headers(self, content_type):
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )

    def do_GET(self):
        if self.path in ("/", "/index.html", "/app.js", "/styles.css"):
            path = ROOT / ("index.html" if self.path == "/" else self.path.lstrip("/"))
            try:
                data = path.read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            content_type = "text/html; charset=utf-8" if path.suffix == ".html" else (
                "text/javascript; charset=utf-8" if path.suffix == ".js" else "text/css; charset=utf-8"
            )
            self._headers(content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path == "/api/status":
            self._send_json(200, providers.status())
            return
        self._send_json(404, {"error": "Not found."})

    def do_POST(self):
        if self.path != "/api/check":
            self._send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._send_json(413, {"error": "Request body must be between 1 byte and 16 KB."})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return
        status, result = api_response("/api/check", body, self.client_address[0])
        self._send_json(status, result)

    def _send_json(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._headers("application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        logging.info("%s - %s", self.client_address[0], fmt % args)


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    logging.info("Research AI listening on %s:%s", host, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
