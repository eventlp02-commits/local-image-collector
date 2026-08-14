import unittest

from image_collector.cli import build_parser


class CliTests(unittest.TestCase):
    def test_cli_exposes_background_job_and_report_commands(self):
        parser = build_parser()
        self.assertEqual(
            parser.parse_args(["job-create", "--name", "x", "--url", "https://x.test"]).command,
            "job-create",
        )
        self.assertEqual(
            parser.parse_args(["report", "--json"]).command,
            "report",
        )

    def test_cli_accepts_url_file_and_quality_constraints(self):
        args = build_parser().parse_args([
            "job-create", "--name", "x", "--url-file", "urls.txt",
            "--min-width", "1200", "--min-height", "800",
        ])
        self.assertEqual(args.url_file, "urls.txt")
        self.assertEqual((args.min_width, args.min_height), (1200, 800))

    def test_cli_exposes_asset_search_and_site_report(self):
        parser = build_parser()
        self.assertEqual(parser.parse_args(["asset-search", "--tag", "中文"]).command, "asset-search")
        self.assertEqual(parser.parse_args(["site-report"]).command, "site-report")

    def test_status_accepts_json_output(self):
        args = build_parser().parse_args(["status", "3", "--json"])
        self.assertTrue(args.json)

    def test_cli_accepts_universal_policy_and_crawl_controls(self):
        args = build_parser().parse_args([
            "job-create", "--name", "x", "--url", "https://x.test",
            "--requirement", "editorial illustration", "--image-type", "illustration",
            "--orientation", "portrait", "--format", "png", "--max-pages", "40",
            "--max-depth", "2", "--browser-fallback",
        ])
        self.assertEqual(args.requirement, "editorial illustration")
        self.assertEqual(args.image_type, "illustration")
        self.assertEqual(args.orientation, "portrait")
        self.assertEqual(args.format, ["png"])
        self.assertEqual((args.max_pages, args.max_depth), (40, 2))
        self.assertTrue(args.browser_fallback)

    def test_cli_accepts_adaptive_profile_and_robots(self):
        args = build_parser().parse_args([
            "job-create", "--name", "x", "--url", "https://x.test",
            "--crawl-profile", "polite", "--robots",
        ])
        self.assertEqual(args.crawl_profile, "polite")
        self.assertTrue(args.robots)

    def test_cli_keeps_dimensions_inferred_from_requirement_when_flags_are_omitted(self):
        args = build_parser().parse_args([
            "job-create", "--name", "x", "--url", "https://x.test",
            "--requirement", "信息图，至少 1200x1800",
        ])
        self.assertEqual((args.min_width, args.min_height), (0, 0))


if __name__ == "__main__":
    unittest.main()
