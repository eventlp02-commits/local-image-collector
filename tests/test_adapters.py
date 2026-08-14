import unittest

from image_collector.adapters.generic import GenericHtmlAdapter
from image_collector.adapters.xiaohongshu import XiaohongshuAdapter


class AdapterTests(unittest.TestCase):
    def test_generic_adapter_prefers_srcset_largest_candidate_and_og_image(self):
        html = """
        <meta property="og:image" content="/large/og.jpg">
        <img src="/small/a.jpg" srcset="/small/a.jpg 400w, /large/a.jpg 1600w">
        """
        urls = [candidate.url for candidate in GenericHtmlAdapter().parse(
            "https://example.test/page", html
        )]
        self.assertEqual(urls[:2], [
            "https://example.test/large/og.jpg",
            "https://example.test/large/a.jpg",
        ])

    def test_generic_adapter_uses_domain_as_site_and_drops_lower_srcset_variants(self):
        adapter = GenericHtmlAdapter()
        html = '<img src="/thumb.jpg" srcset="/thumb.jpg 200w, /original.jpg 1800w">'
        source = adapter.discover("https://gallery.example/page", html)
        urls = [candidate.url for candidate in adapter.parse(source.source_url, html)]
        self.assertEqual(source.site, "gallery.example")
        self.assertEqual(urls, ["https://gallery.example/original.jpg"])

    def test_adapters_expose_health_check(self):
        result = GenericHtmlAdapter().health_check("https://example.test")
        self.assertIn("reachable", result)

    def test_generic_adapter_extracts_picture_lazy_css_and_metadata(self):
        html = """
        <picture><source srcset="/hero-800.webp 800w, /hero-2400.webp 2400w"></picture>
        <img data-srcset="/card-400.jpg 400w, /card-1600.jpg 1600w" alt="Editorial illustration" title="Museum poster">
        <div style="background-image: url('/background.png')"></div>
        """
        candidates = GenericHtmlAdapter().parse("https://gallery.example/work/1", html)
        by_url = {candidate.url: candidate for candidate in candidates}
        self.assertIn("https://gallery.example/hero-2400.webp", by_url)
        self.assertIn("https://gallery.example/card-1600.jpg", by_url)
        self.assertIn("https://gallery.example/background.png", by_url)
        self.assertEqual(by_url["https://gallery.example/card-1600.jpg"].metadata["alt"], "Editorial illustration")
        self.assertEqual(by_url["https://gallery.example/card-1600.jpg"].metadata["title"], "Museum poster")

    def test_generic_adapter_extracts_canonical_links_and_inline_json_images(self):
        html = """
        <link rel="canonical" href="https://gallery.example/canonical">
        <a href="/page/2">Next</a><a href="https://other.example/no">External</a>
        <script>window.DATA = {"originalUrl":"https:\\/\\/cdn.example.com\\/original.jpg"};</script>
        """
        adapter = GenericHtmlAdapter()
        source = adapter.discover("https://gallery.example/page/1", html)
        urls = [candidate.url for candidate in adapter.parse(source.source_url, html)]
        self.assertEqual(source.canonical_url, "https://gallery.example/canonical")
        self.assertIn("https://cdn.example.com/original.jpg", urls)
        self.assertEqual(adapter.links(source.source_url, html), [
            "https://gallery.example/page/2",
            "https://other.example/no",
        ])

    def test_xiaohongshu_adapter_decodes_escaped_canonical_url(self):
        page = '<link rel="canonical" href="https://www.xiaohongshu.com/explore/1?x=1&amp;y=2">'

        source = XiaohongshuAdapter().discover("https://www.xiaohongshu.com/explore/1", page)

        self.assertEqual(source.canonical_url, "https://www.xiaohongshu.com/explore/1?x=1&y=2")

    def test_xiaohongshu_adapter_decodes_escaped_image_url(self):
        page = '<script>{"image":"https://sns-img-qc.xhscdn.com/a.jpg?x=1&amp;y=2"}</script>'

        urls = [candidate.url for candidate in XiaohongshuAdapter().parse(
            "https://www.xiaohongshu.com/explore/1", page
        )]

        self.assertIn("https://sns-img-qc.xhscdn.com/a.jpg?x=1&y=2", urls)


if __name__ == "__main__":
    unittest.main()
