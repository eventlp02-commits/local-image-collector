from __future__ import annotations

import html
import re
from typing import Iterable
from urllib.parse import urlparse, urlsplit, urlunsplit

from image_collector.adapters.generic import GenericHtmlAdapter
from image_collector.models import ImageCandidate, SourceItem


class HuabanAdapter(GenericHtmlAdapter):
    name = "huaban"

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return host == "huaban.com" or host.endswith(".huaban.com")

    def discover(self, url: str, page: str) -> SourceItem:
        item = super().discover(url, page)
        item.site = self.name
        return item

    def parse(self, url: str, page: str) -> Iterable[ImageCandidate]:
        results = []
        seen = set()
        for raw in re.findall(r"https?://[^\"'\\\s<>]+", page, re.I):
            decoded = html.unescape(raw).replace("\\/", "/")
            host = urlparse(decoded).netloc.lower()
            if not any(name in host for name in ("huaban", "hbimg", "dancf")):
                continue
            if not re.search(r"\.(?:jpg|jpeg|png|webp)(?:\?|$)", decoded, re.I):
                continue
            parts = urlsplit(decoded)
            original = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            if original not in seen:
                seen.add(original)
                results.append(ImageCandidate(original, declared_width=10**9, source_url=url))
        return results
