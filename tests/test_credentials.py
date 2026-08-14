import unittest

from image_collector.credentials import CredentialStore


class CredentialTests(unittest.TestCase):
    def test_memory_store_returns_secret_without_exposing_it_in_reference(self):
        store = CredentialStore(backend="memory")
        reference = store.set("xiaohongshu", "session=secret")
        self.assertNotIn("secret", reference)
        self.assertEqual(store.get(reference), "session=secret")
        store.delete(reference)
        self.assertEqual(store.get(reference), "")


if __name__ == "__main__":
    unittest.main()
