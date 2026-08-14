from __future__ import annotations

import os
import time
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from image_collector.adapters.generic import GenericHtmlAdapter
from image_collector.adapters.huaban import HuabanAdapter
from image_collector.adapters.pinterest import PinterestAdapter
from image_collector.adapters.xiaohongshu import XiaohongshuAdapter
from image_collector.browser_session import BrowserLoginRequired, BrowserSessionUnavailable, PersistentChromeSession
from image_collector.catalog import Catalog
from image_collector.credentials import CredentialStore
from image_collector.crawler import PersistentCrawlFrontier
from image_collector.downloader import BandwidthLimiter, ImageDownloader, meets_minimum_resolution
from image_collector.errors import BlockedAccess
from image_collector.filters import CandidateFilter
from image_collector.fetcher import PageFetcher
from image_collector.models import ImageCandidate, JobConfig
from image_collector.ocr import OcrEngine, classify_text_density, detect_languages
from image_collector.quality import classify_quality, inspect_image
from image_collector.rules import RuleEngine
from image_collector.scheduler import ResourceScheduler
from image_collector.policy import CollectionPolicy
from image_collector.renderer import BrowserRenderer, RendererUnavailable, should_render
from image_collector.url_safety import UnsafeUrl, build_safe_opener, validate_public_url


@dataclass
class ErrorClassification:
    kind: str
    retryable: bool
    message: str


def classify_error(status: int | None, message: str) -> ErrorClassification:
    text = message.lower()
    if status in {401, 403, 429} or any(signal in text for signal in ("captcha", "验证码", "access denied", "login")):
        return ErrorClassification("blocked_access", False, message)
    if status is not None and status >= 500:
        return ErrorClassification("server_error", True, message)
    if isinstance(status, int) and 400 <= status < 500:
        return ErrorClassification("client_error", False, message)
    return ErrorClassification("network_error", True, message)


def keyword_input_budget(config: JobConfig, remaining: int, input_metadata=None, already_downloaded: int = 0) -> int:
    metadata = input_metadata or {}
    if not config.diversity_enabled or not metadata.get("keyword"):
        return max(0, remaining)
    return max(0, min(remaining, config.keyword_rotation_size - already_downloaded))


class Worker:
    def __init__(self, catalog: Catalog, job_id: int, url_validator=validate_public_url, renderer=None, browser_session=None):
        self.catalog = catalog
        self.job_id = job_id
        self._stop = False
        self.url_validator = url_validator
        self.opener = build_safe_opener(url_validator)
        self.renderer = renderer or BrowserRenderer()
        self.browser_session = browser_session or PersistentChromeSession()
        self.adapters = [XiaohongshuAdapter(), PinterestAdapter(), HuabanAdapter(), GenericHtmlAdapter()]
        self.ocr = OcrEngine()
        rules = [{"name": "high-resolution", "when": {"min_width": 1600, "min_height": 1000}, "tags": ["高清"]}]
        rules.extend({"name": row["name"], **json.loads(row["rule_json"])} for row in self.catalog.list_rules() if row["enabled"])
        self.rules = RuleEngine(rules)

    def stop(self) -> None:
        self._stop = True

    def run(self) -> dict:
        job = self.catalog.get_job(self.job_id)
        if not job:
            raise ValueError(f"unknown job: {self.job_id}")
        if job["status"] == "cancelled":
            return self.catalog.report(self.job_id)
        config_data = json.loads(job["config_json"])
        config_data["name"] = job["name"]
        config = JobConfig(**config_data)
        if config.credential_ref:
            config.cookies = CredentialStore().get(config.credential_ref)
        self.catalog.set_job_status(self.job_id, "running")
        output_dir = Path(config.output_dir)
        downloader = ImageDownloader(output_dir, max_retries=config.max_retries, cookies=config.cookies,
                                     limiter=BandwidthLimiter(config.bandwidth_limit_bps), url_validator=self.url_validator)
        scheduler = ResourceScheduler(config.max_workers)
        fetcher = PageFetcher(
            cookies=config.cookies, profile=config.crawl_profile, robots_txt_obey=config.robots_txt_obey,
            opener=self.opener, url_validator=self.url_validator,
        )
        downloaded = self.catalog.downloaded_count(self.job_id)
        inputs = self.catalog.pending_inputs(self.job_id)
        try:
            for input_row in inputs:
                current_status = self.catalog.get_job(self.job_id)["status"]
                if self._stop or current_status in {"paused", "cancelled"}:
                    break
                if downloaded >= config.target_count:
                    break
                self.catalog.set_input_status(input_row["id"], "running")
                input_metadata = json.loads(input_row["metadata_json"] or "{}")
                keyword = str(input_metadata.get("keyword", ""))
                already_downloaded = self.catalog.downloaded_count(self.job_id, keyword=keyword) if keyword else 0
                input_budget = keyword_input_budget(config, config.target_count - downloaded, input_metadata, already_downloaded)
                if keyword:
                    self.catalog.add_event(
                        "info", "keyword_started", f"searching broad keyword: {keyword}", self.job_id,
                        payload={"keyword": keyword, "keyword_index": self.catalog.completed_keyword_count(self.job_id) + 1,
                                 "already_downloaded": already_downloaded, "rotation_size": config.keyword_rotation_size},
                    )
                if input_budget:
                    input_status, input_error = self._process_input(
                        input_row["input_value"], config, downloader, scheduler, input_budget,
                        input_metadata, input_id=input_row["id"], fetcher=fetcher,
                    )
                else:
                    input_status, input_error = "completed", ""
                self.catalog.set_input_status(input_row["id"], input_status, input_error)
                downloaded = self.catalog.downloaded_count(self.job_id)
            current_status = self.catalog.get_job(self.job_id)["status"]
            if current_status == "cancelled":
                status = "cancelled"
            else:
                status = "paused" if self._stop or current_status == "paused" else ("completed" if downloaded >= config.target_count else "partial")
            self.catalog.set_job_status(self.job_id, status)
        except Exception as exc:
            self.catalog.add_event("error", "job_failed", str(exc), self.job_id)
            self.catalog.set_job_status(self.job_id, "failed")
        return self.catalog.report(self.job_id)

    def _process_input(self, url: str, config: JobConfig, downloader: ImageDownloader, scheduler: ResourceScheduler,
                       remaining: int, input_metadata=None, input_id: int = 0, fetcher=None) -> tuple[str, str]:
        adapter = next((item for item in self.adapters if item.can_handle(url)), None)
        if adapter is None:
            self.catalog.add_event("error", "input_failed", "no adapter", self.job_id, payload={"url": url})
            return "failed", "no adapter"
        policy = CollectionPolicy(
            requirement=config.requirement, image_type=config.image_type, include_terms=config.include_terms,
            exclude_terms=config.exclude_terms, formats=config.formats, orientation=config.orientation,
            text_density=config.text_density, languages=config.languages, min_width=config.min_width,
            min_height=config.min_height, max_pages=config.max_pages, max_depth=config.max_depth,
            same_domain_only=config.same_domain_only, browser_fallback=config.browser_fallback,
        )
        image_filter = CandidateFilter(policy)
        if adapter.name == "xiaohongshu" and config.browser_session_mode == "persistent_chrome":
            return self._process_persistent_browser_input(
                url, config, downloader, scheduler, remaining, image_filter, input_metadata
            )
        if not input_id:
            row = self.catalog.connection.execute(
                "SELECT id FROM job_inputs WHERE job_id = ? AND input_value = ?", (self.job_id, url)
            ).fetchone()
            input_id = int(row["id"]) if row else 0
        frontier = PersistentCrawlFrontier(
            self.catalog, self.job_id, input_id, url, config.max_pages, config.max_depth, config.same_domain_only
        )
        fetcher = fetcher or PageFetcher(
            cookies=config.cookies, profile=config.crawl_profile, robots_txt_obey=config.robots_txt_obey,
            opener=self.opener, url_validator=self.url_validator,
        )
        self.catalog.add_event("info", "page_queued", "seed page queued", self.job_id, site=adapter.name, payload={"url": url, "depth": 0})
        saved_for_input = 0
        current_page_id = 0
        try:
            while frontier.queued and saved_for_input < remaining:
                current_status = self.catalog.get_job(self.job_id)["status"]
                if self._stop or current_status in {"paused", "cancelled"}:
                    return "running", ""
                page_url, depth, current_page_id = frontier.pop()
                fetched = fetcher.fetch(page_url)
                current_status = self.catalog.get_job(self.job_id)["status"]
                if self._stop or current_status in {"paused", "cancelled"}:
                    self._restore_interrupted_page(input_id, current_page_id)
                    return "running", ""
                final_url = fetched.url
                direct_image = fetched.content_type.startswith("image/")
                html = "" if direct_image else fetched.body.decode("utf-8", errors="replace")
                source = GenericHtmlAdapter().discover(final_url, html) if direct_image else adapter.discover(final_url, html)
                if direct_image and (input_metadata or {}).get("source_url"):
                    source.source_url = str(input_metadata["source_url"])
                    source.canonical_url = source.source_url
                    source.site = "pinterest.com" if "pinterest." in source.source_url else source.site
                site = source.site or adapter.name
                self.catalog.add_event(
                    "info", "request", "page fetched", self.job_id, site=site,
                    payload={"url": final_url, "response_ms": fetched.response_ms, "status": fetched.status,
                             "throttle_delay": fetched.delay_seconds, "crawl_profile": config.crawl_profile},
                )
                candidates = [ImageCandidate(final_url, source_url=final_url, metadata={"source": "direct-image"})] if direct_image else list(adapter.parse(final_url, html))
                if not direct_image and should_render(config.browser_fallback, len(candidates)):
                    try:
                        rendered = self.renderer.render(final_url, cookies=config.cookies)
                        candidates = list(adapter.parse(final_url, rendered))
                        html = rendered
                        self.catalog.add_event("info", "page_rendered", "page rendered in browser", self.job_id, site=site, payload={"url": final_url})
                    except RendererUnavailable as exc:
                        self.catalog.add_event("warning", "renderer_unavailable", str(exc), self.job_id, site=site, payload={"url": final_url})
                self.catalog.add_event("info", "page_scanned", "page scanned", self.job_id, site=site, payload={"url": final_url, "depth": depth})
                if not direct_image:
                    generic = GenericHtmlAdapter()
                    for link in generic.links(final_url, html):
                        if frontier.add(link, depth + 1):
                            self.catalog.add_event("info", "page_queued", "page queued", self.job_id, site=site, payload={"url": link, "depth": depth + 1})
                self.catalog.add_event("info", "discovered", f"discovered {len(candidates)} image candidates", self.job_id, site=site, payload={"url": final_url, "count": len(candidates)})
                source.raw_metadata.update(input_metadata or {})
                source.raw_metadata["requirement"] = config.requirement
                source_id = self.catalog.upsert_source({"site": source.site, "source_url": source.source_url, "canonical_url": source.canonical_url, "title": source.title, "description": source.description, "author": source.author, "published_at": source.published_at, "raw_metadata": source.raw_metadata})
                selected = []
                reason_counts = {}
                for candidate in candidates:
                    decision = image_filter.check(candidate)
                    if decision.accepted:
                        if decision.uncertain:
                            candidate.metadata["filter_status"] = "uncertain"
                        selected.append(candidate)
                    else:
                        reason_counts[decision.reason] = reason_counts.get(decision.reason, 0) + 1
                filtered_count = len(candidates) - len(selected)
                if filtered_count:
                    self.catalog.add_event("info", "filtered", f"filtered {filtered_count} candidates", self.job_id, site=site,
                                           payload={"url": final_url, "count": filtered_count, "reasons": reason_counts})
                selected.sort(key=lambda item: item.area, reverse=True)
                saved_for_input += self._download_candidates(selected, source_id, site, config, downloader, scheduler,
                                                             remaining - saved_for_input, input_metadata)
                frontier.complete(current_page_id)
                current_page_id = 0
            return "completed", ""
        except UnsafeUrl as exc:
            if current_page_id:
                frontier.fail(current_page_id, str(exc))
            self.catalog.add_event("error", "unsafe_url", str(exc), self.job_id, site=adapter.name, payload={"url": url})
            return "failed", str(exc)
        except BlockedAccess as exc:
            if current_page_id:
                frontier.fail(current_page_id, str(exc))
            self.catalog.add_event("error", "blocked_access", str(exc), self.job_id, site=adapter.name, payload={"url": url})
            return "blocked", str(exc)
        except HTTPError as exc:
            if current_page_id:
                if exc.code in {429, 500, 502, 503, 504}:
                    self.catalog.set_crawl_page_status(current_page_id, "queued", str(exc))
                else:
                    frontier.fail(current_page_id, str(exc))
            classification = classify_error(exc.code, str(exc))
            self.catalog.add_event("error", classification.kind, str(exc), self.job_id, site=adapter.name, payload={"url": url, "status": exc.code})
            return ("blocked" if classification.kind == "blocked_access" else "retry" if classification.retryable else "failed"), str(exc)
        except (URLError, TimeoutError, UnicodeError) as exc:
            if current_page_id:
                self.catalog.set_crawl_page_status(current_page_id, "queued", str(exc))
            classification = classify_error(None, str(exc))
            self.catalog.add_event("error", classification.kind, str(exc), self.job_id, site=adapter.name, payload={"url": url})
            return "retry" if classification.retryable else "failed", str(exc)

    def _process_persistent_browser_input(self, url: str, config: JobConfig, downloader: ImageDownloader,
                                          scheduler: ResourceScheduler, remaining: int, image_filter: CandidateFilter,
                                          input_metadata=None) -> tuple[str, str]:
        site = "xiaohongshu"
        try:
            self.url_validator(url)
            collection = self.browser_session.collect_profile(
                url, target_count=max(remaining * 2, remaining), max_scrolls=min(300, config.max_pages * 6)
            )
            self.catalog.add_event(
                "info", "page_scanned", "profile scanned with persistent Chrome", self.job_id, site=site,
                payload={"url": url, "mode": "persistent_chrome"},
            )
            self.catalog.add_event(
                "info", "discovered", f"discovered {len(collection.candidates)} image candidates", self.job_id,
                site=site, payload={"url": url, "count": len(collection.candidates), "mode": "persistent_chrome"},
            )
            source_id = self.catalog.upsert_source({
                "site": site,
                "source_url": url,
                "canonical_url": url,
                "title": collection.title,
                "description": "",
                "author": "",
                "published_at": "",
                "raw_metadata": {"platform": "xiaohongshu/rednote", "browser_session": "persistent_chrome", **(input_metadata or {})},
            })
            selected = []
            reasons = {}
            for candidate in collection.candidates:
                decision = image_filter.check(candidate)
                if decision.accepted:
                    selected.append(candidate)
                else:
                    reasons[decision.reason] = reasons.get(decision.reason, 0) + 1
            if len(selected) != len(collection.candidates):
                self.catalog.add_event(
                    "info", "filtered", f"filtered {len(collection.candidates) - len(selected)} candidates",
                    self.job_id, site=site, payload={"url": url, "reasons": reasons},
                )
            selected.sort(key=lambda item: item.area, reverse=True)
            self._download_candidates(
                selected, source_id, site, config, downloader, scheduler, remaining, input_metadata
            )
            return "completed", ""
        except BrowserLoginRequired as exc:
            self.catalog.add_event("error", "login_required", str(exc), self.job_id, site=site, payload={"url": url})
            return "blocked", str(exc)
        except BrowserSessionUnavailable as exc:
            self.catalog.add_event("error", "browser_session_unavailable", str(exc), self.job_id, site=site, payload={"url": url})
            return "blocked", str(exc)
        except (UnsafeUrl, ValueError) as exc:
            self.catalog.add_event("error", "unsafe_url", str(exc), self.job_id, site=site, payload={"url": url})
            return "failed", str(exc)

    def _restore_interrupted_page(self, input_id: int, page_id: int) -> None:
        self.catalog.set_crawl_page_status(page_id, "queued")

    def _download_candidates(self, selected, source_id: int, site: str, config: JobConfig,
                             downloader: ImageDownloader, scheduler: ResourceScheduler, remaining: int,
                             input_metadata=None) -> int:
            saved_for_input = 0
            next_index = 0
            with ThreadPoolExecutor(max_workers=config.max_workers, thread_name_prefix="image-download") as executor:
                while next_index < len(selected) and saved_for_input < remaining:
                    worker_count = min(scheduler.refresh(), remaining - saved_for_input, len(selected) - next_index)
                    batch = list(enumerate(selected[next_index:next_index + worker_count], start=next_index + 1))
                    next_index += len(batch)
                    futures = [executor.submit(downloader.download, candidate, site, str(source_id), index) for index, candidate in batch]
                    results = [(index, candidate, future.result()) for (index, candidate), future in zip(batch, futures)]
                    for index, candidate, result in results:
                        saved_for_input += self._save_download_result(
                            index, candidate, result, source_id, site, config, remaining - saved_for_input, input_metadata
                        )
            return saved_for_input

    def _save_download_result(self, index, candidate, result, source_id, site, config, remaining, input_metadata=None):
        if remaining <= 0:
            return 0
        keyword = str((input_metadata or {}).get("keyword", ""))
        if result.status not in {"downloaded", "duplicate"}:
            self.catalog.add_event("error", "download_failed", result.error, self.job_id, site=site, payload={"url": candidate.url, "kind": result.error_kind, "response_ms": result.response_ms, "attempts": result.attempts, "keyword": keyword})
            return 0
        self.catalog.add_event("info", "request", "image fetched", self.job_id, site=site, payload={"url": candidate.url, "response_ms": result.response_ms, "attempts": result.attempts, "keyword": keyword})
        if not meets_minimum_resolution(result.width, result.height, config.min_width, config.min_height):
            if result.local_path:
                Path(result.local_path).unlink(missing_ok=True)
            message = f"image resolution {result.width}x{result.height} is below {config.min_width}x{config.min_height}"
            self.catalog.add_event("warning", "low_resolution", message, self.job_id, site=site, payload={"url": candidate.url, "width": result.width, "height": result.height, "keyword": keyword})
            return 0
        existing = self.catalog.find_asset(result.sha256)
        if existing and result.local_path and os.path.abspath(result.local_path) != os.path.abspath(existing["local_path"]):
            Path(result.local_path).unlink(missing_ok=True)
            result.local_path = existing["local_path"]
        asset_id, created = self.catalog.upsert_asset(result.sha256, result.local_path or "", result.mime_type, result.width, result.height, result.file_size)
        if not created:
            self.catalog.link_asset_source(asset_id, source_id, candidate.url, index, keyword=keyword, resolution=f"{result.width}x{result.height}")
            self.catalog.add_event("info", "duplicate", result.status, self.job_id, site=site, payload={"url": candidate.url, "bytes": result.file_size, "asset_id": asset_id, "keyword": keyword})
            return 0
        analyzed_width, analyzed_height, perceptual_hash = inspect_image(Path(result.local_path)) if result.local_path else (0, 0, "")
        if analyzed_width and analyzed_height:
            result.width, result.height = analyzed_width, analyzed_height
        quality_status = classify_quality(result.width, result.height, result.file_size)
        self.catalog.update_asset_analysis(asset_id, result.width, result.height, quality_status, perceptual_hash)
        if quality_status in {"low_resolution", "unverified"}:
            self.catalog.enqueue_review(asset_id, quality_status, {"width": result.width, "height": result.height})
        if perceptual_hash:
            similar = self.catalog.find_similar_assets(perceptual_hash, exclude_asset_id=asset_id)
            if similar:
                self.catalog.enqueue_review(asset_id, "near_duplicate", {"similar_asset_ids": [item["id"] for item in similar]})
        self.catalog.link_asset_source(asset_id, source_id, candidate.url, index, keyword=keyword, resolution=f"{result.width}x{result.height}")
        if config.category:
            self.catalog.assign_category(asset_id, self.catalog.add_category(config.category))
        inherited_tags = list((input_metadata or {}).get("tags", []))
        for tag in list(config.tags) + inherited_tags:
            self.catalog.assign_tag(asset_id, self.catalog.add_tag(tag))
        inherited_category = str((input_metadata or {}).get("category", ""))
        rule_result = self.rules.evaluate({"width": result.width, "height": result.height, "site": site, "mime_type": result.mime_type, "keyword": keyword})
        if inherited_category:
            self.catalog.assign_category(asset_id, self.catalog.add_category(inherited_category))
        if rule_result.category and not config.category and not inherited_category:
            self.catalog.assign_category(asset_id, self.catalog.add_category(rule_result.category))
        for tag in rule_result.tags + [site]:
            self.catalog.assign_tag(asset_id, self.catalog.add_tag(tag))
        if self.ocr.available and result.local_path:
            text = self.ocr.extract(Path(result.local_path))
            if text:
                density = classify_text_density(text, result.width, result.height)
                for tag in detect_languages(text) + [density]:
                    self.catalog.assign_tag(asset_id, self.catalog.add_tag(tag))
                if not config.category and density in {"high_density", "low_density"}:
                    category = "信息图/高密度" if density == "high_density" else "信息图/低密度"
                    self.catalog.assign_category(asset_id, self.catalog.add_category(category))
        self.catalog.add_event("info", "downloaded", result.status, self.job_id, site=site, payload={"url": candidate.url, "bytes": result.file_size, "asset_id": asset_id, "keyword": keyword})
        return 1
