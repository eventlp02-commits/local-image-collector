from __future__ import annotations

import html as html_lib
import json
import re
from typing import Iterable
from urllib.parse import urlparse

from image_collector.errors import BlockedAccess
from image_collector.models import ImageCandidate, SourceItem
from image_collector.adapters.generic import GenericHtmlAdapter


class XiaohongshuAdapter(GenericHtmlAdapter):
    name = "xiaohongshu"
    HOSTS = {"www.xiaohongshu.com", "xiaohongshu.com", "www.xhslink.com", "xhslink.com", "www.rednote.com", "rednote.com"}

    def can_handle(self, url: str) -> bool:
        return urlparse(url).netloc.lower() in self.HOSTS

    def discover(self, url: str, html: str) -> SourceItem:
        lowered = html.lower()
        if any(signal in lowered for signal in ("验证码", "captcha", "access denied", "登录后查看")):
            raise BlockedAccess("Xiaohongshu page requires login or verification")
        item = super().discover(url, html)
        item.site = self.name
        item.canonical_url = self._canonical_url(url, html)
        item.raw_metadata["platform"] = "xiaohongshu/rednote"
        return item

    def parse(self, url: str, html: str) -> Iterable[ImageCandidate]:
        candidates = list(super().parse(url, html))
        raw_urls = re.findall(r"https?://[^\"'\\\s<>]+", html)
        for raw in raw_urls:
            decoded = html_lib.unescape(raw).replace("\\/", "/")
            if any(host in decoded for host in ("xhscdn.com", "xiaohongshu.com", "sns-img")) and re.search(r"\.(?:jpg|jpeg|png|webp)(?:\?|$)", decoded, re.I):
                candidates.append(ImageCandidate.from_url(decoded, url, source_url=url))
        unique = {}
        for candidate in candidates:
            unique[candidate.url] = candidate
        return list(unique.values())

    def _canonical_url(self, url: str, html: str) -> str:
        match = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)', html, re.I)
        return html_lib.unescape(match.group(1)) if match else url
