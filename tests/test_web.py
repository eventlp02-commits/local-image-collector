import json
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.catalog import Catalog
from image_collector.web import WebApplication


class WebTests(unittest.TestCase):
    def test_api_lists_jobs_assets_reviews_and_sites(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("demo", {"target_count": 1}, ["https://example.test"])
            asset_id, _ = catalog.upsert_asset("abc", "/tmp/a.jpg", "image/jpeg", 1200, 800, 10)
            catalog.enqueue_review(asset_id, "low_resolution")
            app = WebApplication(catalog)
            self.assertEqual(json.loads(app.api_get("/api/jobs")[2])[0]["id"], job_id)
            self.assertEqual(json.loads(app.api_get("/api/assets")[2])[0]["id"], asset_id)
            self.assertEqual(json.loads(app.api_get("/api/reviews")[2])[0]["reason"], "low_resolution")
            self.assertEqual(json.loads(app.api_get("/api/sites")[2]), {})

    def test_api_exposes_dataset_statistics(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            catalog.upsert_asset("stats", "/tmp/missing.jpg", "image/jpeg", 1200, 800, 10)
            app = WebApplication(catalog)

            status, _, body = app.api_get("/api/statistics")

            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["assets"]["total"], 1)

    def test_api_exposes_job_detail_and_recent_events(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            job_id = catalog.create_job("demo", {"target_count": 2}, ["https://example.test"])
            catalog.add_event("info", "page_scanned", "page", job_id, site="example.test")
            app = WebApplication(catalog)
            detail = json.loads(app.api_get(f"/api/jobs/{job_id}")[2])
            events = json.loads(app.api_get(f"/api/jobs/{job_id}/events")[2])
            self.assertEqual(detail["id"], job_id)
            self.assertEqual(detail["progress"]["pages_scanned"], 1)
            self.assertEqual(events[0]["event_type"], "page_scanned")

    def test_bulk_assign_api_updates_assets(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            asset_id, _ = catalog.upsert_asset("abc", "/tmp/a.jpg", "image/jpeg", 1200, 800, 10)
            app = WebApplication(catalog)
            status, _, body = app.api_post("/api/assets/bulk-assign", {"asset_ids": [asset_id], "category": "海报", "tags": ["中文"]})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["updated"], 1)
            self.assertEqual(catalog.search_assets(category="海报", tag="中文")[0]["id"], asset_id)

    def test_job_creation_compiles_requirements_and_site_presets(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            app = WebApplication(catalog)
            payload = {
                "name": "通用信息图",
                "requirement": "中文高密度信息图，竖版，至少 1200x1800",
                "sites": ["pinterest"],
                "urls": ["https://design.example/gallery"],
                "target_count": 20,
                "browser_fallback": True,
                "max_pages": 30,
            }
            with patch("image_collector.cli._launch_worker"):
                status, _, body = app.api_post("/api/jobs", payload)
            self.assertEqual(status, 200)
            job_id = json.loads(body)["job_id"]
            detail = catalog.job_detail(job_id)
            self.assertEqual(detail["config"]["image_type"], "infographic")
            self.assertEqual(detail["config"]["orientation"], "portrait")
            self.assertEqual(detail["config"]["min_width"], 1200)
            self.assertEqual(detail["config"]["max_pages"], 30)
            inputs = [row["input_value"] for row in catalog.pending_inputs(job_id)]
            self.assertTrue(any("pinterest.com/search/pins" in item for item in inputs))
            self.assertIn("https://design.example/gallery", inputs)

    def test_style_profile_changes_site_search_inputs(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            app = WebApplication(catalog)
            with patch("image_collector.cli._launch_worker"):
                status, _, body = app.api_post("/api/jobs", {
                    "name": "营销海报", "sites": ["pinterest", "huaban"], "style_profile": "marketing-poster",
                    "diversity_enabled": True, "target_count": 300,
                })
            self.assertEqual(status, 200)
            detail = catalog.job_detail(json.loads(body)["job_id"])
            self.assertEqual(detail["config"]["style_profile"], "marketing-poster")
            keywords = [json.loads(row["metadata_json"])["keyword"] for row in catalog.pending_inputs(detail["id"])]
            self.assertIn("marketing campaign poster", keywords)
            self.assertIn("营销海报设计", keywords)

    def test_site_presets_and_static_ui_expose_universal_controls(self):
        with TemporaryDirectory() as tmp:
            app = WebApplication(Catalog(Path(tmp) / "catalog.sqlite3"))
            presets = json.loads(app.api_get("/api/site-presets")[2])
            preset_ids = {item["id"] for item in presets}
            self.assertIn("pinterest", preset_ids)
            self.assertIn("zcool", preset_ids)
            self.assertIn("illustration-age", preset_ids)
            self.assertIn("behance-illustration", preset_ids)
            self.assertGreaterEqual(len(presets), 22)
            protected = {item["id"]: item["access_note"] for item in presets}
            self.assertIn("防爬", protected["typographic-posters"])
            html = app.static("/")[2].decode("utf-8")
            for control in ("job-requirement", "job-sites", "job-image-type", "job-max-pages",
                            "job-browser-fallback", "job-diversity", "job-max-workers",
                            "job-crawl-profile", "job-robots", "progress-bar", "eta"):
                self.assertIn(control, html)
            self.assertIn("质量待确认", html)
            self.assertIn("不会自动删除", html)
            self.assertIn('data-view="statistics"', html)
            self.assertIn("job-style-profile", html)
            self.assertIn("loadStatistics", app.static("/app.js")[2].decode("utf-8"))

    def test_diversity_job_uses_broad_keywords_and_150_image_rotation(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            app = WebApplication(catalog)
            payload = {
                "name": "多样信息图",
                "requirement": "红色金融行业年度报告柱状图，必须有五个人物",
                "image_type": "infographic",
                "sites": ["pinterest"],
                "target_count": 400,
                "diversity_enabled": True,
                "max_workers": 12,
            }
            with patch("image_collector.cli._launch_worker"):
                status, _, body = app.api_post("/api/jobs", payload)
            self.assertEqual(status, 200)
            job_id = json.loads(body)["job_id"]
            detail = catalog.job_detail(job_id)
            self.assertEqual(detail["config"]["keyword_rotation_size"], 150)
            self.assertEqual(detail["config"]["max_workers"], 12)
            rows = catalog.pending_inputs(job_id)
            keywords = [json.loads(row["metadata_json"])["keyword"] for row in rows]
            self.assertEqual(keywords[:3], ["信息图", "海报", "营销海报"])
            self.assertNotIn(payload["requirement"], keywords)

    def test_job_creation_persists_adaptive_fetch_settings(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            app = WebApplication(catalog)
            with patch("image_collector.cli._launch_worker"):
                _, _, body = app.api_post("/api/jobs", {
                    "name": "adaptive",
                    "urls": ["https://example.test/gallery"],
                    "crawl_profile": "polite",
                    "robots_txt_obey": True,
                })
            detail = catalog.job_detail(json.loads(body)["job_id"])
            self.assertEqual(detail["config"]["crawl_profile"], "polite")
            self.assertTrue(detail["config"]["robots_txt_obey"])

    def test_browser_session_api_and_job_mode(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            browser_session = unittest.mock.Mock()
            browser_session.status.return_value = {"status": "ready", "connected": True}
            browser_session.start.return_value = {"status": "starting", "connected": False}
            app = WebApplication(catalog, browser_session=browser_session)

            self.assertEqual(json.loads(app.api_get("/api/browser-session")[2])["status"], "ready")
            status, _, body = app.api_post("/api/browser-session/start", {})
            self.assertEqual((status, json.loads(body)["status"]), (200, "starting"))

            with patch("image_collector.cli._launch_worker"):
                _, _, body = app.api_post("/api/jobs", {
                    "name": "xhs persistent",
                    "urls": ["https://www.xiaohongshu.com/user/profile/abc"],
                    "browser_session_mode": "persistent_chrome",
                })
            detail = catalog.job_detail(json.loads(body)["job_id"])
            self.assertEqual(detail["config"]["browser_session_mode"], "persistent_chrome")

    def test_static_ui_exposes_dedicated_browser_session_controls(self):
        with TemporaryDirectory() as tmp:
            app = WebApplication(Catalog(Path(tmp) / "catalog.sqlite3"))
            html = app.static("/")[2].decode("utf-8")
            javascript = app.static("/app.js")[2].decode("utf-8")
            for control in ("browser-session-status", "browser-session-start", "job-persistent-browser"):
                self.assertIn(control, html)
            self.assertIn("/api/browser-session/start", javascript)


if __name__ == "__main__":
    unittest.main()
