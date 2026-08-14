import unittest

from image_collector.models import ImageCandidate, JobConfig


class ModelTests(unittest.TestCase):
    def test_job_config_defaults_to_quiet_high_quality_mode(self):
        config = JobConfig(name="demo", target_count=10)
        self.assertEqual(config.quality_mode, "highest_available")
        self.assertEqual(config.run_mode, "background")
        self.assertEqual(config.max_workers, 8)

    def test_job_config_clamps_diversity_rotation_to_150_successes(self):
        config = JobConfig(name="diverse", diversity_enabled=True, keyword_rotation_size=999)
        self.assertTrue(config.diversity_enabled)
        self.assertEqual(config.keyword_rotation_size, 150)

    def test_job_config_validates_crawl_profile_and_robots(self):
        config = JobConfig(name="adaptive", crawl_profile="unknown", robots_txt_obey=True)
        self.assertEqual(config.crawl_profile, "balanced")
        self.assertTrue(config.robots_txt_obey)

    def test_candidate_normalizes_relative_urls(self):
        candidate = ImageCandidate.from_url("/assets/a.jpg", "https://example.test/page")
        self.assertEqual(candidate.url, "https://example.test/assets/a.jpg")


if __name__ == "__main__":
    unittest.main()
