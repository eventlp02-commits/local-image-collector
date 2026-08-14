import unittest

from image_collector.filters import CandidateFilter
from image_collector.models import ImageCandidate
from image_collector.policy import CollectionPolicy


class FilterTests(unittest.TestCase):
    def test_filters_excluded_terms_formats_and_known_orientation(self):
        policy = CollectionPolicy(exclude_terms=["watermark"], formats=["png"], orientation="portrait")
        image_filter = CandidateFilter(policy)
        self.assertEqual(image_filter.check(ImageCandidate("https://x.test/watermark.png")).reason, "excluded_term")
        self.assertEqual(image_filter.check(ImageCandidate("https://x.test/photo.jpg")).reason, "format")
        landscape = ImageCandidate("https://x.test/chart.png", declared_width=1600, declared_height=900)
        self.assertEqual(image_filter.check(landscape).reason, "orientation")

    def test_uses_metadata_for_include_terms_and_type_but_keeps_uncertain_candidates(self):
        policy = CollectionPolicy(image_type="illustration", include_terms=["museum"])
        image_filter = CandidateFilter(policy)
        match = ImageCandidate("https://x.test/a.jpg", metadata={"alt": "Museum editorial illustration"})
        mismatch = ImageCandidate("https://x.test/b.jpg", metadata={"alt": "Corporate portrait"})
        unknown = ImageCandidate("https://x.test/c.jpg")
        self.assertTrue(image_filter.check(match).accepted)
        self.assertEqual(image_filter.check(mismatch).reason, "include_term")
        self.assertTrue(image_filter.check(unknown).accepted)
        self.assertTrue(image_filter.check(unknown).uncertain)


if __name__ == "__main__":
    unittest.main()
