import unittest

from scripts.remove_wix_post_link import ANCHOR_TEXT, TARGET_URL, all_text, other_link_urls, target_links
from scripts.restore_wix_post_link import PARAGRAPH_MARKER, live_anchor_tags, restore_link


class RestoreWixPostLinkTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "nodes": [
                {
                    "type": "PARAGRAPH",
                    "nodes": [
                        {"type": "TEXT", "textData": {"text": "שימור פוריות. " + PARAGRAPH_MARKER + " "}},
                        {"type": "TEXT", "textData": {"text": ANCHOR_TEXT}},
                        {"type": "TEXT", "textData": {"text": " סוף."}},
                    ],
                },
                {"type": "PARAGRAPH", "nodes": [{"type": "TEXT", "textData": {"text": ANCHOR_TEXT}}]},
                {
                    "type": "PARAGRAPH",
                    "nodes": [{"type": "TEXT", "textData": {"text": "משרד", "decorations": [
                        {"type": "LINK", "linkData": {"link": {"url": "https://www.health.gov.il/x"}}}]}}],
                },
            ]
        }

    def test_restores_followed_link_in_place(self):
        updated, changed = restore_link(self.document)
        self.assertTrue(changed)
        links = target_links(updated)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["link"]["url"], TARGET_URL)
        self.assertFalse(links[0]["link"]["rel"]["nofollow"])
        self.assertIn("decorations", updated["nodes"][0]["nodes"][1]["textData"])
        self.assertNotIn("decorations", updated["nodes"][1]["nodes"][0]["textData"])
        self.assertEqual(all_text(updated), all_text(self.document))
        self.assertEqual(other_link_urls(updated), other_link_urls(self.document))

    def test_is_idempotent(self):
        once, _ = restore_link(self.document)
        twice, changed = restore_link(once)
        self.assertFalse(changed)
        self.assertEqual(twice, once)

    def test_existing_nofollow_link_is_switched_to_followed(self):
        once, _ = restore_link(self.document)
        target_links(once)[0]["link"]["rel"] = {"nofollow": True}
        fixed, changed = restore_link(once)
        self.assertTrue(changed)
        self.assertFalse(target_links(fixed)[0]["link"]["rel"]["nofollow"])

    def test_splits_merged_anchor(self):
        merged = {"nodes": [{"type": "PARAGRAPH", "nodes": [
            {"_id": "m", "type": "TEXT", "textData": {"text": PARAGRAPH_MARKER + " " + ANCHOR_TEXT + " סוף."}}]}]}
        updated, changed = restore_link(merged)
        self.assertTrue(changed)
        self.assertEqual(all_text(updated), all_text(merged))
        self.assertEqual(target_links(updated)[0]["text"], ANCHOR_TEXT)
        self.assertEqual(len(updated["nodes"][0]["nodes"]), 3)

    def test_live_tag_parser(self):
        body = '<p><a href="https://baby-booom.co.il/" target="_blank" rel="noopener">x</a></p>'
        self.assertEqual(len(live_anchor_tags(body)), 1)


if __name__ == "__main__":
    unittest.main()
