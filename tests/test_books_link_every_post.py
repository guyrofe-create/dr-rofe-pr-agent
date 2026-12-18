import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from reputation_core.book_promotion import ensure_book_line, load_config  # noqa: E402
from social_publishers import linkedin  # noqa: E402
from social_publishers.common import linkable_urls  # noqa: E402

BOOKS = "https://guyrofe.com/https-guyrofe-com-books/"
ARTICLE = "https://guyrofe.com/ציסטה-בבלוטת-ברתולין-תסמינים/"
DISCLOSURE = "ד״ר גיא רופא אינו עוסק כיום ברפואה, אינו מקבל מטופלות ואינו מציע קביעת תורים."


class BooksLinkEveryPostTest(unittest.TestCase):
    def setUp(self):
        self.config = load_config()

    def test_books_page_is_the_owners_page(self):
        self.assertEqual(self.config["books_page_url"], BOOKS)

    def test_adds_books_line_when_missing(self):
        text = ensure_book_line("תוכן\n\nמאת ד״ר גיא רופא", "linkedin", self.config)
        self.assertIn(BOOKS + "?utm_source=linkedin", text)
        self.assertTrue(text.startswith("תוכן"))

    def test_keeps_existing_books_line_once(self):
        once = ensure_book_line("תוכן", "facebook", self.config)
        self.assertEqual(ensure_book_line(once, "facebook", self.config), once)
        self.assertEqual(once.count(BOOKS), 1)

    def test_hebrew_urls_become_fully_linkable(self):
        text = linkable_urls(f"קראו כאן: {ARTICLE}\n\nעוד: {BOOKS}?utm_source=linkedin&utm_medium=post")
        self.assertIn("https://guyrofe.com/%D7%A6%D7%99%D7%A1", text)
        self.assertIn(f"{BOOKS}?utm_source=linkedin&utm_medium=post", text)
        self.assertTrue(text.startswith("קראו כאן: "))
        url = text.split("קראו כאן: ", 1)[1].split()[0]
        self.assertTrue(url.isascii())

    def test_already_encoded_url_is_unchanged(self):
        encoded = "https://guyrofe.com/%D7%94%D7%99/"
        self.assertEqual(linkable_urls(encoded), encoded)

    def test_linkedin_commentary_has_books_line_and_encoded_article(self):
        text = linkedin.build_commentary("כותרת", "גוף הפוסט", ARTICLE, DISCLOSURE)
        self.assertIn(BOOKS + "?utm_source=linkedin&utm_medium=post&utm_campaign=books", text)
        self.assertNotIn("ציסטה-בבלוטת", text)
        self.assertTrue(text.rstrip().endswith(DISCLOSURE))
        self.assertLess(text.index(BOOKS), text.index("https://guyrofe.com/%D7"))

    def test_post_urn_from_link_or_urn(self):
        self.assertEqual(
            linkedin.post_urn("https://www.linkedin.com/feed/update/urn:li:share:7539580162854789120/"),
            "urn:li:share:7539580162854789120",
        )
        self.assertEqual(
            linkedin.post_urn("urn%3Ali%3Ashare%3A1"), "urn:li:share:1"
        )
        with self.assertRaises(ValueError):
            linkedin.post_urn("https://guyrofe.com/")

    def test_delete_falls_back_to_shares_endpoint(self):
        responses = [MagicMock(status_code=404, text="no"), MagicMock(status_code=204, text="")]
        with patch.dict(os.environ, {"LINKEDIN_ACCESS_TOKEN": "t"}), patch.object(
            linkedin.requests, "delete", side_effect=responses
        ) as delete:
            endpoint = linkedin.delete("urn:li:share:42")
        self.assertEqual(endpoint, "https://api.linkedin.com/v2/shares/42")
        self.assertIn("ugcPosts/urn%3Ali%3Ashare%3A42", delete.call_args_list[0][0][0])

    def test_delete_raises_when_nothing_deleted(self):
        with patch.dict(os.environ, {"LINKEDIN_ACCESS_TOKEN": "t"}), patch.object(
            linkedin.requests, "delete", return_value=MagicMock(status_code=403, text="denied")
        ):
            with self.assertRaises(RuntimeError):
                linkedin.delete("urn:li:share:42")


if __name__ == "__main__":
    unittest.main()
