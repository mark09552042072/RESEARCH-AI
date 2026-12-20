"""Standard-library web server for Dayboard's local planner and source search."""

from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import threading
import time

import sources

ROOT = Path(__file__).resolve().parent
MAX_BODY = 16_000
RATE_WINDOW = 600
RATE_LIMIT = 30
_rate_lock = threading.Lock()
_requests = defaultdict(deque)
_STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/planner.js": ("planner.js", "text/javascript; charset=utf-8"),
}


def _consume_rate_limit(client_ip):
    now = time.time()
    with _rate_lock:
        recent = _requests[client_ip]
        while recent and now - recent[0] > RATE_WINDOW:
            recent.popleft()
        if len(recent) >= RATE_LIMIT:
            return True
        recent.append(now)
        if len(_requests) > 5000:
            _requests.clear()
    return False


def api_response(path, body=None, client_ip="unknown"):
    if path != "/api/search":
        return 404, {"error": "Not found."}
    if not isinstance(body, dict):
        return 400, {"error": "Send a JSON object containing a search query."}
    query = body.get("query")
    if not isinstance(query, str) or not query.strip() or len(query.strip()) > 300:
        return 400, {"error": "Enter a topic or keywords (1–300 characters)."}
    year = body.get("year", "")
    if year and (not isinstance(year, str) or not year.isdigit() or len(year) != 4):
        return 400, {"error": "Choose a four-digit publication year."}
    provider = body.get("source", "all")
    if provider not in {"all", "OpenAlex", "Crossref", "arXiv"}:
        return 400, {"error": "Choose a supported source."}
    if _consume_rate_limit(client_ip):
        return 429, {"error": "Search limit reached. Wait a few minutes and try again."}
    try:
        papers, warnings = sources.search_all(query.strip(), year=year, source=provider)
        return 200, {"papers": papers, "warnings": warnings}
    except Exception as exc:
        logging.error("Article search failed (%s).", type(exc).__name__)
        return 502, {"error": "Search failed. Please try again shortly."}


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
        static = _STATIC_FILES.get(self.path)
        if static:
            filename, content_type = static
            try:
                data = (ROOT / filename).read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self._headers(content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self._send_json(404, {"error": "Not found."})

    def do_POST(self):
        if self.path != "/api/search":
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
        status, result = api_response(self.path, body, self.client_address[0])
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
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    logging.info("Dayboard listening on %s:%s", host, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
