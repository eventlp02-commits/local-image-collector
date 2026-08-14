import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.inputs import broad_search_terms, keyword_to_url, load_inputs


class InputTests(unittest.TestCase):
    def test_broad_search_terms_do_not_copy_a_specific_requirement(self):
        terms = broad_search_terms(
            image_type="infographic",
            languages=["zh", "en"],
            requirement="红色金融行业年度报告柱状图，必须有五个人物",
        )
        self.assertEqual(terms[:3], ["信息图", "海报", "营销海报"])
        self.assertIn("infographic", terms)
        self.assertIn("人物海报", terms)
        self.assertIn("poster design", terms)
        self.assertGreaterEqual(len(terms), 18)
        self.assertNotIn("红色金融行业年度报告柱状图，必须有五个人物", terms)

    def test_load_inputs_supports_txt_csv_and_jsonl(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "urls.txt").write_text("https://a.test\n# comment\nhttps://b.test\n", encoding="utf-8")
            (root / "urls.csv").write_text("url,category,tags\nhttps://c.test,海报,中文|高密度\n", encoding="utf-8")
            (root / "urls.jsonl").write_text(json.dumps({"url": "https://d.test", "keyword": "museum"}) + "\n", encoding="utf-8")
            self.assertEqual([item.url for item in load_inputs(root / "urls.txt")], ["https://a.test", "https://b.test"])
            self.assertEqual(load_inputs(root / "urls.csv")[0].tags, ["中文", "高密度"])
            self.assertEqual(load_inputs(root / "urls.jsonl")[0].keyword, "museum")

    def test_keyword_urls_are_site_specific(self):
        self.assertIn("pinterest.com/search/pins", keyword_to_url("pinterest", "中文 信息图"))
        self.assertIn("huaban.com/search", keyword_to_url("huaban", "排版 海报"))

    def test_broad_terms_can_use_a_style_profile(self):
        terms = broad_search_terms("general", ["zh"], style_profile="marketing-poster", site="huaban")

        self.assertEqual(terms[0], "营销海报设计")


if __name__ == "__main__":
    unittest.main()
