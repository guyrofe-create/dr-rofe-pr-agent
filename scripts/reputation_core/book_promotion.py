"""Choose and render the owner's book promotion for every publication.

Every article on an enabled site ends with a book box: a topic-matched box
for pregnancy or fertility articles and a short general box otherwise.
Social and syndication channels get one plain line linking to the books.
Everything is rendered when the approval bundle is prepared, so the exact
text, prices and links are part of the approved payload.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "book_promotion.json"

# Hebrew attached prefixes (ו, ה, ב, ל, מ, ש, כ) may precede a term.
_PREFIX = r"(?:[והבלמשכ]{0,3})"
_HEBREW = "֐-׿"

BOX_KEYS = ("pregnancy", "fertility", "general")


def load_config(path: Path | None = None) -> dict:
    target = path or CONFIG_PATH
    if not target.exists():
        return {"enabled": False}
    return json.loads(target.read_text(encoding="utf-8"))


def _count_hits(text: str, terms: list[str]) -> int:
    total = 0
    for term in terms:
        escaped = re.escape(term)
        if re.search(f"[{_HEBREW}]", term):
            pattern = (
                f"(?<![{_HEBREW}]){_PREFIX}{escaped}(?:ות|ים|ה|ן|ך|נו)?"
                f"(?![{_HEBREW}])"
            )
        else:
            pattern = rf"\b{escaped}\b"
        total += len(re.findall(pattern, text, flags=re.IGNORECASE))
    return total


def select_book_box(markdown: str, site_key: str | None, config: dict | None = None):
    """Return "pregnancy", "fertility", "general" or None for this article."""
    config = config if config is not None else load_config()
    if not config.get("enabled") or site_key not in set(config.get("sites", [])):
        return None
    text = markdown or ""
    keywords = config.get("keywords", {})
    minimum = int(config.get("min_keyword_hits", 2))
    fertility = _count_hits(text, keywords.get("fertility", []))
    pregnancy = _count_hits(text, keywords.get("pregnancy", []))
    # Fertility terms are more specific: an IVF article mentions pregnancy
    # often, while a pregnancy article rarely mentions fertility treatment.
    if fertility >= minimum and fertility * 2 >= pregnancy:
        return "fertility"
    if pregnancy >= minimum:
        return "pregnancy"
    if fertility >= minimum:
        return "fertility"
    return "general"


def book_url(url: str, config: dict, source: str = "site", medium: str = "article_box") -> str:
    campaign = config.get("utm_campaign", "books")
    return f"{url}?utm_source={source}&utm_medium={medium}&utm_campaign={campaign}"


def _link(url: str, config: dict, medium: str = "article_box", source: str = "site") -> str:
    return html.escape(book_url(url, config, source, medium), quote=True)


def _books_page(config: dict) -> str:
    """The owner's own books page; Bookpod's author page only as a fallback."""
    return config.get("books_page_url") or config["author_page_url"]


def _price(book: dict) -> str:
    return f'מודפס {book["price_print"]} ש"ח | דיגיטלי {book["price_digital"]} ש"ח'


def render_book_box_html(
    key: str | None, config: dict | None = None, source: str = "site"
) -> str:
    if not key:
        return ""
    config = config if config is not None else load_config()

    def _link(url: str, _config: dict, medium: str = "article_box") -> str:
        return html.escape(book_url(url, _config, source, medium), quote=True)

    books = config.get("books", {})
    if key == "pregnancy":
        book = books["pregnancy"]
        return (
            '<aside class="book-box book-box-pregnancy" dir="rtl" style="direction:rtl;'
            "text-align:right;max-width:680px;margin:32px 0;padding:20px 22px;"
            "border:1px solid #e3d7c3;border-right:6px solid #b8956a;border-radius:10px;"
            'background:#fbf8f3;line-height:1.6;">'
            '<div style="font-size:13px;color:#8a6d47;font-weight:bold;margin-bottom:4px;">'
            'מהספר של ד"ר גיא רופא</div>'
            '<div style="font-size:20px;font-weight:bold;color:#2b2b2b;margin-bottom:8px;">'
            f"{html.escape(book['title'])}</div>"
            '<div style="font-size:15px;color:#333;margin-bottom:12px;">'
            "רוצה את כל זה במקום אחד? מדריך ישראלי מעודכן שמלווה את ההריון, הלידה "
            "והשבועות שאחריה, בשפה ברורה ועם דגש על מה שקורה אצלנו: קופות החולים, "
            "הבדיקות המקובלות, בתי החולים והזכויות.</div>"
            f'<a href="{_link(book["url"], config)}" target="_blank" rel="noopener" '
            'style="display:inline-block;background:#b8956a;color:#fff;text-decoration:none;'
            'font-weight:bold;padding:10px 20px;border-radius:6px;font-size:15px;">'
            "לפרטים ולרכישה</a> "
            f'<span style="font-size:13px;color:#666;margin-right:10px;">{_price(book)}</span>'
            '<div style="font-size:12px;color:#888;margin-top:12px;">'
            "הספר נועד להעשרה ואינו מחליף ייעוץ רפואי אישי.</div>"
            "</aside>"
        )
    if key == "fertility":
        natural, guide = books["natural"], books["fertility"]
        return (
            '<aside class="book-box book-box-fertility" dir="rtl" style="direction:rtl;'
            "text-align:right;max-width:680px;margin:32px 0;padding:20px 22px;"
            "border:1px solid #cfe0dc;border-right:6px solid #4f8a7f;border-radius:10px;"
            'background:#f4f9f8;line-height:1.6;">'
            '<div style="font-size:13px;color:#3d6f66;font-weight:bold;margin-bottom:4px;">'
            'מהספרים של ד"ר גיא רופא</div>'
            '<div style="font-size:20px;font-weight:bold;color:#2b2b2b;margin-bottom:8px;">'
            "בדרך להריון? שני מדריכים לשני שלבים</div>"
            '<div style="font-size:15px;color:#333;margin-bottom:6px;">'
            f"<b>{html.escape(natural['title'])}:</b> למי שמתחילים לנסות. "
            f'<a href="{_link(natural["url"], config)}" target="_blank" rel="noopener" '
            'style="color:#3d6f66;font-weight:bold;">לפרטים</a> '
            f'<span style="font-size:13px;color:#666;">({_price(natural)})</span></div>'
            '<div style="font-size:15px;color:#333;margin-bottom:12px;">'
            f"<b>{html.escape(guide['title'])}:</b> למי שכבר בדרך לבירור או לטיפולים. "
            f'<a href="{_link(guide["url"], config)}" target="_blank" rel="noopener" '
            'style="color:#3d6f66;font-weight:bold;">לפרטים</a> '
            f'<span style="font-size:13px;color:#666;">({_price(guide)})</span></div>'
            '<div style="font-size:12px;color:#888;">'
            "הספרים נועדו להעשרה ואינם מחליפים ייעוץ רפואי אישי.</div>"
            "</aside>"
        )
    if key == "general":
        return (
            '<aside class="book-box book-box-general" dir="rtl" style="direction:rtl;'
            "text-align:right;max-width:680px;margin:28px 0;padding:12px 16px;"
            "border-top:1px solid #ddd;border-bottom:1px solid #ddd;font-size:14px;"
            'color:#444;line-height:1.6;">'
            "כתבתי גם שלושה מדריכים לדרך להורות: על הריון ולידה, על הדרך להריון טבעי "
            "ועל טיפולי פוריות בישראל. "
            f'<a href="{_link(_books_page(config), config, "article_line")}" '
            'target="_blank" rel="noopener" style="color:#8a6d47;font-weight:bold;">'
            "לכל הספרים</a></aside>"
        )
    raise ValueError(f"Unknown book box: {key}")


def render_book_line(platform: str, config: dict | None = None) -> str:
    """One plain-text line for a social or syndication post, or "" if off."""
    config = config if config is not None else load_config()
    if not config.get("enabled") or platform not in set(config.get("platforms", [])):
        return ""
    link = book_url(_books_page(config), config, platform, "post")
    return (
        "כתבתי גם שלושה מדריכים לדרך להורות: הריון ולידה, הריון טבעי "
        f"וטיפולי פוריות בישראל. לכל הספרים: {link}"
    )


def ensure_book_line(text: str, platform: str, config: dict | None = None) -> str:
    """Return the post text with the books-page line, adding it if missing.

    Posts approved before the book line existed (or written by hand) still
    end their content with the owner's books page. Text that already links
    to the books page is returned unchanged.
    """
    config = config if config is not None else load_config()
    line = render_book_line(platform, config)
    if not line:
        return text or ""
    content = (text or "").rstrip()
    if _books_page(config) in content:
        return content
    return f"{content}\n\n{line}" if content else line
