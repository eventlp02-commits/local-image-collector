from __future__ import annotations

from collections import deque
from typing import Deque, Optional, Set, Tuple
from urllib.parse import urlparse, urlunparse


def normalize_page_url(url: str) -> str:
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port
    default_port = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    netloc = host if not port or default_port else f"{host}:{port}"
    return urlunparse((scheme, netloc, parsed.path or "/", parsed.params, parsed.query, ""))


class CrawlFrontier:
    def __init__(self, seed_url: str, max_pages: int = 20, max_depth: int = 1, same_domain_only: bool = True):
        self.seed_url = normalize_page_url(seed_url)
        self.max_pages = max(1, int(max_pages))
        self.max_depth = max(0, int(max_depth))
        self.same_domain_only = bool(same_domain_only)
        self._origin_host = urlparse(self.seed_url).hostname
        self._known: Set[str] = {self.seed_url}
        self._queue: Deque[Tuple[str, int]] = deque([(self.seed_url, 0)])

    @property
    def queued(self) -> int:
        return len(self._queue)

    @property
    def scheduled(self) -> int:
        return len(self._known)

    def add(self, url: str, depth: int) -> bool:
        if depth > self.max_depth or len(self._known) >= self.max_pages:
            return False
        normalized = normalize_page_url(url)
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"}:
            return False
        if self.same_domain_only and parsed.hostname != self._origin_host:
            return False
        if normalized in self._known:
            return False
        self._known.add(normalized)
        self._queue.append((normalized, depth))
        return True

    def pop(self) -> Optional[Tuple[str, int]]:
        return self._queue.popleft() if self._queue else None


class PersistentCrawlFrontier:
    def __init__(self, catalog, job_id: int, input_id: int, seed_url: str, max_pages: int = 20,
                 max_depth: int = 1, same_domain_only: bool = True):
        self.catalog = catalog
        self.job_id = job_id
        self.input_id = input_id
        self.seed_url = normalize_page_url(seed_url)
        self.max_pages = max(1, int(max_pages))
        self.max_depth = max(0, int(max_depth))
        self.same_domain_only = bool(same_domain_only)
        self._origin_host = urlparse(self.seed_url).hostname
        self.catalog.ensure_crawl_seed(job_id, input_id, self.seed_url)

    @property
    def queued(self) -> int:
        return self.catalog.crawl_page_counts(self.input_id)["queued"]

    def add(self, url: str, depth: int) -> bool:
        if depth > self.max_depth:
            return False
        normalized = normalize_page_url(url)
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"}:
            return False
        if self.same_domain_only and parsed.hostname != self._origin_host:
            return False
        return self.catalog.add_crawl_page(self.job_id, self.input_id, normalized, depth, self.max_pages)

    def pop(self):
        row = self.catalog.next_crawl_page(self.input_id)
        return (row["url"], int(row["depth"]), int(row["id"])) if row else None

    def complete(self, page_id: int) -> None:
        self.catalog.set_crawl_page_status(page_id, "completed")

    def fail(self, page_id: int, error: str) -> None:
        self.catalog.set_crawl_page_status(page_id, "failed", error)
