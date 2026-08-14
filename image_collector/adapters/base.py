from __future__ import annotations

from typing import Iterable, Protocol

from image_collector.models import ImageCandidate, SourceItem


class Adapter(Protocol):
    name: str

    def can_handle(self, url: str) -> bool: ...

    def discover(self, url: str, html: str) -> SourceItem: ...

    def parse(self, url: str, html: str) -> Iterable[ImageCandidate]: ...
