from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from image_collector.style_library import get_style_profile, infer_style_profile


IMAGE_TYPES = {"general", "portrait", "infographic", "illustration"}
ORIENTATIONS = {"any", "portrait", "landscape", "square"}
TEXT_DENSITIES = {"any", "low", "medium", "high"}
SUPPORTED_FORMATS = {"jpeg", "png", "webp", "gif"}


@dataclass
class CollectionPolicy:
    requirement: str = ""
    image_type: str = "general"
    style_profile: str = ""
    include_terms: List[str] = field(default_factory=list)
    exclude_terms: List[str] = field(default_factory=list)
    formats: List[str] = field(default_factory=list)
    orientation: str = "any"
    text_density: str = "any"
    languages: List[str] = field(default_factory=list)
    min_width: int = 0
    min_height: int = 0
    max_pages: int = 20
    max_depth: int = 1
    same_domain_only: bool = True
    browser_fallback: bool = False

    def __post_init__(self) -> None:
        if self.style_profile and not get_style_profile(self.style_profile):
            self.style_profile = ""
        if self.image_type not in IMAGE_TYPES:
            self.image_type = "general"
        if self.orientation not in ORIENTATIONS:
            self.orientation = "any"
        if self.text_density not in TEXT_DENSITIES:
            self.text_density = "any"
        self.formats = [item for item in dict.fromkeys(self.formats) if item in SUPPORTED_FORMATS]
        self.include_terms = [item for item in dict.fromkeys(self.include_terms) if item]
        self.exclude_terms = [item for item in dict.fromkeys(self.exclude_terms) if item]
        self.languages = [item for item in dict.fromkeys(self.languages) if item in {"zh", "en"}]
        self.min_width = max(0, int(self.min_width))
        self.min_height = max(0, int(self.min_height))
        self.max_pages = max(1, min(int(self.max_pages), 500))
        self.max_depth = max(0, min(int(self.max_depth), 5))

    def to_config(self) -> Dict[str, object]:
        return asdict(self)


def compile_policy(requirement: str = "", explicit: Optional[Dict[str, object]] = None) -> CollectionPolicy:
    text = requirement.strip()
    lowered = text.lower()
    inferred: Dict[str, object] = {"requirement": text}

    type_signals = (
        ("infographic", ("信息图", "infographic", "data visualization", "数据可视化")),
        ("illustration", ("插画", "illustration", "illustrated")),
        ("portrait", ("人像", "portrait", "headshot", "人物摄影")),
    )
    for image_type, signals in type_signals:
        if any(signal in lowered for signal in signals):
            inferred["image_type"] = image_type
            break

    if any(signal in lowered for signal in ("竖版", "竖图", "portrait orientation", "vertical")):
        inferred["orientation"] = "portrait"
    elif any(signal in lowered for signal in ("横版", "横图", "landscape", "horizontal")):
        inferred["orientation"] = "landscape"
    elif any(signal in lowered for signal in ("方形", "square")):
        inferred["orientation"] = "square"

    if any(signal in lowered for signal in ("高密度", "high density", "text-rich", "文字多")):
        inferred["text_density"] = "high"
    elif any(signal in lowered for signal in ("低密度", "low density", "文字少")):
        inferred["text_density"] = "low"

    languages = []
    if any(signal in lowered for signal in ("中文", "chinese")):
        languages.append("zh")
    if any(signal in lowered for signal in ("英文", "english")):
        languages.append("en")
    if languages:
        inferred["languages"] = languages

    formats = []
    if re.search(r"\b(jpe?g)\b", lowered):
        formats.append("jpeg")
    for value in ("png", "webp", "gif"):
        if re.search(rf"\b{value}\b", lowered):
            formats.append(value)
    if formats:
        inferred["formats"] = formats

    dimensions = re.search(r"(\d{2,5})\s*[x×*]\s*(\d{2,5})", lowered)
    if dimensions:
        inferred["min_width"] = int(dimensions.group(1))
        inferred["min_height"] = int(dimensions.group(2))

    excludes = []
    for match in re.finditer(r"(?:排除|不要|无|no|without)\s*([\w\u4e00-\u9fff-]+)", lowered):
        term = match.group(1).strip(" ,，。;；")
        if term:
            excludes.append(term)
    if excludes:
        inferred["exclude_terms"] = excludes

    explicit = explicit or {}
    style_profile = str(explicit.get("style_profile") or infer_style_profile(text))
    profile = get_style_profile(style_profile)
    if style_profile:
        inferred["style_profile"] = style_profile
    if profile:
        if "orientation" not in inferred and "orientation" not in explicit and profile["orientation"] != "any":
            inferred["orientation"] = profile["orientation"]
        if "text_density" not in inferred and "text_density" not in explicit and profile["text_density"] != "any":
            inferred["text_density"] = profile["text_density"]
        if "exclude_terms" not in explicit:
            inferred["exclude_terms"] = list(dict.fromkeys([*inferred.get("exclude_terms", []), *profile["negative_terms"]]))
    values = {**inferred, **explicit}
    return CollectionPolicy(**{key: value for key, value in values.items() if key in CollectionPolicy.__dataclass_fields__})
