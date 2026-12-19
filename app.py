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
MAX_BODY = 256_000
MAX_PAPER_CHARS = 55_000
RATE_WINDOW = 600
RATE_LIMIT = 10
_rate_lock = threading.Lock()
_requests = defaultdict(deque)


def api_response(path, body=None, client_ip="unknown"):
    if path == "/api/status":
        return 200, providers.status()
    if path == "/api/chat":
        return api_chat(body, client_ip)
    if path != "/api/check":
        return 404, {"error": "Not found."}
    if not isinstance(body, dict):
        return 400, {"error": "Send a JSON object containing a claim."}
    claim = body.get("claim")
    if not isinstance(claim, str) or not claim.strip() or len(claim.strip()) > 1000:
        return 400, {"error": "Enter a claim of 1–1,000 characters."}
    if not providers.status()["ready"]:
        return 503, {"error": "Add GEMINI_API_KEY and GROQ_API_KEY to enable claim checking."}

    limited = _consume_rate_limit(client_ip)
    if limited:
        return 429, {"error": "Too many checks. Wait a few minutes and try again."}

    try:
        papers, search_warnings = sources.search_all(claim.strip())
        result = providers.check_claim(claim.strip(), papers, search_warnings)
        return 200, result
    except Exception as exc:
        logging.error("Claim check failed (%s).", type(exc).__name__)
        return 502, {"error": "The check failed. Review server configuration and try again."}


def _consume_rate_limit(client_ip):
    now = time.time()
    with _rate_lock:
        requests_for_ip = _requests[client_ip]
        while requests_for_ip and now - requests_for_ip[0] > RATE_WINDOW:
            requests_for_ip.popleft()
        if len(requests_for_ip) >= RATE_LIMIT:
            return True
        requests_for_ip.append(now)
        if len(_requests) > 5000:
            _requests.clear()
    return False


def _valid_conversation(value):
    if not isinstance(value, list):
        return []
    messages = []
    for item in value[-8:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            messages.append({"role": item["role"], "content": content[:1500]})
    return messages


def api_chat(body, client_ip="unknown", progress=None, consume_rate=True):
    if not isinstance(body, dict):
        return 400, {"error": "Send a JSON object containing a prompt."}
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
        return 400, {"error": "Enter a request of 1–2,000 characters."}
    paper_text = body.get("paper_text", "")
    if not isinstance(paper_text, str) or len(paper_text) > MAX_PAPER_CHARS:
        return 400, {"error": "Paper text must be no more than 55,000 characters."}
    if not providers.status()["ready"]:
        return 503, {"error": "Add GEMINI_API_KEY and GROQ_API_KEY to enable the research assistant."}
    if consume_rate and _consume_rate_limit(client_ip):
        return 429, {"error": "Too many requests. Wait a few minutes and try again."}

    try:
        if paper_text.strip():
            if progress:
                progress("Extracting text from the paper you provided…")
            papers = [sources.paper_from_user_text(
                paper_text,
                title=str(body.get("source_title") or "")[:500],
                authors=str(body.get("source_authors") or "")[:500],
                year=str(body.get("source_year") or "")[:4],
                doi=str(body.get("source_doi") or "")[:150],
            )]
            search_warnings = []
        else:
            if progress:
                progress("Searching OpenAlex, arXiv, and Crossref…")
            conversation = _valid_conversation(body.get("conversation"))
            previous_user = next(
                (item["content"] for item in reversed(conversation) if item["role"] == "user"),
                "",
            )
            query = (previous_user + " " + prompt.strip()).strip()[-500:]
            papers, search_warnings = sources.search_all(query)
        result = providers.chat(
            prompt.strip(),
            papers,
            _valid_conversation(body.get("conversation")),
            search_warnings,
            progress,
        )
        return 200, result
    except Exception as exc:
        logging.error("Research chat failed (%s).", type(exc).__name__)
        return 502, {"error": "The request failed. Review server configuration and try again."}


def _validate_chat(body):
    if not isinstance(body, dict):
        return 400, {"error": "Send a JSON object containing a prompt."}
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
        return 400, {"error": "Enter a request of 1–2,000 characters."}
    paper_text = body.get("paper_text", "")
    if not isinstance(paper_text, str) or len(paper_text) > MAX_PAPER_CHARS:
        return 400, {"error": "Paper text must be no more than 55,000 characters."}
    return 200, {}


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
        if self.path not in {"/api/check", "/api/chat"}:
            self._send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._send_json(413, {"error": "Request body must be between 1 byte and 256 KB."})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return
        if self.path == "/api/chat":
            self._stream_chat(body)
        else:
            status, result = api_response("/api/check", body, self.client_address[0])
            self._send_json(status, result)

    def _stream_chat(self, body):
        status, error = _validate_chat(body)
        if status != 200:
            self._send_json(status, error)
            return
        if not providers.status()["ready"]:
            self._send_json(503, {"error": "Add GEMINI_API_KEY and GROQ_API_KEY to enable the research assistant."})
            return
        if _consume_rate_limit(self.client_address[0]):
            self._send_json(429, {"error": "Too many requests. Wait a few minutes and try again."})
            return

        self.send_response(200)
        self._headers("text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(event, data):
            payload = json.dumps(data, ensure_ascii=False)
            self.wfile.write(f"event: {event}\ndata: {payload}\n\n".encode("utf-8"))
            self.wfile.flush()

        result_status, result = api_chat(
            body,
            self.client_address[0],
            lambda text: emit("stage", {"text": text}),
            consume_rate=False,
        )
        if result_status == 200:
            emit("result", result)
        else:
            emit("error", result)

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
