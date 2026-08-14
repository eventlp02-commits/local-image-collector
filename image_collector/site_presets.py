from __future__ import annotations


SITE_PRESETS = [
    {"id": "zcool", "name": "站酷 ZCOOL", "url": "https://www.zcool.com.cn/", "supports_keyword": False, "image_types": ["portrait", "infographic", "illustration", "general"], "access_note": ""},
    {"id": "pinterest", "name": "Pinterest", "url": "https://www.pinterest.com/", "supports_keyword": True, "image_types": ["portrait", "infographic", "illustration", "general"], "access_note": "可能需要用户登录"},
    {"id": "huaban", "name": "花瓣网", "url": "https://huaban.com/", "supports_keyword": True, "image_types": ["portrait", "infographic", "illustration", "general"], "access_note": "可能需要用户登录"},
    {"id": "xiaohongshu", "name": "小红书", "url": "https://www.xiaohongshu.com/", "supports_keyword": True, "image_types": ["portrait", "infographic", "illustration", "general"], "access_note": "搜索结果通常需要用户登录"},
    {"id": "designspiration", "name": "Designspiration", "url": "https://www.designspiration.com/", "supports_keyword": False, "image_types": ["portrait", "illustration", "general"], "access_note": ""},
    {"id": "designspiration-concept-art", "name": "Designspiration · Concept Art", "url": "https://www.designspiration.com/topics/concept-art/", "supports_keyword": False, "image_types": ["illustration"], "access_note": ""},
    {"id": "designspiration-architecture", "name": "Designspiration · Architecture", "url": "https://www.designspiration.com/topics/architecture/", "supports_keyword": False, "image_types": ["general"], "access_note": ""},
    {"id": "designspiration-travel", "name": "Designspiration · Travel Photography", "url": "https://www.designspiration.com/topics/travel-photography/", "supports_keyword": False, "image_types": ["general"], "access_note": ""},
    {"id": "designspiration-portrait", "name": "Designspiration · Portrait Photography", "url": "https://www.designspiration.com/topics/portrait-photography/", "supports_keyword": False, "image_types": ["portrait"], "access_note": ""},
    {"id": "abduzeedo", "name": "Abduzeedo", "url": "https://abduzeedo.com/", "supports_keyword": False, "image_types": ["illustration", "general"], "access_note": ""},
    {"id": "its-nice-that", "name": "It's Nice That", "url": "https://www.itsnicethat.com/", "supports_keyword": False, "image_types": ["illustration", "general"], "access_note": ""},
    {"id": "shotdeck", "name": "SHOTDECK", "url": "https://shotdeck.com/welcome/home", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": "可能需要用户登录或订阅"},
    {"id": "filmgrab", "name": "FilmGrab", "url": "https://film-grab.com/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": ""},
    {"id": "frameset", "name": "Frameset", "url": "https://frameset.app/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": "可能需要用户登录"},
    {"id": "unsplash", "name": "Unsplash", "url": "https://unsplash.com/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": ""},
    {"id": "pexels", "name": "Pexels", "url": "https://www.pexels.com/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": ""},
    {"id": "magnum-photos", "name": "Magnum Photos", "url": "https://www.magnumphotos.com/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": ""},
    {"id": "archdaily", "name": "ArchDaily", "url": "https://www.archdaily.com/", "supports_keyword": False, "image_types": ["general"], "access_note": ""},
    {"id": "dezeen", "name": "Dezeen", "url": "https://www.dezeen.com/", "supports_keyword": False, "image_types": ["general"], "access_note": ""},
    {"id": "vcg", "name": "视觉中国", "url": "https://www.vcg.com/", "supports_keyword": False, "image_types": ["portrait", "general"], "access_note": "文档标注防爬；遇到访问控制会跳过并记录"},
    {"id": "typographic-posters", "name": "Typographic Posters", "url": "https://typographicposters.com/", "supports_keyword": False, "image_types": ["infographic"], "access_note": "文档标注防爬；遇到访问控制会跳过并记录"},
    {"id": "artstation", "name": "ArtStation", "url": "https://www.artstation.com/", "supports_keyword": False, "image_types": ["illustration"], "access_note": "可能需要用户登录"},
    {"id": "illustration-age", "name": "Illustration Age", "url": "https://illustrationage.com/", "supports_keyword": False, "image_types": ["illustration"], "access_note": ""},
    {"id": "behance-illustration", "name": "Behance Illustration", "url": "https://www.behance.net/galleries/illustration", "supports_keyword": False, "image_types": ["illustration"], "access_note": "文档标注防扒；遇到访问控制会跳过并记录"},
]


def get_site_preset(site_id: str):
    return next((item for item in SITE_PRESETS if item["id"] == site_id), None)
