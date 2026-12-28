import unittest

from scripts.remove_wix_post_link import (
    ANCHOR_TEXT,
    TARGET_URL,
    all_text,
    other_link_urls,
    remove_link,
    target_links,
)


def _link(url, text, extra=None):
    decorations = [{"type": "LINK", "linkData": {"link": {"url": url, "target": "BLANK", "rel": {"nofollow": True}}}}]
    decorations += extra or []
    return {"_id": "a", "type": "TEXT", "textData": {"text": text, "decorations": decorations}}


class RemoveWixPostLinkTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "nodes": [
                {
                    "type": "PARAGRAPH",
                    "nodes": [
                        {"type": "TEXT", "textData": {"text": "לפני "}},
                        _link(TARGET_URL, ANCHOR_TEXT),
                        {"type": "TEXT", "textData": {"text": " אחרי."}},
                    ],
                },
                {"type": "PARAGRAPH", "nodes": [_link("https://www.health.gov.il/x", "משרד הבריאות")]},
                {"type": "IMAGE", "imageData": {"image": {"src": {"id": "keep"}}}},
            ],
            "metadata": {"version": 1},
        }

    def test_removes_only_target_link_and_keeps_text(self):
        updated, changed = remove_link(self.document)
        self.assertTrue(changed)
        self.assertEqual(target_links(updated), [])
        self.assertEqual(all_text(updated), all_text(self.document))
        self.assertEqual(other_link_urls(updated), ["https://www.health.gov.il/x"])
        self.assertEqual(updated["nodes"][1:], self.document["nodes"][1:])
        self.assertNotIn("decorations", updated["nodes"][0]["nodes"][1]["textData"])

    def test_keeps_other_decorations_on_anchor(self):
        bold = {"type": "BOLD", "fontWeightValue": 700}
        self.document["nodes"][0]["nodes"][1] = _link(TARGET_URL, ANCHOR_TEXT, [bold])
        updated, _ = remove_link(self.document)
        self.assertEqual(updated["nodes"][0]["nodes"][1]["textData"]["decorations"], [bold])

    def test_is_idempotent(self):
        once, _ = remove_link(self.document)
        twice, changed = remove_link(once)
        self.assertFalse(changed)
        self.assertEqual(twice, once)

    def test_unexpected_anchor_fails_closed(self):
        self.document["nodes"][0]["nodes"][1] = _link(TARGET_URL, "טקסט אחר")
        with self.assertRaisesRegex(RuntimeError, "unexpected anchor"):
            remove_link(self.document)


if __name__ == "__main__":
    unittest.main()
