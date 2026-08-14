from __future__ import annotations

import html
import re
from typing import Iterable
from urllib.parse import urlparse

from image_collector.adapters.generic import GenericHtmlAdapter
from image_collector.models import ImageCandidate, SourceItem


class PinterestAdapter(GenericHtmlAdapter):
    name = "pinterest"

    def can_handle(self, url: str) -> bool:
        return urlparse(url).netloc.lower().endswith("pinterest.com")

    def discover(self, url: str, page: str) -> SourceItem:
        item = super().discover(url, page)
        item.site = self.name
        return item

    def parse(self, url: str, page: str) -> Iterable[ImageCandidate]:
        found = {}
        for raw in re.findall(r"https?://i\.pinimg\.com/[^\"'\\\s<>]+", page, re.I):
            decoded = html.unescape(raw).replace("\\/", "/")
            if re.search(r"\.(?:jpg|jpeg|png|webp)(?:\?|$)", decoded, re.I):
                promoted = self._promote_to_original(decoded)
                key = re.sub(r"/\d+x/|/\d+x\d+/|/originals/", "/", promoted.split("?", 1)[0])
                score = 10**9 if "/originals/" in promoted else int((re.search(r"/(\d+)x", promoted) or [0, 0])[1])
                if key not in found or score > found[key][0]:
                    found[key] = (score, ImageCandidate(promoted, declared_width=score, source_url=url))
        return [item[1] for item in sorted(found.values(), key=lambda value: value[0], reverse=True)]

    @staticmethod
    def _promote_to_original(url: str) -> str:
        return re.sub(r"/(?:\d+x|\d+x\d+)/", "/originals/", url, count=1)
