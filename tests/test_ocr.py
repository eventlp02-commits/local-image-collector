import unittest

from image_collector.ocr import classify_text_density, detect_languages


class OcrTests(unittest.TestCase):
    def test_detect_languages_handles_chinese_and_english(self):
        self.assertEqual(detect_languages("城市 CITY GUIDE"), ["zh", "en"])

    def test_density_uses_text_length_relative_to_image_area(self):
        self.assertEqual(classify_text_density("A" * 500, 1000, 1000), "high_density")
        self.assertEqual(classify_text_density("title", 2000, 2000), "low_density")


if __name__ == "__main__":
    unittest.main()
