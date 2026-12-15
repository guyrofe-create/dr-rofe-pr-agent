"""One-time update of the About, profile and author pages on drguyrofe.co.il.

Approved by Guy on 2026-12-15 (texts in the Claude Doc reviewed on a call).
MODE=inspect reads only. MODE=apply writes. Never prints credentials.
"""
import json
import os
import sys
from pathlib import Path

import requests

BASE = "https://www.drguyrofe.co.il"
ABOUT_SLUG = "%d7%90%d7%95%d7%93%d7%95%d7%aa"
HERE = Path(__file__).resolve().parent
_CID = json.load(open(HERE.parent.parent / "config" / "client_profile.json"))["client_id"]
UA = {
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "User-Agent": f"ReputationAgent/{_CID} (+https://guyrofe.com)",
}


def auth():
    u = os.environ.get("WORDPRESS_DRGUYROFE_CO_IL_USER")
    p = os.environ.get("WORDPRESS_DRGUYROFE_CO_IL_API")
    if not u or not p:
        print("missing credentials")
        sys.exit(1)
    return (u, p)


def _is_json(r):
    try:
        r.json()
        return True
    except ValueError:
        return False


def get(path, a, **params):
    r = requests.get(f"{BASE}/wp-json{path}", auth=a, params=params, headers=UA, timeout=30)
    if not _is_json(r):
        r = requests.get(f"{BASE}/", auth=a, params={"rest_route": path, **params}, headers=UA, timeout=30)
    return r


def post(path, a, payload):
    r = requests.post(f"{BASE}/wp-json{path}", auth=a, json=payload, headers=UA, timeout=30)
    if not _is_json(r):
        r = requests.post(f"{BASE}/", auth=a, params={"rest_route": path}, json=payload, headers=UA, timeout=30)
    return r


def summarize(r, keys=None):
    try:
        data = r.json()
    except ValueError:
        return f"HTTP {r.status_code} non-json {len(r.content)}b"
    if keys and isinstance(data, dict):
        data = {k: data.get(k) for k in keys}
    if keys and isinstance(data, list):
        data = [{k: d.get(k) for k in keys} for d in data]
    return f"HTTP {r.status_code} " + json.dumps(data, ensure_ascii=False)[:1500]


def inspect(a):
    r = get("/wp/v2/users/me", a, context="edit")
    print("ME", summarize(r, ["id", "slug", "name", "nickname", "roles", "description"]))
    try:
        caps = r.json().get("capabilities", {})
        print("CAPS", {k: caps.get(k) for k in ["unfiltered_html", "edit_users", "edit_pages", "edit_theme_options", "manage_options"]})
    except Exception:
        pass
    r = get("/wp/v2/pages", a, slug=ABOUT_SLUG, context="edit")
    print("ABOUT", summarize(r, ["id", "slug", "link", "status", "template", "meta"]))
    try:
        page = r.json()[0]
        raw = page["content"]["raw"]
        print("ABOUT raw len", len(raw), "has h1", "<h1" in raw, "imgs", raw.count("<img"))
        print("ABOUT raw head", raw[:1200].replace("\n", " "))
        print("ABOUT title raw", page["title"]["raw"])
    except Exception as e:
        print("ABOUT parse err", type(e).__name__)
    r = get("/wp/v2/pages", a, slug="profile", context="edit")
    print("PROFILE", summarize(r, ["id", "slug", "link", "status"]))
    r = get("/wp/v2/pages", a, slug="about", context="edit")
    print("ABOUT-EN", summarize(r, ["id", "slug", "link", "status"]))
    r = get("/", a)
    try:
        ns = r.json().get("namespaces", [])
        print("NAMESPACES", ns)
        routes = [k for k in r.json().get("routes", {}) if "rankmath" in k or "redirect" in k]
        print("RM ROUTES", routes[:60])
    except Exception:
        print("index", r.status_code)
    r = get("/wp/v2/menus", a)
    print("MENUS", summarize(r, ["id", "name", "locations"]))
    r = get("/wp/v2/menu-items", a, per_page=100)
    try:
        for it in r.json():
            url = it.get("url", "")
            if "about" in url or "%d7%90%d7%95%d7%93" in url.lower():
                print("MENUITEM", it.get("id"), it.get("menus"), it.get("title", {}).get("rendered"), url)
        print("MENUITEMS total", len(r.json()))
    except Exception:
        print("MENUITEMS", r.status_code)
    r = get("/wp/v2/widgets", a, context="edit")
    try:
        for w in r.json():
            s = json.dumps(w, ensure_ascii=False)
            if "/about/" in s:
                print("WIDGET", w.get("id"), w.get("sidebar"), w.get("id_base"))
        print("WIDGETS total", len(r.json()))
    except Exception:
        print("WIDGETS", r.status_code)
    for tp in ["/wp/v2/template-parts", "/wp/v2/navigation"]:
        r = get(tp, a, context="edit", per_page=100)
        try:
            for w in r.json():
                s = json.dumps(w, ensure_ascii=False)
                if "/about/" in s:
                    print("HIT", tp, w.get("id"), w.get("slug"))
            print(tp, "total", len(r.json()))
        except Exception:
            print(tp, r.status_code)


if __name__ == "__main__":
    a = auth()
    mode = os.environ.get("MODE", "inspect")
    if mode == "inspect":
        inspect(a)
    elif mode == "fix3":
        from drguyrofe_fix3 import apply as fx3  # noqa
        fx3(a)
    elif mode == "find":
        from drguyrofe_find import apply as fnd  # noqa
        fnd(a)
    elif mode == "snippet3":
        from drguyrofe_snippet3 import apply as sn3  # noqa
        sn3(a)
    elif mode == "snippet2":
        from drguyrofe_snippet2 import apply as sn2  # noqa
        sn2(a)
    elif mode == "snippet":
        from drguyrofe_snippet import apply as sn  # noqa
        sn(a)
    elif mode == "diag":
        from drguyrofe_diag import apply as diag  # noqa
        diag(a)
    else:
        from drguyrofe_about_apply import apply  # noqa
        apply(a)
