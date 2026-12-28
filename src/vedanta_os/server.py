"""Zero-dependency HTTP API server for Vedanta OS local-first cited RAG."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from .engine import KnowledgeIndex

MAX_JSON_BYTES = 1024 * 1024  # 1 MB
_INDEX = KnowledgeIndex()


class VedantaHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "invalid_content_length"})
            return None
        if length <= 0 or length > MAX_JSON_BYTES:
            self._send_json(413 if length > MAX_JSON_BYTES else 400, {"error": "invalid_payload_size"})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "invalid_json"})
            return None

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            self._send_json(200, {"status": "ok", "service": "vedanta-os", "chunks": len(_INDEX.chunks)})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        body = self._read_json()
        if body is None:
            return
        if self.path == "/api/v1/ingest":
            source = str(body.get("source", "")).strip()
            content = str(body.get("content", ""))
            if not source or not content:
                self._send_json(400, {"error": "source_and_content_required"})
                return
            added = _INDEX.add_document(source, content)
            self._send_json(201, {"source": source, "chunks_added": added, "total_chunks": len(_INDEX.chunks)})
            return
        if self.path == "/api/v1/query":
            query = str(body.get("query", "")).strip()
            if not query:
                self._send_json(400, {"error": "query_required"})
                return
            top_k = max(1, min(int(body.get("top_k", 3)), 10))
            self._send_json(200, _INDEX.answer(query, top_k=top_k))
            return
        self._send_json(404, {"error": "not_found"})


def create_server(host: str = "0.0.0.0", port: int = 8090) -> HTTPServer:
    return HTTPServer((host, port), VedantaHandler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8090"))
    print(f"vedanta-os listening on :{port}")
    create_server(port=port).serve_forever()
