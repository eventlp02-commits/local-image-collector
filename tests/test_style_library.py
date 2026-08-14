import unittest

from image_collector.style_library import get_style_profile, planned_search_terms


class StyleLibraryTests(unittest.TestCase):
    def test_profile_prefers_distinct_site_terms_and_language(self):
        profile = get_style_profile("social-vlog-cover")

        self.assertEqual(profile["name_zh"], "社媒封面/头图")
        pinterest_terms = planned_search_terms("social-vlog-cover", "pinterest", ["en"])
        huaban_terms = planned_search_terms("social-vlog-cover", "huaban", ["zh"])
        self.assertTrue(pinterest_terms[0].isascii())
        self.assertNotEqual(pinterest_terms[0], huaban_terms[0])


if __name__ == "__main__":
    unittest.main()
