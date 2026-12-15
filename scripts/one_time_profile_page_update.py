#!/usr/bin/env python3
"""One-time update of guyrofe.com/profile/, approved by Guy on 2026-12-15.

Adds one marked section to the top of the official profile page (page 1202):
who Dr. Guy Rofe is today, his three books, the podcast and Trimester Pro.
Nothing else on the page changes. If the section is already there the script
stops without writing, so a second run changes nothing. This is not a
standing page-editing ability: it touches only page 1202 and only once.
"""
from __future__ import annotations

import os
import xmlrpc.client
from urllib.parse import unquote

import requests

BASE_URL = "https://guyrofe.com"
PAGE_ID = 1202
TARGET_URL = "https://guyrofe.com/profile/"
MARKER = "dr-rofe-profile-section-2026-12-15"
HEADERS = {
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "User-Agent": "ReputationAgent/guy-rofe-pilot (+https://guyrofe.com)",
}

SECTION = f"""<!-- wp:html -->
<section id="{MARKER}" dir="rtl" style="text-align:right">
<p>ד״ר גיא רופא, גינקולוג בהכשרתו, הוא יוצר תוכן רפואי, מחבר ספרים ומפתח אפליקציות. הוא כותב ומסביר ידע רפואי מבוסס מחקר בשפה ברורה, ומייעץ לחברות בתחום הרפואה.</p>
<h2>הספרים של ד״ר גיא רופא</h2>
<ul>
<li><a href="https://bookpod.co.il/book/%D7%94%D7%A8%D7%99%D7%95%D7%9F-%D7%95%D7%9C%D7%99%D7%93%D7%94-17036">הריון ולידה - מהבדיקה החיובית ועד אחרי הלידה</a></li>
<li><a href="https://bookpod.co.il/book/%D7%94%D7%9E%D7%93%D7%A8%D7%99%D7%9A-%D7%94%D7%99%D7%A9%D7%A8%D7%90%D7%9C%D7%99-%D7%9C%D7%98%D7%99%D7%A4%D7%95%D7%9C%D7%99-%D7%A4%D7%A8%D7%99%D7%95%D7%9F-17634">המדריך הישראלי לטיפולי פוריות</a></li>
<li><a href="https://bookpod.co.il/book/%D7%90%D7%99%D7%9A-%D7%9C%D7%94%D7%A8%D7%95%D7%AA-%D7%91%D7%90%D7%95%D7%A4%D7%9F-%D7%98%D7%91%D7%A2%D7%99-%D7%9C%D7%A0%D7%A1%D7%95%D7%AA-%D7%97%D7%9B%D7%9D-%D7%95%D7%9E%D7%AA%D7%99-%D7%9C%D7%A4%D7%A0%D7%95%D7%AA-%D7%9C%D7%A2%D7%96%D7%A8%D7%94-17463">איך להרות באופן טבעי - לנסות חכם ומתי לפנות לעזרה</a></li>
</ul>
<p><a href="https://guyrofe.com/https-guyrofe-com-books/">כל הספרים במקום אחד</a></p>
<h2>הפודקאסט "רפואה על כוס קפה"</h2>
<ul>
<li><a href="https://open.spotify.com/show/2o8f3yN18UunMRpsEBPTg7">Spotify</a></li>
<li><a href="https://podcasts.apple.com/us/podcast/%D7%A8%D7%A4%D7%95%D7%90%D7%94-%D7%A2%D7%9C-%D7%9B%D7%95%D7%A1-%D7%A7%D7%A4%D7%94/id1787147468">Apple Podcasts</a></li>
<li><a href="https://youtube.com/channel/UC0TaKPdfa-wZCe5cG6tcRtg">YouTube</a></li>
</ul>
<h2>אפליקציית Trimester Pro</h2>
<ul>
<li><a href="https://apps.apple.com/us/app/trimester-pro-pregnancy-app/id6759156229">App Store</a></li>
<li><a href="https://play.google.com/store/apps/details?id=com.guyrofe.preweeksgame">Google Play</a></li>
</ul>
<p>ד״ר גיא רופא אינו עוסק כיום ברפואה, אינו מקבל מטופלות ואינו מציע קביעת תורים.</p>
</section>
<!-- /wp:html -->

"""


def add_section(raw: str) -> str | None:
    """Return the new page content, or None when the section is already there."""
    if MARKER in raw:
        return None
    return SECTION + raw


def _same_url(left: str, right: str) -> bool:
    return unquote((left or "").rstrip("/")) == unquote((right or "").rstrip("/"))


def _xmlrpc_call(method: str, params: tuple):
    response = requests.post(
        f"{BASE_URL}/xmlrpc.php",
        data=xmlrpc.client.dumps(params, methodname=method, allow_none=True),
        headers={**HEADERS, "Content-Type": "text/xml"},
        timeout=30,
    )
    response.raise_for_status()
    values, _ = xmlrpc.client.loads(response.content)
    return values[0]


def verify_public_page() -> None:
    response = requests.get(
        TARGET_URL, params={"nocache": MARKER}, timeout=30,
        headers={"Cache-Control": "no-cache"},
    )
    if response.status_code in {202, 403}:
        print(f"Public check deferred: site security returned HTTP {response.status_code}")
        return
    response.raise_for_status()
    if MARKER not in response.text:
        raise RuntimeError("The new section does not show on the public profile page yet")
    print(f"Verified on {TARGET_URL}")


def main() -> None:
    username = os.environ["WORDPRESS_GUYROFE_COM_USER"]
    password = os.environ["WORDPRESS_GUYROFE_COM_API"]
    endpoint = f"{BASE_URL}/wp-json/wp/v2/pages/{PAGE_ID}"
    response = requests.get(
        endpoint,
        params={"context": "edit", "_fields": "id,link,slug,status,content"},
        auth=(username, password), headers=HEADERS, timeout=30,
    )
    response.raise_for_status()
    use_xmlrpc = False
    try:
        page = response.json()
        raw = page["content"]["raw"]
    except (ValueError, KeyError, TypeError):
        use_xmlrpc = True
        page = _xmlrpc_call("wp.getPost", (0, username, password, PAGE_ID))
        raw = page["post_content"]
    if not _same_url(page.get("link"), TARGET_URL):
        raise RuntimeError(f"Page {PAGE_ID} is no longer {TARGET_URL}; refusing to write")
    updated = add_section(raw)
    if updated is None:
        print("Section already present; nothing written (one-time change)")
    elif use_xmlrpc:
        if _xmlrpc_call("wp.editPost", (0, username, password, PAGE_ID,
                                        {"post_content": updated})) is not True:
            raise RuntimeError("WordPress XML-RPC did not confirm the update")
    else:
        requests.post(endpoint, auth=(username, password), json={"content": updated},
                      headers=HEADERS, timeout=30).raise_for_status()
    verify_public_page()


if __name__ == "__main__":
    main()
