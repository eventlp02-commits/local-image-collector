import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.catalog import Catalog
from image_collector.crawler import CrawlFrontier, PersistentCrawlFrontier, normalize_page_url


class CrawlerTests(unittest.TestCase):
    def test_normalizes_fragments_and_default_ports(self):
        self.assertEqual(normalize_page_url("HTTPS://Example.COM:443/gallery#top"), "https://example.com/gallery")
        self.assertEqual(normalize_page_url("http://example.com:80/a?b=1"), "http://example.com/a?b=1")

    def test_frontier_is_same_domain_bounded_and_deduplicated(self):
        frontier = CrawlFrontier("https://gallery.example/start", max_pages=3, max_depth=2, same_domain_only=True)
        self.assertEqual(frontier.pop(), ("https://gallery.example/start", 0))
        self.assertTrue(frontier.add("https://gallery.example/a#one", 1))
        self.assertFalse(frontier.add("https://gallery.example/a#two", 1))
        self.assertFalse(frontier.add("https://other.example/a", 1))
        self.assertFalse(frontier.add("https://gallery.example/deep", 3))
        self.assertTrue(frontier.add("https://gallery.example/b", 2))
        self.assertFalse(frontier.add("https://gallery.example/c", 2))
        self.assertEqual(frontier.queued, 2)

    def test_persistent_frontier_resumes_only_unfinished_pages(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("crawl", {"target_count": 1}, ["https://gallery.example/start"])
            input_row = catalog.pending_inputs(job_id)[0]
            frontier = PersistentCrawlFrontier(catalog, job_id, input_row["id"], input_row["input_value"], max_pages=4, max_depth=2)
            seed = frontier.pop()
            self.assertEqual(seed[:2], ("https://gallery.example/start", 0))
            self.assertTrue(frontier.add("https://gallery.example/page/2", 1))
            frontier.complete(seed[2])

            resumed = PersistentCrawlFrontier(catalog, job_id, input_row["id"], input_row["input_value"], max_pages=4, max_depth=2)
            self.assertEqual(resumed.pop()[:2], ("https://gallery.example/page/2", 1))
            self.assertEqual(catalog.crawl_page_counts(input_row["id"]), {"queued": 0, "running": 1, "completed": 1, "failed": 0})


if __name__ == "__main__":
    unittest.main()
