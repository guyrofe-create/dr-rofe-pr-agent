"""Read only. Search Console numbers and site facts for two pending changes:
guyrofe.com /אודות/ -> /profile/ redirect, and the author card on the
drguyrofe.co.il "משפחה בדרך" page. Writes nothing. Never prints credentials."""
import os
import re
import sys
import xmlrpc.client
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reputation_core.search_console import refresh_google_access_token, SEARCH_ANALYTICS_URL  # noqa
from drguyrofe_about_update import auth, get, UA  # noqa

tok = refresh_google_access_token(os.environ["GOOGLE_OAUTH_CLIENT_ID"], os.environ["GOOGLE_OAUTH_CLIENT_SECRET"], os.environ["GOOGLE_OAUTH_REFRESH_TOKEN"])
H = {"Authorization": f"Bearer {tok}"}
sites = requests.get("https://www.googleapis.com/webmasters/v3/sites", headers=H, timeout=30).json().get("siteEntry", [])
print("GSC SITES", [(s["siteUrl"], s.get("permissionLevel")) for s in sites])
end = date.today() - timedelta(days=2)
start = end - timedelta(days=480)
print("PERIOD", start, "to", end)


def q(site, dims):
    out, sr = [], 0
    while True:
        r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "type": "web", "rowLimit": 25000, "startRow": sr, "dataState": "all"})
        if r.status_code != 200:
            print("GSC ERR", site, r.status_code, r.text[:200])
            return out
        rows = r.json().get("rows", [])
        out += rows
        if len(rows) < 25000:
            return out
        sr += 25000


def report(site, host, paths):
    pages = q(site, ["page"])
    rows = q(site, ["query", "page"])
    for path in paths:
        def m(u):
            p = unquote(u).split(host, 1)[-1].split("?")[0].split("#")[0]
            return p.rstrip("/") == path.rstrip("/")
        print("TARGET", site, path)
        for r in [r for r in pages if m(r["keys"][0])]:
            print(" PAGE", unquote(r["keys"][0]), "clicks", r["clicks"], "impr", r["impressions"], "pos", round(r["position"], 1))
        qr = sorted([r for r in rows if m(r["keys"][1])], key=lambda r: (-r["clicks"], -r["impressions"]))
        print(" QUERIES", len(qr), "clicks", sum(r["clicks"] for r in qr), "impr", sum(r["impressions"] for r in qr))
        for r in qr[:15]:
            print("  Q", r["keys"][0], "| clicks", r["clicks"], "| impr", r["impressions"], "| pos", round(r["position"], 1))


def pick(host):
    for s in sites:
        if host in s["siteUrl"]:
            return s["siteUrl"]


# drguyrofe.co.il: the book page
a = auth()
r = get("/wp/v2/pages", a, search="משפחה בדרך", context="edit", _fields="id,link,slug,status,content,template,meta")
fam = []
try:
    fam = r.json()
except ValueError:
    print("FAM ERR", r.status_code)
for pg in fam:
    link = unquote(pg["link"])
    raw = pg["content"]["raw"]
    print("FAMPAGE", pg["id"], pg["status"], link, "len", len(raw), "tpl", pg.get("template"))
    for mm in re.finditer("רופא נשים", raw):
        s = raw[max(0, mm.start() - 220): mm.end() + 220].replace("\n", " ")
        print("  HIT at", mm.start(), "|", s)
    print("  COUNT", raw.count("רופא נשים"), "gyn-words", len(re.findall("גינקולוג|מיילד", raw)))
site_il = pick("drguyrofe.co.il")
if site_il and fam:
    report(site_il, "drguyrofe.co.il", [unquote(p["link"]).split("drguyrofe.co.il", 1)[1] for p in fam])

# guyrofe.com: about page and redirect ability
GU, GP = os.environ["WORDPRESS_GUYROFE_COM_USER"], os.environ["WORDPRESS_GUYROFE_COM_API"]
root = requests.get("https://guyrofe.com/wp-json/", headers=UA, timeout=30)
try:
    print("GUY NAMESPACES", root.json().get("namespaces"))
except ValueError:
    print("GUY ROOT non-json", root.status_code)


def xr(method, params):
    resp = requests.post("https://guyrofe.com/xmlrpc.php", data=xmlrpc.client.dumps(params, methodname=method, allow_none=True),
                         headers={**UA, "Content-Type": "text/xml"}, timeout=30)
    return xmlrpc.client.loads(resp.content)[0][0]


try:
    types = xr("wp.getPostTypes", (0, GU, GP))
    print("GUY POSTTYPES", sorted(types.keys()))
except Exception as e:
    print("GUY POSTTYPES ERR", type(e).__name__, str(e)[:150])
for path in ("/wp/v2/pages",):
    rr = requests.get("https://guyrofe.com/wp-json" + path, auth=(GU, GP), headers=UA, timeout=30,
                      params={"slug": "אודות", "context": "edit", "_fields": "id,link,status"})
    print("GUY ABOUT REST", rr.status_code, rr.text[:300])
for p in ("/redirection/v1/redirect", "/rankmath/v1/redirections", "/code-snippets/v1/snippets", "/wp/v2/plugins"):
    rr = requests.get("https://guyrofe.com/wp-json" + p, auth=(GU, GP), headers=UA, timeout=30, params={"per_page": 100})
    body = rr.text
    if p == "/wp/v2/plugins" and rr.status_code == 200:
        try:
            body = str([(x.get("plugin"), x.get("status")) for x in rr.json()])
        except ValueError:
            pass
    print("GUY PROBE", p, rr.status_code, body[:700])
for u in ("https://guyrofe.com/%D7%90%D7%95%D7%93%D7%95%D7%AA/", "https://guyrofe.com/about/"):
    rr = requests.get(u, headers={"Cache-Control": "no-cache"}, timeout=30, allow_redirects=False)
    print("GUY URL", unquote(u), rr.status_code, rr.headers.get("location"))
site_g = pick("guyrofe.com")
if site_g:
    report(site_g, "guyrofe.com", ["/אודות", "/about", "/profile"])
