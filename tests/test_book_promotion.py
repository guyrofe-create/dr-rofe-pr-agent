import os
import sys
import json
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from reputation_core.book_promotion import (  # noqa: E402
    load_config,
    render_book_box_html,
    select_book_box,
)
from publication_policy import enforce_publication_policy  # noqa: E402
from campaign_run import article_html_with_related_links  # noqa: E402


PREGNANCY = (
    "# בדיקות בשליש הראשון\n\n"
    "בשליש הראשון של ההריון מבצעים שקיפות עורפית. "
    "בהריון תקין רוב הבדיקות תקינות, והלידה רחוקה.\n"
)
FERTILITY = (
    "# מה זה AMH\n\n"
    "בדיקת AMH משמשת להערכת רזרבה שחלתית לפני טיפולי פוריות ו-IVF. "
    "היא לא מנבאת לבדה את הסיכוי להרות או להריון.\n"
)
GENERAL = "# מהי ברונכיאקטזיס\n\nמחלה כרונית של דרכי הנשימה.\n"


class BookPromotionTest(unittest.TestCase):
    def setUp(self):
        self.config = load_config()

    def test_selects_box_by_topic(self):
        self.assertEqual(select_book_box(PREGNANCY, "GUYROFE_COM", self.config), "pregnancy")
        self.assertEqual(select_book_box(FERTILITY, "GUYROFE_COM", self.config), "fertility")
        self.assertEqual(select_book_box(GENERAL, "GUYROFE_COM", self.config), "general")

    def test_other_sites_get_no_box(self):
        self.assertIsNone(select_book_box(PREGNANCY, "DRGUYROFE_CO_IL", self.config))
        self.assertIsNone(select_book_box(PREGNANCY, "DRGUYROFE_COM", self.config))

    def test_disabled_config_gives_no_box(self):
        config = {**self.config, "enabled": False}
        self.assertIsNone(select_book_box(PREGNANCY, "GUYROFE_COM", config))

    def test_words_inside_other_words_do_not_count(self):
        text = "# כותרת\n\nהוא עבר במהרה לשלישי בשבוע.\n"
        self.assertEqual(select_book_box(text, "GUYROFE_COM", self.config), "general")

    def test_boxes_pass_publication_policy_and_have_no_dashes(self):
        for key in ("pregnancy", "fertility", "general"):
            box = render_book_box_html(key, self.config)
            enforce_publication_policy(box)
            self.assertNotIn("—", box)
            self.assertNotIn("–", box)
            self.assertIn("utm_campaign=books", box)
            self.assertIn('dir="rtl"', box)

    def test_box_sits_before_author_disclosure(self):
        content = PREGNANCY + "\n## על המחבר\n\nד״ר גיא רופא.\n"
        rendered = article_html_with_related_links(
            content, None, render_book_box_html("pregnancy", self.config)
        )
        self.assertLess(
            rendered.index("book-box-pregnancy"),
            rendered.index('class="author-disclosure"'),
        )

    def test_no_box_keeps_previous_output(self):
        content = PREGNANCY + "\n## על המחבר\n\nד״ר גיא רופא.\n"
        self.assertEqual(
            article_html_with_related_links(content),
            article_html_with_related_links(content, None, None),
        )
        self.assertNotIn("book-box", article_html_with_related_links(content))

    def test_publication_uses_frozen_box_not_current_config(self):
        # The approved payload carries the rendered box; a later config change
        # must not alter what gets published under that approval.
        content = PREGNANCY + "\n## על המחבר\n\nד״ר גיא רופא.\n"
        frozen = render_book_box_html("pregnancy", self.config)
        changed = json.loads(json.dumps(self.config))
        changed["books"]["pregnancy"]["title"] = "כותרת אחרת לגמרי"
        with patch("reputation_core.book_promotion.load_config", return_value=changed):
            rendered = article_html_with_related_links(content, None, frozen)
        self.assertIn(frozen, rendered)
        self.assertNotIn("כותרת אחרת לגמרי", rendered)


if __name__ == "__main__":
    unittest.main()
