import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.quality import classify_quality, hamming_distance, inspect_image


class QualityTests(unittest.TestCase):
    def test_quality_classifies_high_and_low_resolution(self):
        self.assertEqual(classify_quality(2400, 1600, 500000), "high_resolution")
        self.assertEqual(classify_quality(320, 240, 10000), "low_resolution")

    def test_hamming_distance_counts_changed_bits(self):
        self.assertEqual(hamming_distance("0f", "0e"), 1)

    def test_invalid_image_is_left_unverified_instead_of_crashing_worker(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.png"
            path.write_bytes(b"not a valid image")

            self.assertEqual(inspect_image(path), (0, 0, ""))

    def test_truncated_png_is_left_unverified_instead_of_crashing_worker(self):
        truncated_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000d49444154789c6360f8cf00000004000101"
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "truncated.png"
            path.write_bytes(truncated_png)

            self.assertEqual(inspect_image(path), (0, 0, ""))


if __name__ == "__main__":
    unittest.main()
