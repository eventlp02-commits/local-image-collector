import unittest

from image_collector.catalog import Catalog
from image_collector.browser_session import BrowserCollection
from image_collector.fetcher import FetchedPage
from image_collector.models import ImageCandidate, JobConfig
from image_collector.worker import Worker, classify_error, keyword_input_budget
from pathlib import Path
from tempfile import TemporaryDirectory


class WorkerTests(unittest.TestCase):
    def test_blocked_access_is_not_retried_forever(self):
        result = classify_error(403, "captcha page")
        self.assertEqual(result.kind, "blocked_access")
        self.assertFalse(result.retryable)

    def test_cancelled_job_does_not_start_work(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("cancelled", {"target_count": 1}, ["https://example.test"])
            catalog.set_job_status(job_id, "cancelled")
            report = Worker(catalog, job_id).run()
            self.assertEqual(report["status"], "cancelled")
            self.assertEqual(report["events"], 0)

    def test_worker_accepts_cli_config_that_already_contains_name(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("cli-config", {"name": "cli-config", "target_count": 1, "output_dir": str(Path(tmp) / "assets")}, [])
            report = Worker(catalog, job_id).run()
            self.assertIn(report["status"], {"partial", "completed"})

    def test_diverse_keyword_input_stops_after_150_successful_images(self):
        config = JobConfig(name="diverse", target_count=500, diversity_enabled=True)
        self.assertEqual(keyword_input_budget(config, 500, {"keyword": "信息图"}), 150)
        self.assertEqual(keyword_input_budget(config, 80, {"keyword": "海报"}), 80)
        self.assertEqual(keyword_input_budget(config, 500, {}), 500)

    def test_paused_worker_keeps_current_input_and_page_resumable(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("paused", {"target_count": 1}, ["https://example.test/page"])
            input_row = catalog.pending_inputs(job_id)[0]
            catalog.ensure_crawl_seed(job_id, input_row["id"], input_row["input_value"])
            page = catalog.next_crawl_page(input_row["id"])
            catalog.set_job_status(job_id, "paused")
            Worker(catalog, job_id)._restore_interrupted_page(input_row["id"], page["id"])
            self.assertEqual(catalog.crawl_page_counts(input_row["id"])["queued"], 1)

    def test_pausing_an_input_does_not_increment_its_attempt_twice(self):
        class PausingWorker(Worker):
            def _process_input(self, *args, **kwargs):
                self.catalog.set_job_status(self.job_id, "paused")
                return "running", ""

        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job(
                "paused", {"target_count": 1, "output_dir": str(Path(tmp) / "assets")},
                ["https://example.test/page"],
            )

            PausingWorker(catalog, job_id).run()

            input_row = catalog.connection.execute(
                "SELECT status, attempts FROM job_inputs WHERE job_id = ?", (job_id,)
            ).fetchone()
            self.assertEqual((input_row["status"], input_row["attempts"]), ("running", 1))

    def test_pause_after_page_pop_requeues_the_unprocessed_page(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("paused", {"target_count": 1}, ["https://example.test/page"])
            input_row = catalog.pending_inputs(job_id)[0]

            class PausingFetcher:
                def fetch(self, url):
                    catalog.set_job_status(job_id, "paused")
                    return FetchedPage(url, b"<html></html>", "text/html", 200, 1.0, 0.0)

            status, error = Worker(catalog, job_id)._process_input(
                input_row["input_value"], JobConfig(name="paused", target_count=1),
                downloader=object(), scheduler=object(), remaining=1,
                input_id=input_row["id"], fetcher=PausingFetcher(),
            )

            self.assertEqual((status, error), ("running", ""))
            self.assertEqual(catalog.crawl_page_counts(input_row["id"]), {
                "queued": 1, "running": 0, "completed": 0, "failed": 0,
            })

    def test_persistent_chrome_xhs_input_uses_browser_candidates_and_existing_download_pipeline(self):
        class BrowserSession:
            def collect_profile(self, url, target_count, max_scrolls):
                self.call = (url, target_count, max_scrolls)
                return BrowserCollection("设计账号 - 小红书", [
                    ImageCandidate("https://sns-webpic-qc.xhscdn.com/cover.webp", 900, 1200, source_url=url)
                ])

        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("xhs", {"target_count": 3}, ["https://www.xiaohongshu.com/user/profile/abc"])
            session = BrowserSession()
            worker = Worker(catalog, job_id, browser_session=session)
            downloaded = []
            worker._download_candidates = lambda selected, source_id, site, config, downloader, scheduler, remaining, metadata: downloaded.extend(selected) or 1

            status, error = worker._process_input(
                "https://www.xiaohongshu.com/user/profile/abc",
                JobConfig(name="xhs", target_count=3, browser_session_mode="persistent_chrome"),
                downloader=object(), scheduler=object(), remaining=3,
            )

            self.assertEqual((status, error), ("completed", ""))
            self.assertEqual(len(downloaded), 1)
            self.assertEqual(session.call[1], 6)
            source = catalog.connection.execute("SELECT site, title FROM sources").fetchone()
            self.assertEqual((source["site"], source["title"]), ("xiaohongshu", "设计账号 - 小红书"))


if __name__ == "__main__":
    unittest.main()
