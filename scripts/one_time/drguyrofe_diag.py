import json, re, requests
from drguyrofe_about_update import BASE, get, UA as H


def live(path):
    r = requests.get(BASE + path, headers={**H, "Accept": "text/html"}, params={"nc": "diag1"}, timeout=40)
    t = r.text
    print("LIVE", path, r.status_code, len(t))
    print(" title:", re.findall(r"<title>([^<]*)", t)[:2])
    print(" h1:", re.findall(r"<h1[^>]*>(.*?)</h1>", t, re.S)[:3])
    print(" meta desc:", re.findall(r'<meta name="description" content="([^"]*)', t)[:1])
    print(" og:title:", re.findall(r'<meta property="og:title" content="([^"]*)', t)[:1])
    print(" ldjson blocks:", t.count("application/ld+json"), "guyrofe#person:", t.count("guyrofe.com/#person"))
    print(" drguyrofe.com hrefs:", re.findall(r'href="(https?://(?:www\.)?drguyrofe\.com[^"]*)"', t)[:5])
    print(" robots:", re.findall(r'<meta name="robots" content="([^"]*)', t)[:1])
    print(" /about/ hrefs:", t.count('href="/about/"'))
    i = t.find('href="/about/"')
    if i > 0:
        print(" footer ctx:", re.sub(r"\s+", " ", t[max(0, i - 700):i + 50]))


def apply(auth):
    from drguyrofe_about_update import ABOUT_SLUG
    pg = get("/wp/v2/pages", auth, slug=ABOUT_SLUG, context="edit").json()[0]
    raw = pg["content"]["raw"]
    print("RAW drguyrofe.com in saved content:", raw.count("www.drguyrofe.com"), "h1:", raw.count("<h1"))
    print("PAGE meta keys:", list((pg.get("meta") or {}).keys())[:30])
    r = get("/code-snippets/v1/snippets", auth)
    print("snippets status", r.status_code)
    try:
        sn = r.json()
    except Exception:
        sn = []
    needles = ["/about/", "אודות", "גינקולוגיה", "document_title", "wp_title", "drguyrofe.com", "rank_math/frontend/title", "footer", "pre_get_document_title", "the_content"]
    for s in sn if isinstance(sn, list) else []:
        code = s.get("code") or ""
        hits = [n for n in needles if n in code]
        print("SNIPPET", s.get("id"), s.get("name"), "active" if s.get("active") else "off", s.get("scope"), hits)
        if s.get("active") and hits:
            for ln in code.splitlines():
                if any(n in ln for n in needles) and not re.search(r"(?i)key|token|secret|password|pass", ln):
                    print("   |", ln.strip()[:220])

    for s in sn if isinstance(sn, list) else []:
        code = s.get("code") or ""
        if s.get("active") and ("מומחה בגינקולוגיה" in code or "/about/" in code or "drguyrofe.com" in code):
            print("CTX", s.get("id"), s.get("name"))
            for m in re.finditer(r"מומחה בגינקולוגיה|/about/|drguyrofe\\.com|drguyrofe.com", code):
                seg = code[max(0, m.start() - 160):m.end() + 120].replace("\n", " ")
                if not re.search(r"(?i)token|secret|password", seg):
                    print("   ~", seg)
