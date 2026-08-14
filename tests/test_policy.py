import unittest

from image_collector.policy import CollectionPolicy, compile_policy


class PolicyTests(unittest.TestCase):
    def test_compiles_chinese_infographic_requirements(self):
        policy = compile_policy("中文和英文高密度信息图，竖版，排除水印，至少 1200x1800")
        self.assertEqual(policy.image_type, "infographic")
        self.assertEqual(policy.orientation, "portrait")
        self.assertEqual((policy.min_width, policy.min_height), (1200, 1800))
        self.assertIn("水印", policy.exclude_terms)
        self.assertEqual(policy.text_density, "high")
        self.assertEqual(policy.languages, ["zh", "en"])

    def test_compiles_english_portrait_and_formats(self):
        policy = compile_policy("portrait photography, landscape, JPG and PNG only, no logo")
        self.assertEqual(policy.image_type, "portrait")
        self.assertEqual(policy.orientation, "landscape")
        self.assertEqual(policy.formats, ["jpeg", "png"])
        self.assertIn("logo", policy.exclude_terms)

    def test_explicit_values_override_inferred_requirements_and_clamp_bounds(self):
        policy = compile_policy(
            "illustration, 800x600",
            {"image_type": "general", "min_width": 1600, "max_pages": 9999, "max_depth": 99},
        )
        self.assertEqual(policy.image_type, "general")
        self.assertEqual(policy.min_width, 1600)
        self.assertEqual(policy.min_height, 600)
        self.assertEqual(policy.max_pages, 500)
        self.assertEqual(policy.max_depth, 5)

    def test_policy_round_trips_to_job_config_fields(self):
        policy = CollectionPolicy(requirement="editorial illustration", include_terms=["editorial"])
        values = policy.to_config()
        self.assertEqual(values["requirement"], "editorial illustration")
        self.assertEqual(values["include_terms"], ["editorial"])

    def test_infers_social_cover_style_profile(self):
        policy = compile_policy("小红书 vlog 封面，竖版")

        self.assertEqual(policy.style_profile, "social-vlog-cover")


if __name__ == "__main__":
    unittest.main()
