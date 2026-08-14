import unittest

from image_collector.downloader import choose_candidate, meets_minimum_resolution, sha256_bytes
from image_collector.models import ImageCandidate


class DownloaderTests(unittest.TestCase):
    def test_choose_candidate_uses_highest_declared_resolution(self):
        candidates = [
            ImageCandidate("https://x.test/a.jpg", declared_width=400),
            ImageCandidate("https://x.test/b.jpg", declared_width=1600),
        ]
        self.assertTrue(choose_candidate(candidates).url.endswith("b.jpg"))

    def test_sha256_is_stable(self):
        self.assertEqual(sha256_bytes(b"abc"), sha256_bytes(b"abc"))

    def test_minimum_resolution_requires_both_dimensions(self):
        self.assertTrue(meets_minimum_resolution(1600, 1200, 1000, 1000))
        self.assertFalse(meets_minimum_resolution(1600, 600, 1000, 1000))


if __name__ == "__main__":
    unittest.main()
