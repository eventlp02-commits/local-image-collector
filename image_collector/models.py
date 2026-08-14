from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urljoin


QUALITY_MODES = {"highest_available", "minimum_resolution", "bandwidth_saver"}
RUN_MODES = {"background", "idle_accelerated", "foreground_monitor"}
CRAWL_PROFILES = {"polite", "balanced", "fast"}


@dataclass
class JobConfig:
    name: str
    target_count: int = 100
    output_dir: str = "outputs/image_collector"
    quality_mode: str = "highest_available"
    run_mode: str = "background"
    min_width: int = 0
    min_height: int = 0
    max_workers: int = 8
    max_retries: int = 3
    bandwidth_limit_bps: int = 0
    request_delay: float = 0.2
    cookies: str = ""
    credential_ref: str = ""
    category: str = ""
    tags: List[str] = field(default_factory=list)
    requirement: str = ""
    image_type: str = "general"
    style_profile: str = ""
    include_terms: List[str] = field(default_factory=list)
    exclude_terms: List[str] = field(default_factory=list)
    formats: List[str] = field(default_factory=list)
    orientation: str = "any"
    text_density: str = "any"
    languages: List[str] = field(default_factory=list)
    max_pages: int = 20
    max_depth: int = 1
    same_domain_only: bool = True
    browser_fallback: bool = False
    diversity_enabled: bool = False
    keyword_rotation_size: int = 150
    crawl_profile: str = "balanced"
    robots_txt_obey: bool = False
    browser_session_mode: str = "none"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("job name cannot be empty")
        if self.target_count < 1:
            raise ValueError("target_count must be positive")
        if self.quality_mode not in QUALITY_MODES:
            raise ValueError("unsupported quality mode")
        if self.run_mode not in RUN_MODES:
            raise ValueError("unsupported run mode")
        self.max_workers = max(1, min(int(self.max_workers), 32))
        self.max_retries = max(0, min(int(self.max_retries), 10))
        self.min_width = max(0, int(self.min_width))
        self.min_height = max(0, int(self.min_height))
        self.bandwidth_limit_bps = max(0, int(self.bandwidth_limit_bps))
        self.request_delay = max(0.0, float(self.request_delay))
        self.max_pages = max(1, min(int(self.max_pages), 500))
        self.max_depth = max(0, min(int(self.max_depth), 5))
        self.diversity_enabled = bool(self.diversity_enabled)
        self.keyword_rotation_size = 150
        if self.crawl_profile not in CRAWL_PROFILES:
            self.crawl_profile = "balanced"
        self.robots_txt_obey = bool(self.robots_txt_obey)
        if self.browser_session_mode not in {"none", "persistent_chrome"}:
            self.browser_session_mode = "none"


@dataclass
class ImageCandidate:
    url: str
    declared_width: int = 0
    declared_height: int = 0
    source_url: str = ""
    source_index: int = 0
    metadata: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_url(cls, url: str, base_url: str, **kwargs: object) -> "ImageCandidate":
        return cls(url=urljoin(base_url, url), **kwargs)

    @property
    def area(self) -> int:
        if self.declared_width and self.declared_height:
            return self.declared_width * self.declared_height
        return self.declared_width


@dataclass
class SourceItem:
    source_url: str
    site: str
    canonical_url: str = ""
    site_item_id: str = ""
    title: str = ""
    description: str = ""
    author: str = ""
    published_at: str = ""
    raw_metadata: Dict[str, object] = field(default_factory=dict)


@dataclass
class DownloadResult:
    url: str
    local_path: Optional[str] = None
    sha256: str = ""
    mime_type: str = ""
    width: int = 0
    height: int = 0
    file_size: int = 0
    status: str = "failed"
    error: str = ""
    error_kind: str = ""
    response_ms: float = 0.0
    attempts: int = 1


@dataclass
class JobStats:
    discovered: int = 0
    requests: int = 0
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0
    retries: int = 0
    bytes_downloaded: int = 0
    started_at: Optional[float] = None
    finished_at: Optional[float] = None

    @property
    def duration_seconds(self) -> float:
        if self.started_at is None:
            return 0.0
        end = self.finished_at if self.finished_at is not None else __import__("time").time()
        return max(0.0, end - self.started_at)

    @property
    def images_per_minute(self) -> float:
        return self.downloaded / (self.duration_seconds / 60.0) if self.duration_seconds else 0.0

    @property
    def megabytes_per_minute(self) -> float:
        return (self.bytes_downloaded / 1048576.0) / (self.duration_seconds / 60.0) if self.duration_seconds else 0.0
