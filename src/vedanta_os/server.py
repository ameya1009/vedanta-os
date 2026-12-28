"""Zero-dependency HTTP API server for Vedanta OS local-first cited RAG."""

from __future__ import annotations

import hmac
import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

from .engine import KnowledgeIndex

MAX_JSON_BYTES = 1024 * 1024  # 1 MB
_INDEX_PATH = os.environ.get("INDEX_PATH", "").strip()
_INDEX = KnowledgeIndex()
if _INDEX_PATH and os.path.exists(_INDEX_PATH):
    _INDEX.load_index(_INDEX_PATH)
else:
    _INDEX.add_document(
        "docs/architecture.md",
        "# Security Model\nVedanta OS uses local-first BM25 retrieval with deterministic offline extractive fallback and path-traversal guards.\n"
        "# Ingestion Policy\nOnly .md and .txt documents up to 1 MB are accepted during directory ingestion.\n",
    )


def _configured_api_keys() -> list[str]:
    raw = os.environ.get("API_KEYS", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def _is_authorized(provided: str | None) -> bool:
    keys = _configured_api_keys()
    if not keys:
        return True
    if not provided:
        return False
    return any(hmac.compare_digest(provided, expected) for expected in keys)


class VedantaHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict, request_id: str | None = None) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Request-Id", request_id or str(uuid.uuid4()))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self, req_id: str) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "invalid_content_length"}, req_id)
            return None
        if length <= 0 or length > MAX_JSON_BYTES:
            self._send_json(413 if length > MAX_JSON_BYTES else 400, {"error": "invalid_payload_size"}, req_id)
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "invalid_json"}, req_id)
            return None

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/", "/healthz"):
            self._send_json(200, {"status": "ok", "service": "vedanta-os", "chunks": len(_INDEX.chunks)})
            return
        if path == "/readyz":
            self._send_json(
                200,
                {
                    "status": "ready",
                    "service": "vedanta-os",
                    "chunks": len(_INDEX.chunks),
                    "auth_enabled": bool(_configured_api_keys()),
                    "mode": "offline_extractive",
                },
            )
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        req_id = str(uuid.uuid4())
        if not _is_authorized(self.headers.get("X-API-Key")):
            self._send_json(401, {"error": "unauthorized"}, req_id)
            return
        body = self._read_json(req_id)
        if body is None:
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/v1/ingest":
            source = str(body.get("source", "")).strip()
            content = str(body.get("content", ""))
            if not source or not content:
                self._send_json(400, {"error": "source_and_content_required"}, req_id)
                return
            added = _INDEX.add_document(source, content)
            if _INDEX_PATH:
                _INDEX.save_index(_INDEX_PATH)
            self._send_json(201, {"source": source, "chunks_added": added, "total_chunks": len(_INDEX.chunks)}, req_id)
            return
        if path == "/api/v1/query":
            query = str(body.get("query", "")).strip()
            if not query:
                self._send_json(400, {"error": "query_required"}, req_id)
                return
            top_k = max(1, min(int(body.get("top_k", 3)), 10))
            self._send_json(200, _INDEX.answer(query, top_k=top_k), req_id)
            return
        self._send_json(404, {"error": "not_found"}, req_id)


def create_server(host: str = "0.0.0.0", port: int = 8090) -> HTTPServer:
    return HTTPServer((host, port), VedantaHandler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8090"))
    print(f"vedanta-os listening on :{port}")
    create_server(port=port).serve_forever()
