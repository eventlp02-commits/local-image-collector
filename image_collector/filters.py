from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import urlparse

from image_collector.models import ImageCandidate
from image_collector.policy import CollectionPolicy


@dataclass
class FilterDecision:
    accepted: bool
    reason: str = ""
    uncertain: bool = False


class CandidateFilter:
    def __init__(self, policy: CollectionPolicy):
        self.policy = policy

    def check(self, candidate: ImageCandidate) -> FilterDecision:
        text = " ".join([candidate.url, *candidate.metadata.values()]).lower()
        if any(term.lower() in text for term in self.policy.exclude_terms):
            return FilterDecision(False, "excluded_term")
        if self.policy.formats:
            suffix = PurePosixPath(urlparse(candidate.url).path).suffix.lower().lstrip(".")
            suffix = "jpeg" if suffix in {"jpg", "jpeg"} else suffix
            if suffix and suffix not in self.policy.formats:
                return FilterDecision(False, "format")
        if candidate.declared_width and candidate.declared_height:
            if not self._orientation_matches(candidate.declared_width, candidate.declared_height):
                return FilterDecision(False, "orientation")
        metadata_text = " ".join(candidate.metadata.values()).strip().lower()
        if self.policy.include_terms and metadata_text:
            if not any(term.lower() in metadata_text for term in self.policy.include_terms):
                return FilterDecision(False, "include_term")
        uncertain = not bool(metadata_text)
        if self.policy.image_type != "general" and metadata_text:
            signals = {
                "portrait": ("portrait", "人像", "人物", "headshot"),
                "infographic": ("infographic", "信息图", "chart", "diagram", "数据"),
                "illustration": ("illustration", "illustrated", "插画", "drawing"),
            }[self.policy.image_type]
            if not any(signal in metadata_text for signal in signals):
                uncertain = True
        return FilterDecision(True, uncertain=uncertain)

    def _orientation_matches(self, width: int, height: int) -> bool:
        if self.policy.orientation == "any":
            return True
        if self.policy.orientation == "portrait":
            return height > width
        if self.policy.orientation == "landscape":
            return width > height
        return abs(width - height) / max(width, height) <= 0.08
