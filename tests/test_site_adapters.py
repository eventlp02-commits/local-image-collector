import unittest

from image_collector.adapters.huaban import HuabanAdapter
from image_collector.adapters.pinterest import PinterestAdapter


class SiteAdapterTests(unittest.TestCase):
    def test_pinterest_prefers_original_asset_url(self):
        html = '"https://i.pinimg.com/236x/aa/bb/image.jpg" "https://i.pinimg.com/originals/aa/bb/image.jpg"'
        urls = [item.url for item in PinterestAdapter().parse("https://www.pinterest.com/pin/1/", html)]
        self.assertEqual(urls, ["https://i.pinimg.com/originals/aa/bb/image.jpg"])

    def test_pinterest_promotes_resized_cdn_urls_to_originals(self):
        html = '"https://i.pinimg.com/474x/aa/bb/cc/aabbccddeeff.jpg"'

        urls = [item.url for item in PinterestAdapter().parse("https://www.pinterest.com/search/pins/?q=poster", html)]

        self.assertEqual(urls, ["https://i.pinimg.com/originals/aa/bb/cc/aabbccddeeff.jpg"])

    def test_huaban_removes_resize_transformation(self):
        html = '<img src="https://gd-hbimg.huaban.com/abc.jpg?x-oss-process=image/resize,w_520">'
        urls = [item.url for item in HuabanAdapter().parse("https://huaban.com/pins/1", html)]
        self.assertEqual(urls, ["https://gd-hbimg.huaban.com/abc.jpg"])


if __name__ == "__main__":
    unittest.main()
