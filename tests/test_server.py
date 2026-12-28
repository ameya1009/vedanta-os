import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vedanta_os.server import create_server


class TestVedantaServer(unittest.TestCase):
    def setUp(self):
        self.server = create_server("127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        # Bypass HTTP(S)_PROXY env vars so loopback tests always hit the local server directly.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_healthz_and_ingest_query(self):
        with self.opener.open(f"http://127.0.0.1:{self.port}/healthz") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(json.loads(resp.read())["status"], "ok")

        ingest_req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/v1/ingest",
            data=json.dumps({"source": "docs/policy.md", "content": "# Auth\nCapability tokens expire in 15 minutes."}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.opener.open(ingest_req) as resp:
            self.assertEqual(resp.status, 201)
            self.assertGreaterEqual(json.loads(resp.read())["chunks_added"], 1)

        query_req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/v1/query",
            data=json.dumps({"query": "How long do capability tokens last?"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.opener.open(query_req) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read())
            self.assertGreaterEqual(len(body["citations"]), 1)
            self.assertEqual(body["citations"][0]["source"], "docs/policy.md")


if __name__ == "__main__":
    unittest.main()
