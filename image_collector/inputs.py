from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List
from urllib.parse import quote_plus

from image_collector.style_library import planned_search_terms


BROAD_SEARCH_TERMS = {
    "infographic": [
        "信息图", "海报", "营销海报", "人物海报", "商业海报", "活动海报", "品牌海报", "字体海报", "展览海报",
        "数据可视化", "图表设计", "版式设计", "信息设计", "poster", "poster design", "marketing poster",
        "event poster", "campaign poster", "typographic poster", "infographic", "data visualization", "information design",
    ],
    "portrait": ["人像", "人物摄影", "肖像", "portrait photography", "people photography"],
    "illustration": ["插画", "商业插画", "编辑插画", "illustration", "editorial illustration"],
    "general": ["摄影", "视觉设计", "图片", "photography", "visual inspiration"],
}


@dataclass
class InputRecord:
    url: str
    keyword: str = ""
    category: str = ""
    tags: List[str] = field(default_factory=list)


def load_inputs(path: Path) -> List[InputRecord]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            return [_from_mapping(row) for row in csv.DictReader(handle) if row.get("url")]
    if suffix in {".jsonl", ".ndjson"}:
        records = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(_from_mapping(json.loads(line)))
        return records
    return [InputRecord(line.strip()) for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]


def _from_mapping(row) -> InputRecord:
    raw_tags = row.get("tags", [])
    if isinstance(raw_tags, str):
        raw_tags = [item.strip() for item in raw_tags.replace(",", "|").split("|") if item.strip()]
    return InputRecord(url=str(row["url"]).strip(), keyword=str(row.get("keyword", "")).strip(),
                       category=str(row.get("category", "")).strip(), tags=list(raw_tags))


def keyword_to_url(site: str, keyword: str) -> str:
    encoded = quote_plus(keyword)
    routes = {
        "pinterest": f"https://www.pinterest.com/search/pins/?q={encoded}",
        "huaban": f"https://huaban.com/search?q={encoded}",
        "xiaohongshu": f"https://www.xiaohongshu.com/search_result?keyword={encoded}",
    }
    if site not in routes:
        raise ValueError(f"keyword search is not supported for site: {site}")
    return routes[site]


def broad_search_terms(image_type: str = "general", languages=None, requirement: str = "", style_profile: str = "", site: str = "") -> List[str]:
    """Return intentionally broad terms; detailed requirements remain post-download filters."""
    if style_profile:
        profile_terms = planned_search_terms(style_profile, site, languages)
        if profile_terms:
            return profile_terms
    terms = list(BROAD_SEARCH_TERMS.get(image_type, BROAD_SEARCH_TERMS["general"]))
    languages = set(languages or [])
    if languages == {"zh"}:
        terms = [term for term in terms if any("\u4e00" <= char <= "\u9fff" for char in term)]
    elif languages == {"en"}:
        terms = [term for term in terms if term.isascii()]
    return terms or list(BROAD_SEARCH_TERMS["general"])
