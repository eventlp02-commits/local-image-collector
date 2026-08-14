import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.catalog import Catalog


class CatalogTests(unittest.TestCase):
    def test_catalog_deduplicates_bytes_but_keeps_multiple_sources(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            asset_id, created = db.upsert_asset(
                sha256="same", local_path="a.jpg", mime_type="image/jpeg",
                width=100, height=200, file_size=4
            )
            same_id, created_again = db.upsert_asset(
                sha256="same", local_path="b.jpg", mime_type="image/jpeg",
                width=100, height=200, file_size=4
            )
            self.assertEqual((asset_id, created), (same_id, True))
            self.assertFalse(created_again)

    def test_catalog_can_pause_and_resume_job(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 2})
            db.set_job_status(job_id, "paused")
            self.assertEqual(db.get_job(job_id)["status"], "paused")
            db.set_job_status(job_id, "running")
            self.assertEqual(db.get_job(job_id)["status"], "running")

    def test_report_includes_per_site_speed_volume_and_failure_breakdown(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 2})
            db.set_job_status(job_id, "running")
            db.add_event("info", "discovered", "found", job_id, site="pinterest", payload={"count": 3})
            db.add_event("info", "downloaded", "saved", job_id, site="pinterest", payload={"bytes": 2048})
            db.add_event("info", "duplicate", "same hash", job_id, site="pinterest", payload={"bytes": 1024})
            db.add_event("error", "blocked_access", "captcha", job_id, site="xhs", payload={"status": 403})

            report = db.report(job_id)

            self.assertEqual(report["sites"]["pinterest"]["discovered"], 3)
            self.assertEqual(report["sites"]["pinterest"]["downloaded"], 1)
            self.assertEqual(report["sites"]["pinterest"]["duplicates"], 1)
            self.assertEqual(report["sites"]["pinterest"]["bytes"], 3072)
            self.assertEqual(report["sites"]["xhs"]["failed"], 1)
            self.assertIn("blocked_access", report["sites"]["xhs"]["failure_reasons"])
            self.assertIn("images_per_minute", report["sites"]["pinterest"])
            self.assertIn("megabytes_per_minute", report["sites"]["pinterest"])
            self.assertIn("success_rate", report["sites"]["pinterest"])
            self.assertIn("valid_image_rate", report["sites"]["pinterest"])
            self.assertIn("average_response_ms", report["sites"]["pinterest"])

    def test_input_state_is_persisted_for_resume(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 1}, ["https://one.test", "https://two.test"])
            first = db.pending_inputs(job_id)[0]
            db.set_input_status(first["id"], "completed")
            remaining = db.pending_inputs(job_id)
            self.assertEqual([row["input_value"] for row in remaining], ["https://two.test"])

    def test_asset_search_filters_category_and_tag(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            asset_id, _ = db.upsert_asset("abc", "/tmp/a.jpg", "image/jpeg", 1200, 800, 10)
            category_id = db.add_category("信息图/高密度")
            tag_id = db.add_tag("中文")
            db.assign_category(asset_id, category_id)
            db.assign_tag(asset_id, tag_id)
            rows = db.search_assets(category="信息图/高密度", tag="中文", min_width=1000)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["sha256"], "abc")

    def test_job_status_includes_input_progress(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 1}, ["https://one.test", "https://two.test"])
            first = db.pending_inputs(job_id)[0]
            db.set_input_status(first["id"], "completed")
            status = db.job_progress(job_id)
            self.assertEqual(status, {"total": 2, "queued": 1, "completed": 1, "failed": 0, "blocked": 0})

    def test_detailed_progress_is_derived_from_events_and_target(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 10}, ["https://one.test"])
            db.set_job_status(job_id, "running")
            db.add_event("info", "page_queued", "queued", job_id, site="one.test")
            db.add_event("info", "page_scanned", "scanned", job_id, site="one.test")
            db.add_event("info", "discovered", "found", job_id, site="one.test", payload={"count": 8})
            db.add_event("info", "filtered", "filtered", job_id, site="one.test", payload={"count": 2})
            db.add_event("info", "downloaded", "saved", job_id, site="one.test", payload={"bytes": 1000})
            progress = db.job_detail(job_id)["progress"]
            self.assertEqual(progress["phase"], "downloading")
            self.assertEqual(progress["pages_scanned"], 1)
            self.assertEqual(progress["pages_queued"], 1)
            self.assertEqual(progress["discovered"], 8)
            self.assertEqual(progress["filtered"], 2)
            self.assertEqual(progress["downloaded"], 1)
            self.assertEqual(progress["percent"], 10.0)
            self.assertIn("images_per_minute", progress)
            self.assertIn("eta_seconds", progress)

    def test_detailed_progress_exposes_blocking_reason(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("blocked", {"target_count": 1}, ["https://one.test"])
            db.add_event("error", "blocked_access", "login required", job_id, site="one.test")
            detail = db.job_detail(job_id)
            self.assertEqual(detail["progress"]["phase"], "blocked")
            self.assertEqual(detail["progress"]["blocking_reason"], "login required")

    def test_detailed_progress_exposes_current_keyword_and_rotation(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("diverse", {"target_count": 400, "diversity_enabled": True, "keyword_rotation_size": 150})
            db.add_event("info", "keyword_started", "keyword", job_id, site="pinterest", payload={"keyword": "海报", "keyword_index": 2})
            detail = db.job_detail(job_id)
            self.assertEqual(detail["progress"]["current_keyword"], "海报")
            self.assertEqual(detail["progress"]["keyword_index"], 2)
            self.assertEqual(detail["progress"]["keyword_rotation_size"], 150)

    def test_detailed_progress_exposes_checkpoint_and_throttle_state(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("adaptive", {"target_count": 2, "crawl_profile": "balanced", "robots_txt_obey": True}, ["https://one.test"])
            input_row = db.pending_inputs(job_id)[0]
            db.ensure_crawl_seed(job_id, input_row["id"], input_row["input_value"])
            db.add_crawl_page(job_id, input_row["id"], "https://one.test/two", 1, 4)
            page = db.next_crawl_page(input_row["id"])
            db.set_crawl_page_status(page["id"], "completed")
            db.add_event("info", "request", "page", job_id, site="one.test", payload={"throttle_delay": 1.5})
            progress = db.job_detail(job_id)["progress"]
            self.assertEqual(progress["checkpoint_pages"], {"queued": 1, "running": 0, "completed": 1, "failed": 0})
            self.assertEqual(progress["current_throttle_delay"], 1.5)
            self.assertTrue(progress["robots_txt_obey"])

    def test_job_input_keeps_keyword_category_and_tags(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = db.create_job("job", {"target_count": 1}, [{"url": "https://x.test", "keyword": "中文", "category": "海报", "tags": ["双语"]}])
            row = db.pending_inputs(job_id)[0]
            self.assertEqual(row["input_value"], "https://x.test")
            self.assertEqual(json.loads(row["metadata_json"]), {"keyword": "中文", "category": "海报", "tags": ["双语"]})

    def test_export_rows_include_source_urls_categories_and_tags(self):
        with TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp) / "catalog.sqlite3")
            asset_id, _ = db.upsert_asset("abc", "/tmp/a.jpg", "image/jpeg", 1200, 800, 10)
            source_id = db.upsert_source({"site": "example.test", "source_url": "https://example.test/page"})
            db.link_asset_source(asset_id, source_id, "https://example.test/a.jpg")
            db.bulk_assign([asset_id], "海报", ["中文", "高清"])
            row = db.export_rows()[0]
            self.assertEqual(row["source_urls"], "https://example.test/page")
            self.assertEqual(row["category"], "海报")
            self.assertEqual(row["tags"], "中文|高清")

    def test_dataset_statistics_groups_assets_and_reports_missing_files(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = Catalog(root / "catalog.sqlite3")
            present = root / "present.jpg"
            present.write_bytes(b"image")
            first, _ = catalog.upsert_asset("stats-a", str(present), "image/jpeg", 1800, 1200, 100)
            second, _ = catalog.upsert_asset("stats-b", str(root / "missing.png"), "image/png", 500, 500, 20)
            catalog.assign_category(first, catalog.add_category("海报"))
            catalog.assign_tag(first, catalog.add_tag("中文"))
            source_id = catalog.upsert_source({"site": "pinterest", "source_url": "https://pinterest.example/a"})
            catalog.link_asset_source(first, source_id, "https://cdn.example/a.jpg")

            stats = catalog.dataset_statistics()

            self.assertEqual(stats["assets"]["total"], 2)
            self.assertEqual(stats["assets"]["verified"], 1)
            self.assertEqual(stats["assets"]["missing"], 1)
            self.assertEqual(stats["assets"]["bytes"], 120)
            self.assertEqual(stats["distribution"]["categories"][0], {"name": "海报", "count": 1})
            self.assertEqual(stats["distribution"]["sites"][0], {"name": "pinterest", "count": 1})


if __name__ == "__main__":
    unittest.main()
