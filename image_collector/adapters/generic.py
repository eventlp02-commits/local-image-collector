from __future__ import annotations

import html as html_lib
import json
import re
from html.parser import HTMLParser
from typing import Iterable, List, Tuple
from urllib.parse import urljoin, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from image_collector.models import ImageCandidate, SourceItem


class _ImageParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.candidates: List[ImageCandidate] = []
        self.meta: List[Tuple[str, str]] = []
        self.jsonld: List[str] = []
        self.scripts: List[str] = []
        self.links: List[str] = []
        self.canonical_url = ""
        self._script_type = ""
        self._in_script = False

    def handle_starttag(self, tag: str, attrs):
        values = dict(attrs)
        tag = tag.lower()
        if tag in {"img", "source"}:
            metadata = {key: values[key] for key in ("alt", "title") if values.get(key)}
            srcset = values.get("srcset") or values.get("data-srcset") or values.get("data-lazy-srcset")
            if srcset:
                self._parse_srcset(srcset, metadata)
            else:
                for key in ("data-original", "data-src", "data-lazy-src", "data-image", "data-url", "src"):
                    if values.get(key):
                        self.candidates.append(ImageCandidate.from_url(values[key], self.base_url, source_url=self.base_url, metadata=metadata))
                        break
        style = values.get("style", "")
        for css_url in re.findall(r"url\(\s*['\"]?([^)'\"]+)", style, re.I):
            self.candidates.append(ImageCandidate.from_url(css_url, self.base_url, source_url=self.base_url,
                                                           metadata={"source": "css-background"}))
        if tag == "meta" and values.get("content"):
            self.meta.append((values.get("property", values.get("name", "")), values["content"]))
        if tag == "a" and values.get("href") and len(self.links) < 10000:
            self.links.append(urljoin(self.base_url, values["href"]))
        if tag == "link" and "canonical" in values.get("rel", "").lower() and values.get("href"):
            self.canonical_url = urljoin(self.base_url, values["href"])
        if tag == "script":
            self._script_type = values.get("type", "")
            self._in_script = True

    def handle_data(self, data: str):
        if self._in_script:
            if self._script_type == "application/ld+json":
                self.jsonld.append(data[:2_000_000])
            elif sum(map(len, self.scripts)) < 2_000_000:
                self.scripts.append(data)

    def handle_endtag(self, tag: str):
        if tag.lower() == "script":
            self._script_type = ""
            self._in_script = False

    def _parse_srcset(self, value: str, metadata=None) -> None:
        choices = []
        for item in value.split(","):
            bits = item.strip().split()
            if not bits:
                continue
            width = 0
            if len(bits) > 1 and bits[1].lower().endswith("w"):
                try:
                    width = int(bits[1][:-1])
                except ValueError:
                    width = 0
            choices.append(ImageCandidate.from_url(bits[0], self.base_url, declared_width=width, source_url=self.base_url,
                                                   metadata=dict(metadata or {})))
        if choices:
            self.candidates.append(max(choices, key=lambda candidate: candidate.declared_width))


class GenericHtmlAdapter:
    name = "generic"

    def can_handle(self, url: str) -> bool:
        return bool(re.match(r"https?://", url, re.I))

    def health_check(self, url: str):
        started = __import__("time").monotonic()
        try:
            request = Request(url, method="HEAD", headers={"User-Agent": "ImageCollector/0.1 (+local)"})
            with urlopen(request, timeout=10) as response:
                return {"reachable": True, "status": response.status, "response_ms": (__import__("time").monotonic() - started) * 1000}
        except HTTPError as exc:
            return {"reachable": False, "status": exc.code, "blocked": exc.code in {401, 403, 429}, "response_ms": (__import__("time").monotonic() - started) * 1000}
        except (URLError, TimeoutError, OSError) as exc:
            return {"reachable": False, "status": 0, "error": str(exc), "response_ms": (__import__("time").monotonic() - started) * 1000}

    def discover(self, url: str, html: str) -> SourceItem:
        parser = _ImageParser(url)
        parser.feed(html)
        title = ""
        match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        if match:
            title = re.sub(r"\s+", " ", html_lib.unescape(match.group(1))).strip()
        return SourceItem(source_url=url, canonical_url=parser.canonical_url or url,
                          site=urlparse(url).netloc.lower(), title=title)

    def parse(self, url: str, html: str) -> Iterable[ImageCandidate]:
        parser = _ImageParser(url)
        parser.feed(html)
        candidates: List[ImageCandidate] = []
        for prop, value in parser.meta:
            if prop.lower() in {"og:image", "twitter:image", "image"}:
                candidates.append(ImageCandidate.from_url(html_lib.unescape(value), url, declared_width=10**9, source_url=url))
        for script in parser.jsonld:
            try:
                data = json.loads(script)
            except (TypeError, ValueError):
                continue
            candidates.extend(self._jsonld_images(data, url))
        for script in parser.scripts:
            normalized = html_lib.unescape(script).replace("\\/", "/")
            for image_url in re.findall(r"https?://[^\s'\"<>]+?\.(?:jpe?g|png|webp|gif)(?:\?[^\s'\"<>]*)?", normalized, re.I):
                candidates.append(ImageCandidate.from_url(image_url, url, source_url=url,
                                                           metadata={"source": "inline-json"}))
        candidates.extend(parser.candidates)
        seen = set()
        result = []
        for index, candidate in enumerate(candidates):
            if candidate.url in seen:
                continue
            seen.add(candidate.url)
            candidate.source_index = index
            result.append(candidate)
        return sorted(result, key=lambda item: (item.declared_width > 0, item.area), reverse=True)

    def links(self, url: str, html: str) -> List[str]:
        parser = _ImageParser(url)
        parser.feed(html)
        seen = set()
        result = []
        for link in parser.links:
            parsed = urlparse(link)
            if parsed.scheme not in {"http", "https"} or link in seen:
                continue
            seen.add(link)
            result.append(link)
        return result

    def _jsonld_images(self, value, base_url: str) -> List[ImageCandidate]:
        found: List[ImageCandidate] = []
        if isinstance(value, dict):
            image = value.get("image")
            if isinstance(image, str):
                found.append(ImageCandidate.from_url(image, base_url, declared_width=10**8, source_url=base_url))
            elif isinstance(image, list):
                for item in image:
                    if isinstance(item, str):
                        found.append(ImageCandidate.from_url(item, base_url, declared_width=10**8, source_url=base_url))
            for item in value.values():
                found.extend(self._jsonld_images(item, base_url))
        elif isinstance(value, list):
            for item in value:
                found.extend(self._jsonld_images(item, base_url))
        return found
