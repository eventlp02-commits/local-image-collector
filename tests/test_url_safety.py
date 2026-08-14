import unittest
from unittest.mock import patch
from urllib.request import Request

from image_collector.url_safety import SafeRedirectHandler, UnsafeUrl, build_safe_opener, validate_public_url


class UrlSafetyTests(unittest.TestCase):
    def test_allows_public_http_url(self):
        result = validate_public_url("https://images.example.com/gallery", resolver=lambda host: ["93.184.216.34"])
        self.assertEqual(result, "https://images.example.com/gallery")

    def test_rejects_non_http_credentials_and_local_hosts(self):
        rejected = [
            "file:///etc/passwd",
            "ftp://example.com/a.jpg",
            "https://user:pass@example.com/private",
            "http://localhost:8000/",
            "http://127.0.0.1/a",
            "http://[::1]/a",
            "http://169.254.169.254/latest/meta-data/",
        ]
        for url in rejected:
            with self.subTest(url=url), self.assertRaises(UnsafeUrl):
                validate_public_url(url, resolver=lambda host: [host])

    def test_rejects_hostname_resolving_to_private_or_reserved_address(self):
        for address in ["10.0.0.1", "192.168.1.2", "172.16.4.2", "0.0.0.0", "203.0.113.10"]:
            with self.subTest(address=address), self.assertRaises(UnsafeUrl):
                validate_public_url("https://example.test/a", resolver=lambda host, value=address: [value])

    def test_rejects_unresolvable_host(self):
        with self.assertRaises(UnsafeUrl):
            validate_public_url("https://missing.test/a", resolver=lambda host: [])

    def test_redirect_handler_validates_destination_before_following(self):
        checked = []
        handler = SafeRedirectHandler(lambda url: checked.append(url) or url)
        with patch("urllib.request.HTTPRedirectHandler.redirect_request", return_value="redirected"):
            result = handler.redirect_request(Request("https://public.example/start"), None, 302, "Found", {},
                                              "https://public.example/next")
        self.assertEqual(result, "redirected")
        self.assertEqual(checked, ["https://public.example/next"])

    def test_safe_opener_validates_initial_url(self):
        with self.assertRaises(UnsafeUrl):
            build_safe_opener(lambda url: (_ for _ in ()).throw(UnsafeUrl("blocked"))).open(
                Request("http://127.0.0.1/private")
            )


if __name__ == "__main__":
    unittest.main()
