import unittest

from image_collector.renderer import BrowserRenderer, RendererUnavailable, should_render


class RendererTests(unittest.TestCase):
    def test_static_candidate_threshold_controls_fallback(self):
        self.assertFalse(should_render(False, 0, 4))
        self.assertTrue(should_render(True, 0, 4))
        self.assertTrue(should_render(True, 3, 4))
        self.assertFalse(should_render(True, 4, 4))

    def test_missing_all_playwright_runtimes_is_reported_without_importing_at_module_load(self):
        renderer = BrowserRenderer(
            importer=lambda: (_ for _ in ()).throw(ImportError("missing")),
            node_provider=lambda url, cookies, timeout: (_ for _ in ()).throw(RendererUnavailable("missing node")),
        )
        with self.assertRaises(RendererUnavailable):
            renderer.render("https://example.com", cookies="session=one")

    def test_renderer_contract_passes_cookie_to_provider(self):
        calls = []
        renderer = BrowserRenderer(provider=lambda url, cookies, timeout: calls.append((url, cookies, timeout)) or "<img src='a.jpg'>")
        html = renderer.render("https://example.com", cookies="session=one", timeout=12)
        self.assertIn("img", html)
        self.assertEqual(calls, [("https://example.com", "session=one", 12)])

    def test_python_import_failure_can_fall_back_to_node_renderer(self):
        calls = []

        def node_provider(url, cookies, timeout):
            calls.append((url, cookies, timeout))
            return "<main>rendered</main>"

        renderer = BrowserRenderer(
            importer=lambda: (_ for _ in ()).throw(ImportError("missing")),
            node_provider=node_provider,
        )

        self.assertEqual(renderer.render("https://example.com", cookies="sid=one", timeout=9), "<main>rendered</main>")
        self.assertEqual(calls, [("https://example.com", "sid=one", 9)])


if __name__ == "__main__":
    unittest.main()
