"""Apply the approved texts. Imported by drguyrofe_about_update.py in MODE=apply."""
import copy
import html
import json
import sys
from pathlib import Path

from drguyrofe_about_update import BASE, ABOUT_SLUG, get, post

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from reputation_core.entity_seo import render_profile_page  # noqa: E402

PERSON_ID = "https://guyrofe.com/#person"
ABOUT_URL = "https://www.drguyrofe.co.il/%D7%90%D7%95%D7%93%D7%95%D7%AA/"
BOOKS_PAGE = "https://guyrofe.com/https-guyrofe-com-books/"
BOOKS = [
    ("הריון ולידה - מהבדיקה החיובית ועד אחרי הלידה",
     "https://bookpod.co.il/book/%D7%94%D7%A8%D7%99%D7%95%D7%9F-%D7%95%D7%9C%D7%99%D7%93%D7%94-%D7%9E%D7%94%D7%91%D7%93%D7%99%D7%A7%D7%94-%D7%94%D7%97%D7%99%D7%95%D7%91%D7%99%D7%AA-%D7%95%D7%A2%D7%93-%D7%90%D7%97%D7%A8%D7%99-%D7%94%D7%9C%D7%99%D7%93%D7%94-17036"),
    ("המדריך הישראלי לטיפולי פוריות",
     "https://bookpod.co.il/book/%D7%94%D7%9E%D7%93%D7%A8%D7%99%D7%9A-%D7%94%D7%99%D7%A9%D7%A8%D7%90%D7%9C%D7%99-%D7%9C%D7%98%D7%99%D7%A4%D7%95%D7%9C%D7%99-%D7%A4%D7%A8%D7%99%D7%95%D7%9F-17634"),
    ("איך להרות באופן טבעי - לנסות חכם ומתי לפנות לעזרה",
     "https://bookpod.co.il/book/%D7%90%D7%99%D7%9A-%D7%9C%D7%94%D7%A8%D7%95%D7%AA-%D7%91%D7%90%D7%95%D7%A4%D7%9F-%D7%98%D7%91%D7%A2%D7%99-%D7%9C%D7%A0%D7%A1%D7%95%D7%AA-%D7%97%D7%9B%D7%9D-%D7%95%D7%9E%D7%AA%D7%99-%D7%9C%D7%A4%D7%A0%D7%95%D7%AA-%D7%9C%D7%A2%D7%96%D7%A8%D7%94-17463"),
]
PLAY = "https://play.google.com/store/apps/details?id=com.guyrofe.preweeksgame"
SPOTIFY = "https://open.spotify.com/show/2o8f3yN18UunMRpsEBPTg7"
APPLE_POD = "https://podcasts.apple.com/us/podcast/%D7%A8%D7%A4%D7%95%D7%90%D7%94-%D7%A2%D7%9C-%D7%9B%D7%95%D7%A1-%D7%A7%D7%A4%D7%94/id1787147468"
BOOKPOD_AUTHOR = "https://bookpod.co.il/author/%D7%93%D7%A8-%D7%92%D7%99%D7%90-%D7%A8%D7%95%D7%A4%D7%90"
SAME_AS = [
    "https://www.drguyrofe.co.il/", "https://www.drguyrofe.com/",
    "https://www.facebook.com/drguyrofe", "https://www.instagram.com/guy_rofe_md/",
    "https://www.linkedin.com/in/guyrofe", "https://youtube.com/channel/UC0TaKPdfa-wZCe5cG6tcRtg",
    "https://www.tiktok.com/@guy_rofe_obgyn", "https://about.me/drguyrofe",
    "https://guyrofe.blogspot.com/", "https://medium.com/@guyrofe",
    APPLE_POD, SPOTIFY, BOOKPOD_AUTHOR, "https://www.wikidata.org/wiki/Q140470790",
]
INTRO = ("ד״ר גיא רופא (Dr. Guy Rofe) הוא רופא ישראלי בהכשרתו, מומחה ברפואת נשים ומיילדות. "
         "היום הוא עוסק ביצירת תוכן רפואי בעברית, בכתיבת ספרים, בפיתוח אפליקציות בתחום הבריאות "
         "ובייעוץ לחברות בתחום הרפואה. הוא אינו עוסק כיום ברפואה קלינית, אינו מקבל מטופלות ואינו מציע קביעת תורים.")
SHORT = ("רופא ישראלי בהכשרתו, מומחה ברפואת נשים ומיילדות, שעוסק ביצירת תוכן רפואי, בכתיבת ספרים, "
         "בפיתוח אפליקציות ובייעוץ לחברות בתחום הרפואה. אינו עוסק כיום ברפואה קלינית.")
ABOUT_TITLE_SEO = "ד״ר גיא רופא | יוצר תוכן רפואי, מחבר ספרים ומפתח אפליקציות"
ABOUT_META = ("ד״ר גיא רופא (Dr. Guy Rofe) כותב תוכן רפואי בעברית, חיבר שלושה ספרים על הריון ופוריות, "
              "מפתח את אפליקציית Trimester Pro ומגיש את הפודקאסט \"רפואה על כוס קפה\".")
AUTHOR_BIO = ("ד״ר גיא רופא הוא רופא ישראלי בהכשרתו, מומחה ברפואת נשים ומיילדות, יוצר תוכן רפואי, "
              "מחבר שלושה ספרים על הריון ופוריות ומפתח אפליקציית Trimester Pro. הוא אינו עוסק כיום ברפואה קלינית. "
              "עוד עליו בעמוד האודות.")
FAQ = [
    ("מי זה ד״ר גיא רופא?", "רופא ישראלי בהכשרתו, מומחה ברפואת נשים ומיילדות, שעוסק היום ביצירת תוכן רפואי, בכתיבת ספרים, בפיתוח אפליקציות ובייעוץ לחברות בתחום הרפואה."),
    ("האם ד״ר גיא רופא מקבל מטופלות?", "לא. הוא אינו עוסק כיום ברפואה קלינית ואינו מציע קביעת תורים."),
    ("אילו ספרים כתב ד״ר גיא רופא?", "\"הריון ולידה - מהבדיקה החיובית ועד אחרי הלידה\", \"המדריך הישראלי לטיפולי פוריות\" ו\"איך להרות באופן טבעי - לנסות חכם ומתי לפנות לעזרה\", כולם בהוצאת Bookpod."),
    ("איפה אפשר להאזין לפודקאסט שלו?", "\"רפואה על כוס קפה\" נמצא ב-Spotify וב-Apple Podcasts."),
]
e = html.escape


def a(url, text):
    return f'<a href="{e(url)}">{e(text)}</a>'


def ld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def person():
    return {
        "@type": "Person", "@id": PERSON_ID, "name": "ד״ר גיא רופא",
        "alternateName": ["ד\"ר גיא רופא", "דר גיא רופא", "Dr. Guy Rofe", "Guy Rofe MD"],
        "honorificPrefix": "ד״ר",
        "jobTitle": ["יוצר תוכן רפואי", "מחבר ספרים", "מפתח אפליקציות", "יועץ לחברות בתחום הרפואה"],
        "description": SHORT, "url": "https://guyrofe.com/",
        "image": "https://guyrofe.com/wp-content/uploads/2024/04/2.png",
        "nationality": "Israel",
        "alumniOf": {"@type": "CollegeOrUniversity", "name": "הטכניון - מכון טכנולוגי לישראל"},
        "knowsLanguage": ["he", "en"], "sameAs": SAME_AS,
    }


def about_schema():
    graph = [
        {"@type": "ProfilePage", "@id": ABOUT_URL + "#profilepage", "url": ABOUT_URL,
         "name": ABOUT_TITLE_SEO, "inLanguage": "he", "mainEntity": {"@id": PERSON_ID}},
        person(),
    ]
    for name, url in BOOKS:
        graph.append({"@type": "Book", "name": name, "author": {"@id": PERSON_ID},
                      "inLanguage": "he", "publisher": "Bookpod", "url": url})
    graph.append({"@type": "MobileApplication", "name": "Trimester Pro: Pregnancy App",
                  "operatingSystem": "iOS, Android", "applicationCategory": "HealthApplication",
                  "author": {"@id": PERSON_ID}, "url": PLAY})
    graph.append({"@type": "PodcastSeries", "name": "רפואה על כוס קפה", "inLanguage": "he",
                  "author": {"@id": PERSON_ID}, "url": SPOTIFY})
    graph.append({"@type": "FAQPage", "@id": ABOUT_URL + "#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in FAQ]})
    return {"@context": "https://schema.org", "@graph": graph}


def about_html(portrait_html):
    books = ", ".join(a(u, f"\"{n}\"") for n, u in BOOKS)
    parts = [
        '<div class="drgr-about" dir="rtl" lang="he">',
        portrait_html,
        "<h1>ד״ר גיא רופא</h1>",
        "<p><strong>יוצר תוכן רפואי, מחבר ספרים, מפתח אפליקציות ויועץ לחברות בתחום הרפואה</strong></p>",
        f"<p>{e(INTRO)}</p>",
        "<h2>מה ד״ר גיא רופא עושה היום</h2>",
        "<ul>",
        "<li><strong>תוכן רפואי:</strong> כתבות מבוססות מחקר בשלושה אתרים: "
        + a("https://www.drguyrofe.co.il/", "drguyrofe.co.il") + " (חדשות בריאות), "
        + a("https://guyrofe.com/", "guyrofe.com") + " (בריאות האישה) ו-"
        + a("https://www.drguyrofe.com/", "drguyrofe.com") + " (הבנת מחקר רפואי).</li>",
        f"<li><strong>ספרים:</strong> שלושה ספרים בהוצאת Bookpod: {books}. כל הספרים ב"
        + a(BOOKS_PAGE, "עמוד הספרים") + ".</li>",
        "<li><strong>אפליקציה:</strong> " + a(PLAY, "Trimester Pro")
        + ", אפליקציה למעקב אחר ההריון בעברית, אנגלית ואיטלקית, ב-App Store וב-Google Play. האפליקציה נותנת מידע וכלים, ולא ייעוץ רפואי אישי.</li>",
        "<li><strong>פודקאסט:</strong> \"רפואה על כוס קפה\", פודקאסט רפואי בעברית לקהל הרחב, ב-"
        + a(SPOTIFY, "Spotify") + " וב-" + a(APPLE_POD, "Apple Podcasts") + ".</li>",
        "<li><strong>ייעוץ לחברות:</strong> ייעוץ מקצועי לחברות בתחום הרפואה והבריאות.</li>",
        "</ul>",
        "<h2>רקע מקצועי</h2>",
        "<ul><li>בוגר בהצטיינות של הפקולטה לרפואה בטכניון.</li>"
        "<li>התמחות ברפואת נשים ומיילדות בבית החולים כרמל.</li>"
        "<li>ניהל בעבר את מרכז בריאות האישה של איכילוב.</li></ul>",
        "<h2>העקרונות שמנחים את התוכן</h2>",
        "<ul><li><strong>מדע לפני הכול:</strong> כל כתבה נשענת על מחקר ועל מקורות רפואיים רשמיים.</li>"
        "<li><strong>דיוק ובהירות:</strong> מידע רפואי מורכב, בשפה פשוטה.</li>"
        "<li><strong>אחריות ציבורית:</strong> מידע כללי בלבד, שאינו מחליף פגישה עם רופא.</li></ul>",
        "<h2>מה לא תמצאו כאן</h2>",
        "<p>באתר אין ייעוץ רפואי אישי, ואין קבלת מטופלות או קביעת תורים. לשיתופי פעולה, ייעוץ לחברות וראיונות: "
        + a("https://www.drguyrofe.co.il/contact/", "יצירת קשר") + ".</p>",
        "<h2>שאלות נפוצות</h2>",
    ]
    for q, ans in FAQ:
        parts.append(f"<h3>{e(q)}</h3><p>{e(ans)}</p>")
    labels = [("https://guyrofe.com/", "guyrofe.com"), ("https://www.drguyrofe.com/", "drguyrofe.com"),
              ("https://www.facebook.com/drguyrofe", "פייסבוק"), ("https://www.instagram.com/guy_rofe_md/", "אינסטגרם"),
              ("https://www.linkedin.com/in/guyrofe", "לינקדאין"), ("https://youtube.com/channel/UC0TaKPdfa-wZCe5cG6tcRtg", "יוטיוב"),
              ("https://www.tiktok.com/@guy_rofe_obgyn", "טיקטוק"), (SPOTIFY, "Spotify"), (APPLE_POD, "Apple Podcasts"),
              (BOOKPOD_AUTHOR, "Bookpod"), ("https://www.wikidata.org/wiki/Q140470790", "Wikidata")]
    parts.append("<h2>קישורים רשמיים</h2>")
    parts.append("<p>" + " · ".join(f'<a rel="me" href="{e(u)}">{e(t)}</a>' for u, t in labels) + "</p>")
    parts.append(ld(about_schema()))
    parts.append("</div>")
    return "\n".join(p for p in parts if p)


def check(r, label):
    ok = r.status_code in (200, 201)
    print(label, "HTTP", r.status_code, "OK" if ok else r.text[:400])
    return ok


def apply(auth):
    out = Path("backup")
    out.mkdir(exist_ok=True)
    # About page
    r = get("/wp/v2/pages", auth, slug=ABOUT_SLUG, context="edit")
    page = r.json()[0]
    raw = page["content"]["raw"]
    (out / "about_476_before.html").write_text(raw, encoding="utf-8")
    portrait = ('<figure class="drgr-portrait"><img src="https://www.drguyrofe.co.il/wp-content/uploads/2025/08/01-d-r-guy-rofe-profile.jpg" '
                'alt="ד״ר גיא רופא" width="320" loading="eager" style="border-radius:50%;max-width:220px;height:auto"></figure>')
    new = about_html(portrait)
    (out / "about_476_after.html").write_text(new, encoding="utf-8")
    check(post(f"/wp/v2/pages/{page['id']}", auth, {"content": new}), "ABOUT content")
    check(post("/rankmath/v1/updateMeta", auth, {"objectType": "post", "objectID": page["id"],
          "meta": {"rank_math_title": ABOUT_TITLE_SEO, "rank_math_description": ABOUT_META}}), "ABOUT rankmath")
    # Profile page
    r = get("/wp/v2/pages", auth, slug="profile", context="edit")
    prof = r.json()[0]
    (out / "profile_before.html").write_text(prof["content"]["raw"], encoding="utf-8")
    bp = json.load(open(ROOT / "data" / "business_profile.json"))
    p2 = copy.deepcopy(bp)
    p2["description"] = INTRO
    p2["jobTitle"] = "יוצר תוכן רפואי, מחבר ספרים, מפתח אפליקציות ויועץ לחברות בתחום הרפואה"
    p2["alternateName"] = ["ד\"ר גיא רופא", "דר גיא רופא", "Dr. Guy Rofe", "Guy Rofe MD"]
    body = render_profile_page(p2, page_url="https://www.drguyrofe.co.il/profile/")
    body = body.replace("<h1>ד״ר גיא רופא</h1>", "<h1>ד״ר גיא רופא - פרופיל רשמי</h1>", 1)
    body = body.replace("</p>\n<p><strong>שמות נוספים", "</p>\n<p>לעמוד האודות המלא: "
                        + a(ABOUT_URL, "אודות ד״ר גיא רופא") + "</p>\n<p><strong>שמות נוספים", 1)
    (out / "profile_after.html").write_text(body, encoding="utf-8")
    check(post(f"/wp/v2/pages/{prof['id']}", auth, {"content": body, "title": "ד״ר גיא רופא - פרופיל רשמי"}), "PROFILE content")
    check(post("/rankmath/v1/updateMeta", auth, {"objectType": "post", "objectID": prof["id"], "meta": {
        "rank_math_title": "ד״ר גיא רופא - פרופיל רשמי",
        "rank_math_description": "הפרופיל הרשמי של ד״ר גיא רופא (Dr. Guy Rofe): יוצר תוכן רפואי, מחבר ספרים, מפתח אפליקציות ויועץ לחברות בתחום הרפואה."}}), "PROFILE rankmath")
    # Author
    me = get("/wp/v2/users/me", auth, context="edit").json()
    (out / "author_before.json").write_text(json.dumps({"name": me.get("name"), "description": me.get("description")}, ensure_ascii=False), encoding="utf-8")
    check(post(f"/wp/v2/users/{me['id']}", auth, {"name": "ד״ר גיא רופא", "nickname": "ד״ר גיא רופא",
          "description": AUTHOR_BIO, "slug": "dr-guy-rofe"}), "AUTHOR user")
    check(post("/rankmath/v1/updateMeta", auth, {"objectType": "user", "objectID": me["id"], "meta": {
        "rank_math_title": "ד״ר גיא רופא | כל הכתבות",
        "rank_math_description": "כל הכתבות של ד״ר גיא רופא באתר חדשות הבריאות: מידע רפואי בעברית, מבוסס מחקר, מאת יוצר תוכן רפואי ומחבר ספרים.",
        "rank_math_robots": ["index", "follow"]}}), "AUTHOR rankmath")
    after = get("/wp/v2/users/me", auth, context="edit").json()
    print("AUTHOR link now", after.get("link"))
    # Footer /about/ source (read only)
    types = get("/wp/v2/types", auth).json()
    for k, t in types.items():
        rest = t.get("rest_base")
        if not rest or k in ("post", "page", "attachment"):
            continue
        rr = get(f"/wp/v2/{rest}", auth, context="edit", per_page=100)
        try:
            for it in rr.json():
                if "/about/" in json.dumps(it, ensure_ascii=False):
                    print("FOOTER HIT", k, it.get("id"), it.get("slug"))
        except Exception:
            pass
    rr = get("/code-snippets/v1/snippets", auth)
    try:
        for sn in rr.json():
            if "/about/" in json.dumps(sn, ensure_ascii=False):
                print("SNIPPET HIT", sn.get("id"), sn.get("name"))
    except Exception:
        print("snippets", rr.status_code)
