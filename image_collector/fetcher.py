from __future__ import annotations

import email.utils
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request
from urllib.robotparser import RobotFileParser

from image_collector.errors import BlockedAccess
from image_collector.url_safety import build_safe_opener, validate_public_url


PROFILE_LIMITS = {
    "polite": (0.8, 30.0),
    "balanced": (0.1, 15.0),
    "fast": (0.0, 8.0),
}


@dataclass
class FetchedPage:
    url: str
    body: bytes
    content_type: str
    status: int
    response_ms: float
    delay_seconds: float


class AdaptiveThrottle:
    """A conservative per-domain AutoThrottle inspired by Scrapling's spider scheduler."""

    def __init__(self, profile: str = "balanced"):
        self.profile = profile if profile in PROFILE_LIMITS else "balanced"
        self.minimum, self.maximum = PROFILE_LIMITS[self.profile]
        self._delays = {}
        self._last_request = {}
        self._lock = threading.Lock()

    def delay_for(self, domain: str) -> float:
        with self._lock:
            return round(self._delays.get(domain, self.minimum), 3)

    def wait(self, url: str, crawl_delay: float = 0.0) -> float:
        domain = (urlparse(url).hostname or "").lower()
        with self._lock:
            delay = max(self._delays.get(domain, self.minimum), max(0.0, crawl_delay))
            remaining = delay - (time.monotonic() - self._last_request.get(domain, 0.0))
        if remaining > 0:
            time.sleep(remaining)
        with self._lock:
            self._last_request[domain] = time.monotonic()
        return delay

    def observe(self, domain: str, status: int, response_ms: float, retry_after: str = "") -> float:
        domain = domain.lower()
        with self._lock:
            current = self._delays.get(domain, self.minimum)
            if status in {429, 503}:
                retry_delay = _retry_after_seconds(retry_after)
                current = max(current * 2 or 1.0, retry_delay)
            elif status >= 500 or response_ms >= 5000:
                current = max(self.minimum, current * 1.5 or 0.5)
            elif 200 <= status < 400:
                current = max(self.minimum, current * 0.82)
            self._delays[domain] = min(self.maximum, current)
            return round(self._delays[domain], 3)


def _retry_after_seconds(value: str) -> float:
    if not value:
        return 0.0
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            parsed = email.utils.parsedate_to_datetime(value)
            return max(0.0, (parsed - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return 0.0


class RobotsPolicy:
    def __init__(self, opener=None, url_validator=validate_public_url, enabled: bool = False, user_agent: str = "AtlasCollector"):
        self.opener = opener or build_safe_opener(url_validator)
        self.url_validator = url_validator
        self.enabled = bool(enabled)
        self.user_agent = user_agent
        self._cache = {}

    def allowed(self, url: str) -> bool:
        if not self.enabled:
            return True
        parser = self._parser(url)
        return parser.can_fetch(self.user_agent, url) if parser else True

    def crawl_delay(self, url: str) -> float:
        if not self.enabled:
            return 0.0
        parser = self._parser(url)
        return float((parser.crawl_delay(self.user_agent) or parser.crawl_delay("*") or 0.0) if parser else 0.0)

    def _parser(self, url: str):
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin in self._cache:
            return self._cache[origin]
        robots_url = origin + "/robots.txt"
        parser = RobotFileParser()
        parser.set_url(robots_url)
        try:
            self.url_validator(robots_url)
            request = Request(robots_url, headers={"User-Agent": "AtlasCollector/0.3 (+local)"})
            with self.opener.open(request, timeout=10) as response:
                parser.parse(response.read(1024 * 1024).decode("utf-8", errors="replace").splitlines())
        except Exception:
            parser = None
        self._cache[origin] = parser
        return parser


class PageFetcher:
    def __init__(self, cookies: str = "", profile: str = "balanced", robots_txt_obey: bool = False,
                 opener=None, url_validator=validate_public_url, throttle=None):
        self.cookies = cookies
        self.url_validator = url_validator
        self.opener = opener or build_safe_opener(url_validator)
        self.throttle = throttle or AdaptiveThrottle(profile)
        self.robots = RobotsPolicy(self.opener, url_validator, robots_txt_obey)

    def fetch(self, url: str, timeout: float = 30.0, maximum_bytes: int = 8 * 1024 * 1024) -> FetchedPage:
        self.url_validator(url)
        if not self.robots.allowed(url):
            raise BlockedAccess(f"robots.txt disallows this page: {url}")
        applied_delay = self.throttle.wait(url, self.robots.crawl_delay(url))
        headers = {"User-Agent": "AtlasCollector/0.3 (+local)", "Accept": "text/html,application/xhtml+xml,image/*;q=0.8"}
        if self.cookies:
            headers["Cookie"] = self.cookies
        request = Request(url, headers=headers)
        started = time.monotonic()
        try:
            with self.opener.open(request, timeout=timeout) as response:
                final_url = response.geturl()
                self.url_validator(final_url)
                status = int(getattr(response, "status", 200))
                content_type = response.headers.get_content_type().lower()
                body = b"" if content_type.startswith("image/") else response.read(maximum_bytes)
                response_ms = (time.monotonic() - started) * 1000
                retry_after = response.headers.get("Retry-After", "") if hasattr(response.headers, "get") else ""
        except HTTPError as exc:
            response_ms = (time.monotonic() - started) * 1000
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            self.throttle.observe((urlparse(url).hostname or "").lower(), exc.code, response_ms, retry_after)
            raise
        domain = (urlparse(final_url).hostname or "").lower()
        self.throttle.observe(domain, status, response_ms, retry_after)
        return FetchedPage(final_url, body, content_type, status, response_ms, applied_delay)
