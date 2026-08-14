from __future__ import annotations

from typing import Dict, Iterable, List, Optional


def _profile(
    major_category: str,
    name_zh: str,
    name_en: str,
    broad_terms: Iterable[str],
    *,
    site_terms: Optional[Dict[str, Iterable[str]]] = None,
    orientation: str = "any",
    text_density: str = "any",
    positive_tags: Iterable[str] = (),
    negative_terms: Iterable[str] = (),
    aliases: Iterable[str] = (),
) -> Dict[str, object]:
    return {
        "major_category": major_category,
        "name_zh": name_zh,
        "name_en": name_en,
        "broad_terms": list(broad_terms),
        "site_terms": {site: list(terms) for site, terms in (site_terms or {}).items()},
        "orientation": orientation,
        "text_density": text_density,
        "positive_tags": list(positive_tags),
        "negative_terms": list(negative_terms),
        "aliases": list(aliases),
    }


COMMON_NEGATIVES = ["watermark", "mockup", "collage", "thumbnail", "noise", "grain", "fragmented"]


STYLE_PROFILES: Dict[str, Dict[str, object]] = {
    "portrait-poster": _profile(
        "poster", "人像海报", "Portrait Poster",
        ["人物海报", "肖像海报", "portrait poster", "editorial portrait poster"],
        site_terms={"pinterest": ["editorial portrait poster", "fashion portrait poster"], "huaban": ["人物海报设计", "肖像排版海报"], "xiaohongshu": ["人物海报", "人像排版"]},
        orientation="portrait", text_density="low", positive_tags=["主体明确", "大字标题", "时尚编辑感"], negative_terms=COMMON_NEGATIVES,
        aliases=["人像海报", "人物海报", "portrait poster"],
    ),
    "social-vlog-cover": _profile(
        "poster", "社媒封面/头图", "Social Media / Vlog Cover",
        ["小红书封面", "社媒头图", "vlog cover", "social media cover"],
        site_terms={"pinterest": ["vlog cover design", "social media cover illustration"], "huaban": ["小红书封面设计", "社媒封面插画"], "xiaohongshu": ["小红书vlog封面", "社媒头图"]},
        orientation="portrait", text_density="medium", positive_tags=["强艺术字体", "多插画", "主题清晰"], negative_terms=COMMON_NEGATIVES,
        aliases=["社媒封面", "头图", "小红书vlog封面", "vlog cover"],
    ),
    "product-promotion": _profile(
        "poster", "产品宣传图", "Product Promotion",
        ["产品宣传图", "产品海报", "product advertising poster", "product campaign"],
        site_terms={"pinterest": ["product advertising poster", "product campaign design"], "huaban": ["产品宣传海报", "产品广告设计"], "xiaohongshu": ["产品宣传图", "产品海报"]},
        orientation="portrait", text_density="low", positive_tags=["产品主体", "干净背景", "品牌层级"], negative_terms=COMMON_NEGATIVES,
        aliases=["产品宣传图", "产品海报", "product promotion"],
    ),
    "short-video-cover": _profile(
        "poster", "短视频封面", "Short Video Cover",
        ["短视频封面", "视频封面设计", "short video cover", "video thumbnail design"],
        site_terms={"pinterest": ["short video cover design", "video thumbnail typography"], "huaban": ["短视频封面", "视频封面设计"], "xiaohongshu": ["短视频封面", "视频标题封面"]},
        orientation="portrait", text_density="medium", positive_tags=["标题醒目", "单一主视觉", "可读性"], negative_terms=COMMON_NEGATIVES,
        aliases=["短视频封面", "video cover", "video thumbnail"],
    ),
    "marketing-poster": _profile(
        "poster", "营销海报", "Marketing Poster",
        ["营销海报", "活动海报", "marketing poster", "campaign poster"],
        site_terms={"pinterest": ["marketing campaign poster", "event promotion poster"], "huaban": ["营销海报设计", "活动推广海报"], "xiaohongshu": ["营销海报", "活动宣传海报"]},
        orientation="portrait", text_density="medium", positive_tags=["人物或产品主视觉", "清晰利益点", "行动信息"], negative_terms=COMMON_NEGATIVES,
        aliases=["营销海报", "活动海报", "campaign poster"],
    ),
    "movie-poster": _profile(
        "poster", "电影海报", "Movie Poster",
        ["电影海报", "影视海报", "movie poster", "film poster design"],
        site_terms={"pinterest": ["film poster design", "movie poster typography"], "huaban": ["电影海报设计", "影视海报"], "xiaohongshu": ["电影海报", "影视海报设计"]},
        orientation="portrait", text_density="low", positive_tags=["叙事主体", "电影感", "标题层级"], negative_terms=COMMON_NEGATIVES,
        aliases=["电影海报", "影视海报", "movie poster"],
    ),
    "academic-poster": _profile(
        "infographic", "学术海报", "Academic Poster",
        ["学术海报", "科研海报", "academic poster", "research poster"],
        site_terms={"pinterest": ["academic research poster", "scientific poster layout"], "huaban": ["学术海报设计", "科研信息图"], "xiaohongshu": ["学术海报", "科研信息图"]},
        text_density="high", positive_tags=["结构化信息", "图表", "可读层级"], negative_terms=COMMON_NEGATIVES,
        aliases=["学术海报", "科研海报", "research poster"],
    ),
    "editorial-page": _profile(
        "infographic", "杂志/书籍/报刊页面", "Editorial Page",
        ["杂志版式", "报刊页面", "editorial layout", "magazine infographic"],
        site_terms={"pinterest": ["editorial layout infographic", "magazine data visualization"], "huaban": ["杂志版式设计", "报刊信息图"], "xiaohongshu": ["杂志版式", "编辑设计"]},
        text_density="high", positive_tags=["编辑网格", "图文节奏", "留白"], negative_terms=COMMON_NEGATIVES,
        aliases=["杂志页面", "书籍页面", "报刊页面", "editorial layout"],
    ),
    "explanatory-layout": _profile(
        "infographic", "科普/教学解释性版面", "Explanatory Layout",
        ["科普信息图", "教学信息图", "educational infographic", "explanatory diagram"],
        site_terms={"pinterest": ["educational infographic", "explainer poster"], "huaban": ["科普信息图", "教学解释性版面"], "xiaohongshu": ["科普信息图", "教学信息图"]},
        text_density="high", positive_tags=["解释性图示", "步骤层级", "信息完整"], negative_terms=COMMON_NEGATIVES,
        aliases=["科普", "教学", "解释性版面", "educational infographic"],
    ),
    "infographic-general": _profile(
        "infographic", "信息图", "Infographic",
        ["信息图", "数据可视化", "infographic", "data visualization"],
        site_terms={"pinterest": ["information design", "data visualization poster"], "huaban": ["信息图设计", "数据可视化海报"], "xiaohongshu": ["信息图", "数据可视化"]},
        text_density="medium", positive_tags=["平面风", "干净无噪点", "信息层级"], negative_terms=COMMON_NEGATIVES,
        aliases=["信息图", "数据可视化", "infographic"],
    ),
    "photo-portrait": _profile("photography", "人像", "Portrait Photography", ["人像摄影", "肖像摄影", "portrait photography"], orientation="portrait", positive_tags=["真实摄影", "主体清晰"], negative_terms=["watermark", "mockup"], aliases=["人像摄影", "肖像", "portrait photography"]),
    "nature-landscape": _profile("photography", "自然景观", "Nature Landscape", ["自然风景摄影", "自然景观", "nature landscape photography"], positive_tags=["自然光", "真实景观"], negative_terms=["watermark", "mockup"], aliases=["自然景观", "风景摄影", "nature landscape"]),
    "city-landscape": _profile("photography", "城市景观", "City Landscape", ["城市摄影", "城市景观", "cityscape photography"], positive_tags=["城市空间", "真实摄影"], negative_terms=["watermark", "mockup"], aliases=["城市景观", "城市摄影", "cityscape"]),
    "product-still-life": _profile("photography", "产品图鉴", "Product Still Life", ["产品静物摄影", "产品图鉴", "product still life photography"], positive_tags=["产品主体", "干净布光"], negative_terms=["watermark", "mockup"], aliases=["产品图鉴", "产品静物", "product still life"]),
    "painting": _profile("illustration", "绘画", "Painting", ["绘画作品", "现代绘画", "painting artwork"], positive_tags=["具象主体", "完整画面"], negative_terms=["abstract", "monochrome", "watermark"], aliases=["绘画", "painting"]),
    "illustration-cover": _profile("illustration", "插画/封面画", "Illustration / Cover Art", ["插画封面", "编辑插画", "illustration cover", "editorial illustration"], positive_tags=["主题插画", "封面构图"], negative_terms=["abstract", "monochrome", "watermark"], aliases=["插画", "封面画", "editorial illustration"]),
    "cyber-style": _profile("fallback", "赛博风", "Cyber Style", ["赛博风海报", "科技界面海报", "cyberpunk poster", "futuristic interface poster"], positive_tags=["高对比", "科技排版", "界面元素"], negative_terms=["watermark", "mockup"], aliases=["赛博风", "cyberpunk"]),
    "parchment-style": _profile("fallback", "羊皮纸", "Parchment Style", ["羊皮纸信息图", "复古纸张版式", "parchment infographic", "vintage paper layout"], positive_tags=["暖色纸张", "清晰排版"], negative_terms=["noise", "grain", "watermark"], aliases=["羊皮纸", "parchment"]),
}


def get_style_profile(profile_id: str) -> Dict[str, object]:
    profile = STYLE_PROFILES.get(profile_id)
    if not profile:
        return {}
    return {key: dict(value) if isinstance(value, dict) else list(value) if isinstance(value, list) else value for key, value in profile.items()} | {"id": profile_id}


def style_profile_options() -> List[Dict[str, object]]:
    return [
        {"id": profile_id, "name_zh": str(profile["name_zh"]), "name_en": str(profile["name_en"]),
         "major_category": str(profile["major_category"]), "broad_terms": list(profile["broad_terms"])}
        for profile_id, profile in STYLE_PROFILES.items()
    ]


def infer_style_profile(requirement: str) -> str:
    text = "".join(requirement.lower().split())
    for profile_id, profile in STYLE_PROFILES.items():
        values = [profile_id, str(profile["name_zh"]), str(profile["name_en"]), *profile["aliases"]]
        if any("".join(str(value).lower().split()) in text for value in values if value):
            return profile_id
    return ""


def planned_search_terms(profile_id: str, site: str = "", languages=None) -> List[str]:
    profile = get_style_profile(profile_id)
    if not profile:
        return []
    site_terms = profile["site_terms"].get(site, [])
    terms = list(site_terms or profile["broad_terms"])
    requested_languages = set(languages or [])
    if requested_languages == {"zh"}:
        terms = [term for term in terms if any("\u4e00" <= char <= "\u9fff" for char in term)]
    elif requested_languages == {"en"}:
        terms = [term for term in terms if term.isascii()]
    return list(dict.fromkeys(terms))
