import functools
import os
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.catalog import Catalog
from image_collector.worker import Worker


PNG_1X1 = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cf00000004000101")


class IntegrationTests(unittest.TestCase):
    def test_generic_page_downloads_highest_srcset_and_records_report(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "large.png").write_bytes(PNG_1X1)
            (root / "small.png").write_bytes(PNG_1X1)
            (root / "page.html").write_text(
                '<title>Fixture</title><img src="/small.png" srcset="/small.png 100w, /large.png 1600w">',
                encoding="utf-8",
            )
            handler = functools.partial(SimpleHTTPRequestHandler, directory=str(root))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                db = Catalog(root / "catalog.sqlite3")
                job_id = db.create_job("fixture", {"target_count": 1, "output_dir": str(root / "assets")}, [f"http://127.0.0.1:{server.server_port}/page.html"])
                report = Worker(db, job_id, url_validator=lambda url: url).run()
                self.assertEqual(report["downloaded"], 1)
                self.assertGreater(report["bytes"], 0)
                asset = db.connection.execute("SELECT width, height FROM assets").fetchone()
                self.assertEqual((asset["width"], asset["height"]), (1, 1))
            finally:
                server.shutdown()
                thread.join(timeout=2)
                server.server_close()

    def test_direct_image_input_is_downloaded_and_keeps_input_metadata(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "direct.png").write_bytes(PNG_1X1)
            handler = functools.partial(SimpleHTTPRequestHandler, directory=str(root))
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                db = Catalog(root / "catalog.sqlite3")
                image_url = f"http://127.0.0.1:{server.server_port}/direct.png"
                job_id = db.create_job(
                    "direct", {"target_count": 1, "output_dir": str(root / "assets")},
                    [{"url": image_url, "source_url": "https://www.pinterest.com/pin/123/",
                      "keyword": "science", "tags": ["pinterest", "live_trial"]}],
                )
                report = Worker(db, job_id, url_validator=lambda url: url).run()
                self.assertEqual(report["downloaded"], 1)
                row = db.export_rows()[0]
                self.assertIn(image_url, row["source_media_urls"])
                self.assertIn("https://www.pinterest.com/pin/123/", row["source_urls"])
                self.assertIn("live_trial", row["tags"])
            finally:
                server.shutdown()
                thread.join(timeout=2)
                server.server_close()


if __name__ == "__main__":
    unittest.main()
