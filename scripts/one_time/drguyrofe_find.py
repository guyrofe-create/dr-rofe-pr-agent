"""Read-only: find the source of the homepage H1 backslash and the footer /about/ link. Changes nothing."""
import json, re
from drguyrofe_about_update import get

NEEDLES = ["חדשות בריאות מבוססות ראיות", "/about/", "קישורים מהירים", "<h1", "\\\"ר גיא"]


def show(label, text):
    if not isinstance(text, str):
        text = json.dumps(text, ensure_ascii=False)
    for nd in NEEDLES:
        for m in re.finditer(re.escape(nd), text):
            print(f"[{label}] {nd!r} ~", text[max(0, m.start() - 220):m.end() + 220].replace("\n", " "))


def apply(a):
    r = get("/code-snippets/v1/snippets", a, per_page=100)
    try:
        snips = r.json()
    except ValueError:
        snips = []
    print("SNIPPETS", r.status_code, len(snips) if isinstance(snips, list) else snips)
    for s in snips if isinstance(snips, list) else []:
        print("SNIP", s.get("id"), s.get("active"), s.get("scope"), s.get("name"))
        show(f"snippet {s.get('id')}", s.get("code") or "")
    st = get("/wp/v2/settings", a).json()
    print("SETTINGS show_on_front", st.get("show_on_front"), "page_on_front", st.get("page_on_front"), "title", st.get("title"))
    pf = st.get("page_on_front")
    if pf:
        p = get("/wp/v2/pages", a, include=pf, context="edit").json()
        for pg in p if isinstance(p, list) else []:
            print("FRONT", pg.get("id"), pg.get("slug"), pg.get("template"), "TITLE RAW", (pg.get("title") or {}).get("raw"))
            show("front content", (pg.get("content") or {}).get("raw", ""))
    for path in ["/wp/v2/menus", "/wp/v2/menu-items", "/wp/v2/widgets", "/wp/v2/sidebars", "/wp/v2/template-parts", "/wp/v2/templates", "/wp/v2/blocks", "/wp/v2/navigation"]:
        rr = get(path, a, per_page=100, context="edit")
        try:
            d = rr.json()
        except ValueError:
            print("PATH", path, rr.status_code, "non-json"); continue
        print("PATH", path, rr.status_code, (len(d) if isinstance(d, list) else str(d)[:200]))
        if isinstance(d, list):
            for it in d:
                if path == "/wp/v2/menu-items":
                    print("  MI", it.get("id"), it.get("menus"), (it.get("title") or {}).get("raw"), it.get("url"))
                elif path == "/wp/v2/menus":
                    print("  MENU", it.get("id"), it.get("name"), it.get("locations"))
            show(path, d)
    r = get("/wp/v2/pages", a, slug="about")
    print("SLUG about", r.status_code, json.dumps([(p.get("id"), p.get("status"), p.get("link")) for p in r.json()] if r.ok else r.text[:200], ensure_ascii=False))
    r = get("/wp/v2/pages", a, slug="%d7%90%d7%95%d7%93%d7%95%d7%aa")
    print("SLUG אודות", r.status_code, json.dumps([(p.get("id"), p.get("status"), p.get("link")) for p in r.json()] if r.ok else r.text[:200], ensure_ascii=False))
    types = get("/wp/v2/types", a).json()
    if isinstance(types, dict):
        for k, t in types.items():
            rb = t.get("rest_base"); print("TYPE", k, rb)
            if k in ("post", "attachment", "nav_menu_item", "wp_global_styles", "wp_font_family", "wp_font_face"):
                continue
            rr = get(f"/wp/v2/{rb}", a, per_page=100, context="edit")
            try:
                d = rr.json()
            except ValueError:
                print("  non-json", rr.status_code); continue
            print("  ", rr.status_code, len(d) if isinstance(d, list) else str(d)[:150])
            if isinstance(d, list):
                show(f"type {k}", d)
    th = get("/wp/v2/themes", a, status="active").json()
    print("THEME", json.dumps([(t.get("stylesheet"), t.get("template")) for t in th] if isinstance(th, list) else th, ensure_ascii=False)[:300])
