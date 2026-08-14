from __future__ import annotations

import hashlib
import mimetypes
import os
import random
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request

from image_collector.errors import InvalidImage
from image_collector.models import DownloadResult, ImageCandidate
from image_collector.url_safety import build_safe_opener, validate_public_url


SUPPORTED_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def choose_candidate(candidates: Iterable[ImageCandidate]) -> ImageCandidate:
    values = list(candidates)
    if not values:
        raise ValueError("no image candidates")
    return max(values, key=lambda candidate: (candidate.area, candidate.declared_width, candidate.url))


def meets_minimum_resolution(width: int, height: int, min_width: int, min_height: int) -> bool:
    return width >= max(0, min_width) and height >= max(0, min_height)


def guess_extension(mime_type: str, url: str) -> str:
    extension = mimetypes.guess_extension(mime_type.split(";", 1)[0].lower())
    if extension in {".jpe", ".jfif"}:
        return ".jpg"
    if extension:
        return extension
    suffix = Path(url.split("?", 1)[0]).suffix.lower()
    return suffix if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else ".bin"


def safe_filename(site: str, item_id: str, index: int, digest: str, extension: str) -> str:
    clean_site = "".join(char if char.isalnum() or char in "-_" else "_" for char in site)[:40] or "site"
    clean_item = "".join(char if char.isalnum() or char in "-_" else "_" for char in item_id)[:80] or "item"
    return f"{clean_site}_{clean_item}_{index:04d}_{digest[:12]}{extension}"


def read_image_dimensions(path: Path, mime_type: str) -> tuple[int, int]:
    """Read dimensions without making Pillow mandatory for the MVP."""
    data = path.read_bytes()[:65536]
    if mime_type == "image/png" and data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if mime_type == "image/gif" and data[:6] in {b"GIF87a", b"GIF89a"} and len(data) >= 10:
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if mime_type == "image/jpeg" and data[:2] == b"\xff\xd8":
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            index += 2
            if marker in {0xD8, 0xD9}:
                continue
            length = int.from_bytes(data[index:index + 2], "big")
            if length < 2 or index + length > len(data):
                break
            if marker in set(range(0xC0, 0xC4)) | set(range(0xC5, 0xC8)) | set(range(0xC9, 0xCC)) | set(range(0xCD, 0xD0)):
                return int.from_bytes(data[index + 5:index + 7], "big"), int.from_bytes(data[index + 3:index + 5], "big")
            index += length
    return 0, 0


class BandwidthLimiter:
    def __init__(self, bytes_per_second: int = 0):
        self.bytes_per_second = max(0, bytes_per_second)
        self._started = time.monotonic()
        self._sent = 0
        self._lock = threading.Lock()

    def consume(self, amount: int) -> None:
        if not self.bytes_per_second:
            return
        with self._lock:
            self._sent += amount
            expected = self._sent / self.bytes_per_second
            elapsed = time.monotonic() - self._started
        if expected > elapsed:
            time.sleep(expected - elapsed)


class ImageDownloader:
    def __init__(self, output_dir: Path, timeout: float = 30.0, max_retries: int = 3, cookies: str = "", limiter: Optional[BandwidthLimiter] = None,
                 url_validator=validate_public_url):
        self.output_dir = Path(output_dir)
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.cookies = cookies
        self.limiter = limiter or BandwidthLimiter()
        self.url_validator = url_validator
        self.opener = build_safe_opener(url_validator)

    def download(self, candidate: ImageCandidate, site: str = "site", item_id: str = "item", index: int = 1) -> DownloadResult:
        last_error = ""
        started = time.monotonic()
        for attempt in range(self.max_retries + 1):
            try:
                result = self._download_once(candidate, site, item_id, index)
                result.response_ms = (time.monotonic() - started) * 1000
                result.attempts = attempt + 1
                return result
            except (HTTPError, URLError, TimeoutError, OSError, InvalidImage) as exc:
                last_error = str(exc)
                if attempt >= self.max_retries:
                    break
                time.sleep(min(8.0, 0.5 * (2 ** attempt)) + random.random() * 0.15)
        return DownloadResult(url=candidate.url, status="failed", error=last_error, error_kind="download_error", response_ms=(time.monotonic() - started) * 1000, attempts=self.max_retries + 1)

    def _download_once(self, candidate: ImageCandidate, site: str, item_id: str, index: int) -> DownloadResult:
        self.url_validator(candidate.url)
        headers = {"User-Agent": "ImageCollector/0.1 (+local)", "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
        if self.cookies:
            headers["Cookie"] = self.cookies
        request = Request(candidate.url, headers=headers)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with self.opener.open(request, timeout=self.timeout) as response:
            mime_type = response.headers.get_content_type().lower()
            if mime_type not in SUPPORTED_MIME:
                raise InvalidImage(f"unsupported content type: {mime_type}")
            digest = hashlib.sha256()
            total = 0
            with tempfile.NamedTemporaryFile(dir=self.output_dir, prefix=".partial-", delete=False) as temp:
                temporary = Path(temp.name)
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    digest.update(chunk)
                    temp.write(chunk)
                    total += len(chunk)
                    self.limiter.consume(len(chunk))
        if total < 16:
            temporary.unlink(missing_ok=True)
            raise InvalidImage("image response is empty")
        digest_hex = digest.hexdigest()
        extension = guess_extension(mime_type, candidate.url)
        path = self.output_dir / safe_filename(site, item_id, index, digest_hex, extension)
        if path.exists():
            temporary.unlink(missing_ok=True)
            return DownloadResult(url=candidate.url, local_path=str(path), sha256=digest_hex, mime_type=mime_type, file_size=total, status="duplicate")
        os.replace(temporary, path)
        width, height = read_image_dimensions(path, mime_type)
        return DownloadResult(url=candidate.url, local_path=str(path), sha256=digest_hex, mime_type=mime_type, width=width, height=height, file_size=total, status="downloaded")
