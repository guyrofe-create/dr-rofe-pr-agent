import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from editorial_artifacts import (  # noqa: E402
    has_pipeline_jargon,
    find_editorial_artifacts,
    is_editorial_artifact,
    strip_editorial_artifacts,
)
from publication_policy import enforce_publication_policy  # noqa: E402
import remove_editorial_artifacts as cleanup  # noqa: E402


class DetectionTests(unittest.TestCase):
    def test_review_and_draft_notes_are_detected(self):
        for text in (
            "כל טענה רפואית מחייבת בדיקת רופא וביקורת אנושית לפני פרסום.",
            "הטיוטה נועדה למידע כללי בלבד.",
            "טיוטה זו מיועדת למידע כללי בלבד.",
            "כל טענה רפואית וכל נוסח המיועד לפרסום מחייבים ביקורת.",
        ):
            self.assertTrue(is_editorial_artifact(text), text)

    def test_ordinary_medical_text_passes(self):
        for text in (
            "טיוטת הנחיה של FDA פורסמה בשנה שעברה.",
            "כל החלטה טיפולית מחייבת בדיקת רופא והתאמה למקרה הפרטני.",
            "המידע במאמר הוא מידע רפואי כללי בלבד ואינו מחליף ייעוץ רפואי אישי.",
        ):
            self.assertFalse(is_editorial_artifact(text), text)

    def test_publication_policy_blocks_notes(self):
        with self.assertRaises(ValueError):
            enforce_publication_policy("מאמר. כל טענה רפואית מחייבת ביקורת לפני פרסום.")


class StripTests(unittest.TestCase):
    def test_keeps_disclaimer_and_drops_review_clause(self):
        text = (
            "> **הבהרה רפואית:** המאמר מספק מידע כללי בלבד, אינו מהווה אבחון, "
            "ומחייב ביקורת של רופא מוסמך לפני פרסום.\n"
        )
        self.assertEqual(
            strip_editorial_artifacts(text),
            "> **הבהרה רפואית:** המאמר מספק מידע כללי בלבד, אינו מהווה אבחון.\n",
        )

    def test_renames_draft_with_matching_grammar(self):
        self.assertEqual(
            strip_editorial_artifacts("*טיוטה זו מיועדת למידע כללי בלבד ואינה תחליף לאבחון.*"),
            "*מאמר זה מיועד למידע כללי בלבד ואינו תחליף לאבחון.*",
        )

    def test_drops_pure_review_sentence_and_keeps_closing_marker(self):
        text = "*מאמר זה נועד למידע כללי בלבד.\nכל טענה רפואית מחייבת ביקורת אנושית לפני פרסום.*\n"
        self.assertEqual(strip_editorial_artifacts(text), "*מאמר זה נועד למידע כללי בלבד.*\n")
        self.assertEqual(find_editorial_artifacts(strip_editorial_artifacts(text)), [])


class ManifestTests(unittest.TestCase):
    def test_manifest_rewrites_leave_no_notes(self):
        manifest = cleanup.load_manifest()
        self.assertTrue(manifest["articles"])
        for article in manifest["articles"]:
            self.assertIn(article["site_key"], cleanup.SITE_KEYS)
            for edit in article["edits"]:
                self.assertTrue(
                    is_editorial_artifact(edit["old"]) or has_pipeline_jargon(edit["old"]),
                    edit["old"],
                )
                self.assertFalse(is_editorial_artifact(edit["new"]), edit["new"])


class FakeWordPress:
    def __init__(self, raw):
        self.post = {"id": 7, "content": {"raw": raw}}
        self.writes = []

    def get(self, slug):
        return json.loads(json.dumps(self.post))

    body = staticmethod(cleanup.WordPressSite.body)

    def plan(self, post, edits):
        updated, results = cleanup.apply_edits_to_text(self.body(post), edits)
        return cleanup.tidy_html(updated), results

    def write(self, post, updated):
        self.writes.append(updated)
        self.post["content"]["raw"] = updated


class RunnerTests(unittest.TestCase):
    MANIFEST = {
        "articles": [
            {
                "site_key": "DRGUYROFE_CO_IL",
                "url": "https://example.test/a/",
                "slug": "a",
                "edits": [
                    {"old": "המאמר מספק מידע כללי בלבד ומחייב ביקורת לפני פרסום.", "new": "המאמר מספק מידע כללי בלבד."},
                    {"old": "כל טענה רפואית מחייבת ביקורת לפני פרסום.", "new": ""},
                ],
            }
        ]
    }
    RAW = "<p>גוף.</p>\n<p><em>המאמר מספק מידע כללי בלבד ומחייב ביקורת לפני פרסום. כל טענה רפואית מחייבת ביקורת לפני פרסום.</em></p>"

    def test_check_only_writes_nothing(self, tmp=Path("/tmp/editorial-test-check")):
        client = FakeWordPress(self.RAW)
        report = cleanup.run("DRGUYROFE_CO_IL", apply=False, receipts_dir=tmp, manifest=self.MANIFEST, client=client)
        self.assertEqual(client.writes, [])
        self.assertEqual(report["summary"]["ready"], 1)

    def test_apply_changes_exact_sentences_and_keeps_backup(self, tmp=Path("/tmp/editorial-test-apply")):
        client = FakeWordPress(self.RAW)
        report = cleanup.run("DRGUYROFE_CO_IL", apply=True, receipts_dir=tmp, manifest=self.MANIFEST, client=client)
        self.assertEqual(report["summary"]["applied"], 1)
        self.assertEqual(client.post["content"]["raw"], "<p>גוף.</p>\n<p><em>המאמר מספק מידע כללי בלבד.</em></p>")
        self.assertTrue((tmp / "backup-7.json").exists())

    def test_mismatch_is_not_applied(self, tmp=Path("/tmp/editorial-test-mismatch")):
        client = FakeWordPress("<p>טקסט אחר לגמרי.</p>")
        report = cleanup.run("DRGUYROFE_CO_IL", apply=True, receipts_dir=tmp, manifest=self.MANIFEST, client=client)
        self.assertEqual(client.writes, [])
        self.assertEqual(report["summary"]["not_ready"], 1)

    def test_apply_requires_site_confirmation(self):
        self.assertEqual(cleanup.confirmation_phrase("GUYROFE_COM"), "REMOVE-EDITORIAL-NOTES-GUYROFE_COM")


class WixTests(unittest.TestCase):
    def test_rich_content_edit_and_empty_paragraph_removed(self):
        doc = {"nodes": [
            {"type": "PARAGRAPH", "nodes": [{"type": "TEXT", "textData": {"text": "גוף."}}]},
            {"type": "PARAGRAPH", "nodes": [{"type": "TEXT", "textData": {"text": "כל טענה רפואית מחייבת ביקורת לפני פרסום."}}]},
        ]}
        updated, results = cleanup.apply_edits_to_rich_content(doc, [{"old": "כל טענה רפואית מחייבת ביקורת לפני פרסום.", "new": ""}])
        self.assertEqual(results[0]["state"], "applied")
        self.assertEqual(len(updated["nodes"]), 1)
        self.assertEqual(len(doc["nodes"]), 2)


class NewsNoteTests(unittest.TestCase):
    def test_news_role_notes_are_detected(self):
        for text in (
            "זהו קישור עריכתי לכתבה שעליה מבוסס הדיון, לא מקור רפואי.",
            "**כתבה נבדקת לצורך הדיון העריכתי, שאינה משמשת מקור רפואי:** [ynet](https://www.ynet.co.il/x)",
            "הכתבה היא מושא הניתוח בלבד ואינה משמשת מקור רפואי.",
            "[כתבת ynet הנבדקת על עזיבת רופאים](https://www.ynet.co.il/y)",
        ):
            self.assertTrue(is_editorial_artifact(text), text)

    def test_tested_population_wording_passes(self):
        for text in (
            "ככל שהמחלה פחות שכיחה באוכלוסייה הנבדקת, תוצאה שלילית מרגיעה יותר.",
            "שיעור האירועים ללא ההתערבות הנבדקת.",
            "גיל הנבדקת ותרופות הורמונליות משפיעים על התוצאה.",
        ):
            self.assertFalse(is_editorial_artifact(text), text)

    def test_strip_keeps_news_link_and_drops_note(self):
        text = (
            "[הכתבה הנבדקת על מי שפיר](https://www.ynet.co.il/a) מציגה שתי פעולות. "
            "זהו קישור עריכתי לכתבה, לא מקור רפואי.\n\n"
            "**כתבה נבדקת לצורך הדיון העריכתי, שאינה משמשת מקור רפואי:** "
            "[ynet](https://www.ynet.co.il/a)\n"
        )
        cleaned = strip_editorial_artifacts(text)
        self.assertIn("[הכתבה על מי שפיר](https://www.ynet.co.il/a) מציגה שתי פעולות.", cleaned)
        self.assertEqual(find_editorial_artifacts(cleaned), [])


class LabelledNoteTests(unittest.TestCase):
    LINE = (
        "**כתבה נבדקת לצורך הדיון העריכתי, שאינה משמשת מקור רפואי:** "
        "[ynet](https://www.ynet.co.il/a)"
    )

    def test_labelled_note_is_found(self):
        self.assertTrue(find_editorial_artifacts("פתיחה.\n\n" + self.LINE + "\n"))

    def test_publication_policy_blocks_labelled_note(self):
        with self.assertRaises(ValueError):
            enforce_publication_policy("פתיחה של המאמר.\n\n" + self.LINE + "\n")


class CaveatAndProcessNoteTests(unittest.TestCase):
    def test_reader_caveats_pass(self):
        for text in (
            "לבסוף, הכתבה הנבחנת היא תוכן ממומן ולא הנחיה רפואית או מאמר שעבר ביקורת עמיתים.",
            "עובדה זו אינה מבטלת כל מידע המופיע בה, אך מחייבת להתייחס אליה כנקודת מוצא לבדיקת הטענות.",
            "פוסט ברשת החברתית אינו מקור רפואי אמין.",
            "הנתונים מוצגים כטענות שפורסמו בכתבה ולא כממצאים שאומתו באופן עצמאי.",
        ):
            self.assertFalse(is_editorial_artifact(text), text)

    def test_process_notes_are_found(self):
        for text in (
            "הקישור הקודם למאמר באתר כתב העת הוסר במפורש, משום שהדומיין אינו נכלל ברשימת המקורות המאושרים.",
            "לאחר בקרת המקורות, הוסר הייחוס לעמוד החדשות.",
            "המסמך שנכלל בגרסה קודמת של המאמר הוסר לחלוטין.",
            "הכתבה משמשת כאן להצגת המקרה החדשותי בלבד.",
            "היא משמשת כאן נקודת מוצא לניתוח הכותרת בלבד, לא מקור רפואי.",
        ):
            self.assertTrue(is_editorial_artifact(text), text)

    def test_medical_removal_and_guideline_versions_pass(self):
        for text in (
            "הגידול הוסר לחלוטין בניתוח, אך נדרש מעקב קבוע.",
            "בגרסה הקודמת של ההנחיה הומלץ על בדיקה שנתית.",
            "התרופה משמשת כאן בעיקר לטיפול בכאב בלבד.",
        ):
            self.assertFalse(is_editorial_artifact(text), text)
            self.assertEqual(strip_editorial_artifacts(text + "\n"), text + "\n")

    def test_blogger_html_note_is_removed(self):
        from editorial_artifacts import strip_editorial_artifacts_html

        html = (
            "<p>פתיחה של המאמר. הכתבה היא מושא הניתוח בלבד ואינה משמשת מקור רפואי.</p>"
            "<p>הקישור הקודם הוסר במפורש.</p><p>המשך.</p>"
        )
        self.assertEqual(strip_editorial_artifacts_html(html), "<p>פתיחה של המאמר.</p><p>המשך.</p>")

    def test_jargon_is_rewritten_and_caveat_kept(self):
        text = (
            "מאחר שלא אותר במסגרת המקורות המותרים פרסום מלא של המחקר באתר מוסדי מאושר, "
            "הנתונים מוצגים כטענות שפורסמו בכתבה.\n"
        )
        self.assertEqual(
            strip_editorial_artifacts(text),
            "מאחר שלא אותר פרסום מלא של המחקר באתר מוסדי, הנתונים מוצגים כטענות שפורסמו בכתבה.\n",
        )

    def test_publication_removes_a_note_instead_of_stopping(self):
        from publication_policy import prepare_for_publication

        text = "פתיחה של המאמר. הכתבה היא מושא הניתוח בלבד ואינה משמשת מקור רפואי. המשך המאמר."
        self.assertEqual(prepare_for_publication(text), "פתיחה של המאמר. המשך המאמר.")

    def test_publication_still_refuses_an_appointment_invitation(self):
        from publication_policy import prepare_for_publication

        with self.assertRaises(ValueError):
            prepare_for_publication("לקביעת תור צרו קשר")


if __name__ == "__main__":
    unittest.main()


class WordPressRouteFallbackTests(unittest.TestCase):
    def test_non_json_answer_falls_back_to_rest_route(self):
        class Resp:
            def __init__(self, status, body):
                self.status_code, self._body = status, body

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError(self.status_code)

            def json(self):
                if self._body is None:
                    raise ValueError("not json")
                return self._body

        calls = []

        class Session:
            def get(self, url, **kwargs):
                calls.append((url, kwargs["params"]))
                return Resp(200, None) if len(calls) == 1 else Resp(200, [{"id": 7}])

        import os
        os.environ["WP_TEST_USER"], os.environ["WP_TEST_PASS"] = "u", "p"
        site = cleanup.WordPressSite(
            {"key": "T", "user_env": "WP_TEST_USER", "app_password_env": "WP_TEST_PASS", "base_url": "https://example.org"},
            session=Session(),
        )
        site.retry_wait = 0
        self.assertEqual(site.get("abc")["id"], 7)
        self.assertEqual(calls[0][0], "https://example.org/wp-json/wp/v2/posts")
        self.assertEqual(calls[1][0], "https://example.org/")
        self.assertEqual(calls[1][1]["rest_route"], "/wp/v2/posts")
