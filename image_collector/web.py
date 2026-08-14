from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict
from urllib.parse import parse_qs, urlparse

from image_collector.catalog import Catalog
from image_collector.browser_session import BrowserSessionUnavailable, PersistentChromeSession
from image_collector.inputs import broad_search_terms, keyword_to_url
from image_collector.models import JobConfig
from image_collector.policy import compile_policy
from image_collector.site_presets import SITE_PRESETS, get_site_preset
from image_collector.style_library import style_profile_options


STATIC_DIR = Path(__file__).with_name("static")
class WebApplication:
    def __init__(self, catalog: Catalog, browser_session=None):
        self.catalog = catalog
        self.browser_session = browser_session or PersistentChromeSession()
        self._lock = threading.RLock()

    def api_get(self, target: str):
        with self._lock:
            return self._api_get(target)

    def _api_get(self, target: str):
        parsed = urlparse(target)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/jobs":
            rows = [self.catalog.job_detail(row["id"]) for row in self.catalog.connection.execute("SELECT id FROM jobs ORDER BY id DESC").fetchall()]
            return self._json(rows)
        if parsed.path.startswith("/api/jobs/"):
            parts = parsed.path.strip("/").split("/")
            if len(parts) == 4 and parts[3] == "events":
                return self._json(self.catalog.recent_events(int(parts[2]), int(query.get("limit", [100])[0])))
            if len(parts) == 3:
                detail = self.catalog.job_detail(int(parts[2]))
                return self._json(detail) if detail else (404, {"Content-Type": "application/json"}, b'{"error":"not found"}')
        if parsed.path == "/api/assets":
            rows = self.catalog.search_assets(
                category=query.get("category", [""])[0], tag=query.get("tag", [""])[0], site=query.get("site", [""])[0],
                min_width=int(query.get("min_width", [0])[0]), min_height=int(query.get("min_height", [0])[0]),
            )[:500]
            return self._json(rows)
        if parsed.path == "/api/reviews":
            return self._json(self.catalog.list_reviews(query.get("status", ["pending"])[0]))
        if parsed.path == "/api/sites":
            return self._json(self.catalog.site_report())
        if parsed.path == "/api/statistics":
            return self._json(self.catalog.dataset_statistics())
        if parsed.path == "/api/site-presets":
            return self._json(SITE_PRESETS)
        if parsed.path == "/api/style-profiles":
            return self._json(style_profile_options())
        if parsed.path == "/api/browser-session":
            return self._json(self.browser_session.status())
        if parsed.path.startswith("/api/assets/") and parsed.path.endswith("/file"):
            asset_id = int(parsed.path.split("/")[3])
            row = self.catalog.connection.execute("SELECT local_path, mime_type FROM assets WHERE id = ?", (asset_id,)).fetchone()
            if not row or not Path(row["local_path"]).is_file():
                return 404, {"Content-Type": "text/plain"}, b"Not found"
            return 200, {"Content-Type": row["mime_type"], "Cache-Control": "private, max-age=3600"}, Path(row["local_path"]).read_bytes()
        return 404, {"Content-Type": "application/json"}, b'{"error":"not found"}'

    def api_post(self, target: str, payload: Dict[str, object]):
        with self._lock:
            return self._api_post(target, payload)

    def _api_post(self, target: str, payload: Dict[str, object]):
        if target == "/api/browser-session/start":
            try:
                return self._json(self.browser_session.start(str(payload.get("url", "https://www.xiaohongshu.com/explore"))))
            except (BrowserSessionUnavailable, ValueError) as exc:
                return 400, {"Content-Type": "application/json; charset=utf-8"}, json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
        if target == "/api/assets/bulk-assign":
            updated = self.catalog.bulk_assign(payload.get("asset_ids", []), str(payload.get("category", "")), payload.get("tags", []))
            return self._json({"updated": updated})
        if target.startswith("/api/assets/") and target.endswith("/edit"):
            asset_id = int(target.split("/")[3])
            self.catalog.edit_asset(asset_id, str(payload.get("category", "")), payload.get("tags"), str(payload.get("quality_status", "")))
            return self._json({"asset_id": asset_id, "updated": True})
        if target == "/api/tags/merge":
            self.catalog.merge_tag(str(payload.get("old", "")), str(payload.get("new", "")))
            return self._json({"merged": True})
        if target == "/api/tags/delete":
            self.catalog.delete_tag(str(payload.get("name", "")))
            return self._json({"deleted": True})
        if target == "/api/rules":
            rule_id = self.catalog.add_rule(str(payload["name"]), dict(payload["rule"]))
            return self._json({"id": rule_id})
        if target.startswith("/api/rules/"):
            rule_id = int(target.strip("/").split("/")[2])
            enabled = bool(payload.get("enabled", True))
            self.catalog.set_rule_enabled(rule_id, enabled)
            return self._json({"id": rule_id, "enabled": enabled})
        if target == "/api/jobs":
            urls = [str(item).strip() for item in payload.get("urls", []) if str(item).strip()]
            requirement = str(payload.get("requirement", "")).strip()
            explicit = {}
            for key in ("image_type", "include_terms", "exclude_terms", "formats", "orientation", "text_density",
                        "languages", "min_width", "min_height", "max_pages", "max_depth", "same_domain_only",
                        "browser_fallback", "style_profile"):
                if key in payload and payload[key] not in (None, "", []):
                    explicit[key] = payload[key]
            policy = compile_policy(requirement, explicit)
            diversity_enabled = bool(payload.get("diversity_enabled", False))
            planned_inputs = list(urls)
            for raw_site in payload.get("sites", []):
                site = str(raw_site)
                preset = get_site_preset(site)
                if not preset:
                    continue
                if preset["supports_keyword"]:
                    search_terms = broad_search_terms(policy.image_type, policy.languages, requirement, policy.style_profile, site)
                    terms = search_terms if diversity_enabled else search_terms[:1]
                    planned_inputs.extend({"url": keyword_to_url(site, term), "keyword": term, "theme": policy.image_type} for term in terms)
                else:
                    planned_inputs.append(preset["url"])
            if not planned_inputs:
                return 400, {"Content-Type": "application/json"}, b'{"error":"a custom URL or site search is required"}'
            config = JobConfig(
                name=str(payload.get("name", "Web task")), target_count=int(payload.get("target_count", 100)),
                output_dir=str(payload.get("output_dir", "outputs/image_collector/assets")),
                category=str(payload.get("category", "")), tags=[str(item) for item in payload.get("tags", [])],
                credential_ref=str(payload.get("credential_ref", "")),
                max_workers=int(payload.get("max_workers", 8)),
                diversity_enabled=diversity_enabled,
                keyword_rotation_size=150,
                crawl_profile=str(payload.get("crawl_profile", "balanced")),
                robots_txt_obey=bool(payload.get("robots_txt_obey", False)),
                browser_session_mode=str(payload.get("browser_session_mode", "none")),
                **policy.to_config(),
            )
            job_id = self.catalog.create_job(config.name, config.__dict__, planned_inputs)
            from image_collector.cli import _launch_worker
            _launch_worker(str(self.catalog.path), job_id, config.output_dir)
            return self._json({"job_id": job_id, "status": "running"})
        if target.startswith("/api/reviews/") and target.endswith("/resolve"):
            review_id = int(target.split("/")[3])
            self.catalog.resolve_review(review_id)
            return self._json({"review_id": review_id, "status": "resolved"})
        if target.startswith("/api/reviews/") and target.endswith("/ignore"):
            review_id = int(target.split("/")[3])
            self.catalog.resolve_review(review_id, "ignored")
            return self._json({"review_id": review_id, "status": "ignored"})
        if target.startswith("/api/jobs/"):
            parts = target.strip("/").split("/")
            if len(parts) == 4 and parts[3] in {"pause", "resume", "cancel"}:
                status = "paused" if parts[3] == "pause" else "cancelled" if parts[3] == "cancel" else "running"
                self.catalog.set_job_status(int(parts[2]), status)
                if parts[3] == "resume":
                    from image_collector.cli import _launch_worker
                    _launch_worker(str(self.catalog.path), int(parts[2]), "outputs/image_collector/assets")
                return self._json({"job_id": int(parts[2]), "status": status})
        return 404, {"Content-Type": "application/json"}, b'{"error":"not found"}'

    def static(self, target: str):
        name = "index.html" if target in {"/", "/index.html"} else target.lstrip("/")
        path = (STATIC_DIR / name).resolve()
        if STATIC_DIR.resolve() not in path.parents or not path.is_file():
            return 404, {"Content-Type": "text/plain"}, b"Not found"
        return 200, {"Content-Type": mimetypes.guess_type(path.name)[0] or "application/octet-stream"}, path.read_bytes()

    @staticmethod
    def _json(value):
        return 200, {"Content-Type": "application/json; charset=utf-8"}, json.dumps(value, ensure_ascii=False).encode("utf-8")


def serve(catalog: Catalog, host: str = "127.0.0.1", port: int = 8765) -> None:
    app = WebApplication(catalog)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            response = app.api_get(self.path) if self.path.startswith("/api/") else app.static(self.path)
            self._send(response)

        def do_POST(self):
            length = min(int(self.headers.get("Content-Length", "0")), 1024 * 1024)
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self._send((400, {"Content-Type": "application/json"}, b'{"error":"invalid json"}'))
                return
            self._send(app.api_post(urlparse(self.path).path, payload))

        def _send(self, response):
            status, headers, body = response
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer((host, port), Handler)
    try:
        server.serve_forever()
    finally:
        server.server_close()
