import unittest

from image_collector.rules import RuleEngine


class RuleTests(unittest.TestCase):
    def test_rules_apply_category_and_tags_from_metadata(self):
        engine = RuleEngine([
            {"name": "hires", "when": {"min_width": 1800}, "tags": ["高清"]},
            {"name": "zh", "when": {"keyword_contains": "中文"}, "category": "信息图/高密度", "tags": ["中文"]},
        ])
        result = engine.evaluate({"width": 2400, "keyword": "中文 城市信息图", "site": "huaban", "mime_type": "image/png"})
        self.assertEqual(result.category, "信息图/高密度")
        self.assertEqual(result.tags, ["高清", "中文"])


if __name__ == "__main__":
    unittest.main()
