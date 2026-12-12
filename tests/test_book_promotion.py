import os
import sys
import json
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from reputation_core.book_promotion import (  # noqa: E402
    load_config,
    render_book_box_html,
    render_book_line,
    select_book_box,
)
from reputation_core.platform_content import build_platform_variants  # noqa: E402
from prepare_approval_bundle import _pinterest_description  # noqa: E402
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

    def test_every_site_gets_a_box_on_every_topic(self):
        for site in (
            "GUYROFE_COM",
            "DRGUYROFE_CO_IL",
            "DRGUYROFE_COM",
            "GUYROFE_WIX_MEDIA_ARCHIVE",
        ):
            self.assertEqual(select_book_box(PREGNANCY, site, self.config), "pregnancy")
            self.assertEqual(select_book_box(GENERAL, site, self.config), "general")

    def test_unknown_site_gets_no_box(self):
        self.assertIsNone(select_book_box(PREGNANCY, "SOME_OTHER_SITE", self.config))

    def test_every_platform_gets_a_tagged_book_line(self):
        for platform in ("facebook", "linkedin", "blogger", "pinterest", "google_business"):
            line = render_book_line(platform, self.config)
            self.assertIn(f"utm_source={platform}", line)
            self.assertIn("https://guyrofe.com/https-guyrofe-com-books/?", line)
            self.assertIn("utm_campaign=books", line)
            self.assertEqual(enforce_publication_policy(line), line)
        self.assertEqual(render_book_line("tiktok", self.config), "")
        self.assertEqual(render_book_line("facebook", {**self.config, "enabled": False}), "")

    def test_platform_variants_carry_the_book_line(self):
        lines = {
            p: render_book_line(p, self.config)
            for p in ("facebook", "linkedin", "google_business")
        }
        lines["blogger"] = render_book_box_html("general", self.config, "blogger")
        long_text = PREGNANCY + ("משפט ארוך נוסף על בדיקות בהריון ועל מה שחשוב לדעת. " * 40)
        variants = build_platform_variants(
            "בדיקות בשליש הראשון", long_text, "https://guyrofe.com/x/", book_lines=lines
        )
        self.assertTrue(variants["facebook"].endswith(lines["facebook"]))
        self.assertTrue(variants["linkedin"].endswith(lines["linkedin"]))
        self.assertIn("utm_source=blogger", variants["blogger"])
        summary = variants["google_business"]["summary"]
        self.assertLessEqual(len(summary), 700)
        self.assertIn(lines["google_business"], summary)
        self.assertTrue(summary.endswith(variants["disclosure"]))

    def test_variants_unchanged_without_book_lines(self):
        a = build_platform_variants("כותרת", PREGNANCY, "https://guyrofe.com/x/")
        self.assertNotIn("bookpod", json.dumps(a, ensure_ascii=False))

    def test_pinterest_final_caption_keeps_credit_and_book_line(self):
        from social_publishers.common import shorten_for_social

        line = render_book_line("pinterest", self.config)
        title = "כותרת של סיכה שיכולה להיות די ארוכה לפעמים"
        url = "https://guyrofe.com/some-article-slug/"
        disclosure = "ד״ר גיא רופא אינו עוסק כיום ברפואה, אינו מקבל מטופלות ואינו מציע קביעת תורים."
        description = _pinterest_description(
            "א" * 600, line, "Jane Example, CC BY 4.0",
            title=title, url=url, disclosure=disclosure,
        )
        caption = shorten_for_social(title, url, max_len=500, body=description, footer=disclosure)
        self.assertLessEqual(len(caption), 500)
        self.assertIn(line, caption)
        self.assertIn("קרדיט תמונה: Jane Example, CC BY 4.0", caption)

    def test_pinterest_drops_book_line_before_credit_when_no_room(self):
        line = render_book_line("pinterest", self.config)
        description = _pinterest_description(
            "טקסט", line, "Jane Example, CC BY 4.0",
            title="כ" * 100, url="https://guyrofe.com/" + "x" * 60 + "/",
            disclosure="ד" * 150,
        )
        self.assertNotIn(line, description)
        self.assertIn("Jane Example, CC BY 4.0", description)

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
