"""Three fixes approved by Guy on 2026-12-15 ("כן, שלושתם"), drguyrofe.co.il only:
1) snippet 13: hidden homepage H1 'ד\\"ר' -> 'ד״ר'
2) snippet 15: 301 from /about/ to the About page (/אודות/)
3) page /schema-markup/ -> draft, and remove its header menu item.
Reads everything first; writes nothing if any read is blocked. Never prints credentials."""
import json, subprocess, sys
from pathlib import Path
import requests
from drguyrofe_about_update import BASE, UA, get, post

OLD_H1 = 'ד\\"ר גיא רופא – חדשות בריאות מבוססות ראיות'
NEW_H1 = 'ד״ר גיא רופא – חדשות בריאות מבוססות ראיות'
MARK = "/* drgr-about-redirect */"
REDIRECT = """

/* drgr-about-redirect */
add_action( 'template_redirect', function () {
	$path = isset( $_SERVER['REQUEST_URI'] ) ? (string) strtok( $_SERVER['REQUEST_URI'], '?' ) : '';
	if ( '/about' === untrailingslashit( $path ) ) {
		wp_safe_redirect( home_url( '/%d7%90%d7%95%d7%93%d7%95%d7%aa/' ), 301 );
		exit;
	}
}, 1 );
"""


def lint(code):
    Path("/tmp/lint.php").write_text("<?php\n" + code, encoding="utf-8")
    r = subprocess.run(["php", "-l", "/tmp/lint.php"], capture_output=True, text=True)
    print("LINT", r.returncode, r.stdout.strip()[:100], r.stderr.strip()[:200])
    return r.returncode == 0


def delete(path, a):
    r = requests.delete(f"{BASE}/wp-json{path}", auth=a, params={"force": "true"}, headers=UA, timeout=30)
    try:
        r.json()
    except ValueError:
        r = requests.delete(f"{BASE}/", auth=a, params={"rest_route": path, "force": "true"}, headers=UA, timeout=30)
    return r


def need(r, label):
    try:
        d = r.json()
    except ValueError:
        d = None
    if r.status_code != 200 or d is None:
        print("READ FAILED", label, r.status_code, str(d)[:200]); print("NOTHING CHANGED"); sys.exit(1)
    return d


def apply(a):
    out = Path("backup"); out.mkdir(exist_ok=True)
    s13 = need(get("/code-snippets/v1/snippets/13", a), "snippet13")
    s15 = need(get("/code-snippets/v1/snippets/15", a), "snippet15")
    pages = need(get("/wp/v2/pages", a, slug="schema-markup", context="edit"), "page")
    items = need(get("/wp/v2/menu-items", a, per_page=100, context="edit"), "menu")
    (out / "fix3_before.json").write_text(json.dumps({"s13": s13.get("code"), "s15": s15.get("code"), "pages": pages, "items": items}, ensure_ascii=False), encoding="utf-8")
    print("S13 found", s13["code"].count(OLD_H1), "S15 has redirect", MARK in s15["code"], "PAGES", [(p["id"], p["status"]) for p in pages])
    if len(pages) != 1:
        print("NOTHING CHANGED: expected one schema-markup page"); sys.exit(1)
    pid = pages[0]["id"]
    mi = [i for i in items if i.get("object_id") == pid or "schema-markup" in (i.get("url") or "")]
    print("MENU ITEMS", [(i["id"], (i.get("title") or {}).get("raw"), i.get("url"), i.get("parent"), i.get("menu_order")) for i in mi])

    # 1
    if s13["code"].count(OLD_H1) == 1:
        new13 = s13["code"].replace(OLD_H1, NEW_H1)
        if lint(new13):
            r = post("/code-snippets/v1/snippets/13", a, {"code": new13}); print("S13 SAVE", r.status_code)
            chk = get("/code-snippets/v1/snippets/13", a).json(); print("S13 MATCH", chk.get("code") == new13, "ACTIVE", chk.get("active"))
    # 2
    if MARK not in s15["code"]:
        new15 = s15["code"].rstrip() + "\n" + REDIRECT
        if lint(new15):
            r = post("/code-snippets/v1/snippets/15", a, {"code": new15}); print("S15 SAVE", r.status_code)
            chk = get("/code-snippets/v1/snippets/15", a).json(); print("S15 MATCH", chk.get("code") == new15, "ACTIVE", chk.get("active"))
    # 3
    r = post(f"/wp/v2/pages/{pid}", a, {"status": "draft"}); print("PAGE DRAFT", r.status_code, r.json().get("status") if r.ok else r.text[:200])
    for i in mi:
        r = delete(f"/wp/v2/menu-items/{i['id']}", a); print("MENU DELETE", i["id"], r.status_code)
