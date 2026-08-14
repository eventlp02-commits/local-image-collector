from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List


@dataclass
class RuleResult:
    category: str = ""
    tags: List[str] = field(default_factory=list)
    matched_rules: List[str] = field(default_factory=list)


class RuleEngine:
    def __init__(self, rules: Iterable[Dict[str, object]] = ()):
        self.rules = list(rules)

    def evaluate(self, metadata: Dict[str, object]) -> RuleResult:
        result = RuleResult()
        for rule in self.rules:
            if not self._matches(rule.get("when", {}), metadata):
                continue
            result.matched_rules.append(str(rule.get("name", "unnamed")))
            if rule.get("category"):
                result.category = str(rule["category"])
            for tag in rule.get("tags", []):
                if str(tag) not in result.tags:
                    result.tags.append(str(tag))
        return result

    def _matches(self, conditions, metadata: Dict[str, object]) -> bool:
        for key, expected in conditions.items():
            if key == "min_width" and int(metadata.get("width", 0)) < int(expected):
                return False
            if key == "min_height" and int(metadata.get("height", 0)) < int(expected):
                return False
            if key == "site" and str(metadata.get("site", "")) != str(expected):
                return False
            if key == "mime_type" and str(metadata.get("mime_type", "")) != str(expected):
                return False
            if key == "keyword_contains" and str(expected).lower() not in str(metadata.get("keyword", "")).lower():
                return False
        return True
