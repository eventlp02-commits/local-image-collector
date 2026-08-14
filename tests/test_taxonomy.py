import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from image_collector.catalog import Catalog


class TaxonomyTests(unittest.TestCase):
    def test_edit_asset_and_merge_then_delete_tag_preserves_file(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            asset_id, _ = catalog.upsert_asset("abc", "/tmp/original.jpg", "image/jpeg", 1200, 800, 10)
            old_tag = catalog.add_tag("旧标签")
            new_tag = catalog.add_tag("新标签")
            catalog.assign_tag(asset_id, old_tag)
            catalog.edit_asset(asset_id, quality_status="approved")
            catalog.merge_tag("旧标签", "新标签")
            catalog.delete_tag("新标签")
            asset = catalog.find_asset("abc")
            self.assertEqual(asset["local_path"], "/tmp/original.jpg")
            self.assertEqual(catalog.connection.execute("SELECT COUNT(*) AS n FROM asset_tags").fetchone()["n"], 0)

    def test_rules_are_persisted_and_can_be_disabled(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            rule_id = catalog.add_rule("bilingual", {"when": {"keyword_contains": "双语"}, "tags": ["中英"]})
            self.assertEqual(catalog.list_rules()[0]["id"], rule_id)
            catalog.set_rule_enabled(rule_id, False)
            self.assertFalse(catalog.list_rules()[0]["enabled"])


if __name__ == "__main__":
    unittest.main()
