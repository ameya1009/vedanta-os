import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vedanta_os import KnowledgeIndex


class TestVedantaOS(unittest.TestCase):
    def test_bm25_cited_search_and_answer(self):
        idx = KnowledgeIndex()
        idx.add_document("docs/api.md", "# Auth\nUse HMAC-SHA256 webhook signature verification.\n# Billing\nLedger reconciles COD and online payments.")
        idx.add_document("docs/ci.md", "# Testing\nRun Playwright UI tests and Supertest API checks in GitHub Actions.")
        res = idx.answer("How are webhook signatures verified?")
        self.assertGreaterEqual(len(res["citations"]), 1)
        self.assertEqual(res["citations"][0]["source"], "docs/api.md")
        self.assertEqual(res["citations"][0]["heading"], "Auth")
        self.assertIn("HMAC-SHA256", res["answer"])

    def test_offline_fallback_no_match(self):
        idx = KnowledgeIndex()
        idx.add_document("note.txt", "Pure embedded LoRa firmware.")
        res = idx.answer("quantum blockchain")
        self.assertEqual(res["citations"], [])
        self.assertIn("No grounded source found", res["answer"])

    def test_directory_ingest_filters_extensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "guide.md").write_text("# Setup\nInstall dependencies safely.", encoding="utf-8")
            (p / "binary.exe").write_bytes(b"MZ\x90\x00")
            idx = KnowledgeIndex()
            count = idx.ingest_directory(p)
            self.assertEqual(count, 1)
            hits = idx.search("dependencies")
            self.assertEqual(hits[0].source, "guide.md")

    def test_save_and_load_index_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            idx_path = Path(tmp) / "index.json"
            idx = KnowledgeIndex()
            idx.add_document("docs/ops.md", "# Backup\nSnapshots run nightly with SHA-256 verification.")
            idx.save_index(idx_path)

            reloaded = KnowledgeIndex()
            loaded = reloaded.load_index(idx_path)
            self.assertGreaterEqual(loaded, 1)
            hits = reloaded.search("nightly snapshots")
            self.assertEqual(hits[0].source, "docs/ops.md")


if __name__ == "__main__":
    unittest.main()
