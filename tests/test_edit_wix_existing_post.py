import unittest

from scripts.edit_wix_existing_post import (
    ANCHOR_TEXT,
    INSERT_AFTER,
    TARGET_URL,
    _target_links,
    insert_once,
)


class WixExistingPostEditTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "nodes": [
                {
                    "type": "PARAGRAPH",
                    "nodes": [{"type": "TEXT", "textData": {"text": INSERT_AFTER + " כאשר יהיה נכון."}}],
                },
                {
                    "type": "IMAGE",
                    "imageData": {"image": {"src": {"id": "preserve-me"}}},
                },
            ],
            "metadata": {"version": 1},
        }

    def test_inserts_nofollow_link_and_preserves_existing_nodes(self):
        updated, changed = insert_once(self.document)
        self.assertTrue(changed)
        self.assertEqual(updated["nodes"][0], self.document["nodes"][0])
        self.assertEqual(updated["nodes"][2], self.document["nodes"][1])
        links = _target_links(updated)
        self.assertEqual(links[0]["text"], ANCHOR_TEXT)
        self.assertEqual(links[0]["link"]["url"], TARGET_URL)
        self.assertTrue(links[0]["link"]["rel"]["nofollow"])

    def test_is_idempotent(self):
        once, _ = insert_once(self.document)
        twice, changed = insert_once(once)
        self.assertFalse(changed)
        self.assertEqual(twice, once)

    def test_missing_marker_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "found 0"):
            insert_once({"nodes": []})


if __name__ == "__main__":
    unittest.main()
