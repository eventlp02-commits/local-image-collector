import unittest
from urllib.error import HTTPError

from image_collector.fetcher import AdaptiveThrottle, PageFetcher, RobotsPolicy


class _Headers:
    def __init__(self, content_type="text/plain"):
        self._content_type = content_type

    def get_content_type(self):
        return self._content_type


class _Response:
    def __init__(self, body, url="https://example.test/robots.txt"):
        self.body = body
        self.headers = _Headers()
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self, limit=-1):
        return self.body[:limit] if limit >= 0 else self.body

    def geturl(self):
        return self.url


class _Opener:
    def __init__(self, body):
        self.body = body
        self.calls = []

    def open(self, request, timeout=0):
        self.calls.append(request.full_url)
        return _Response(self.body)


class _RateLimitedOpener:
    def open(self, request, timeout=0):
        raise HTTPError(request.full_url, 429, "rate limited", {"Retry-After": "3"}, None)


class FetcherTests(unittest.TestCase):
    def test_adaptive_throttle_backs_off_then_recovers_per_domain(self):
        throttle = AdaptiveThrottle(profile="balanced")
        self.assertEqual(throttle.delay_for("images.example"), 0.1)
        throttle.observe("images.example", status=429, response_ms=200, retry_after="4")
        self.assertEqual(throttle.delay_for("images.example"), 4.0)
        self.assertEqual(throttle.delay_for("other.example"), 0.1)
        for _ in range(8):
            throttle.observe("images.example", status=200, response_ms=120)
        self.assertLess(throttle.delay_for("images.example"), 4.0)
        self.assertGreaterEqual(throttle.delay_for("images.example"), 0.1)

    def test_robots_policy_caches_rules_and_exposes_crawl_delay(self):
        opener = _Opener(b"User-agent: *\nDisallow: /private\nCrawl-delay: 2\n")
        policy = RobotsPolicy(opener=opener, url_validator=lambda url: url, enabled=True)
        self.assertTrue(policy.allowed("https://example.test/public"))
        self.assertFalse(policy.allowed("https://example.test/private/report"))
        self.assertEqual(policy.crawl_delay("https://example.test/public"), 2.0)
        self.assertEqual(opener.calls, ["https://example.test/robots.txt"])

    def test_disabled_robots_policy_never_fetches_rules(self):
        opener = _Opener(b"User-agent: *\nDisallow: /\n")
        policy = RobotsPolicy(opener=opener, url_validator=lambda url: url, enabled=False)
        self.assertTrue(policy.allowed("https://example.test/private"))
        self.assertEqual(opener.calls, [])

    def test_page_fetcher_teaches_throttle_from_http_error(self):
        throttle = AdaptiveThrottle("balanced")
        fetcher = PageFetcher(
            opener=_RateLimitedOpener(), throttle=throttle,
            url_validator=lambda url: url,
        )
        with self.assertRaises(HTTPError):
            fetcher.fetch("https://example.test/page")
        self.assertEqual(throttle.delay_for("example.test"), 3.0)


if __name__ == "__main__":
    unittest.main()
