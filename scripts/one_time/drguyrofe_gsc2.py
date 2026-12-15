"""Read only: Search Console numbers for homepage and categories 3 and 24."""
import os, sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reputation_core.search_console import refresh_google_access_token, SEARCH_ANALYTICS_URL  # noqa
from drguyrofe_about_update import auth, get

a = auth()
targets = {"/": "דף הבית"}
for cid in (3, 24):
    r = get("/wp/v2/categories", a, include=str(cid))
    try:
        c = r.json()[0]
    except Exception:
        print("CAT ERR", cid, r.status_code, r.text[:200]); continue
    path = unquote(c["link"]).split("drguyrofe.co.il", 1)[1]
    targets[path] = f"קטגוריה {cid}: {c['name']}"
    print("CAT", cid, c["name"], path)

tok = refresh_google_access_token(os.environ["GOOGLE_OAUTH_CLIENT_ID"], os.environ["GOOGLE_OAUTH_CLIENT_SECRET"], os.environ["GOOGLE_OAUTH_REFRESH_TOKEN"])
H = {"Authorization": f"Bearer {tok}"}
end = date.today() - timedelta(days=2)
start = end - timedelta(days=480)
site = "sc-domain:drguyrofe.co.il"
GYN = ("גינקולוג", "מיילד", "gynecolog", "gynaecolog", "obgyn", "ob-gyn")


def q(dims):
    out, sr = [], 0
    while True:
        r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "type": "web", "rowLimit": 25000, "startRow": sr, "dataState": "all"})
        r.raise_for_status()
        rows = r.json().get("rows", [])
        out += rows
        if len(rows) < 25000:
            return out
        sr += 25000


def match(page, path):
    p = unquote(page).split("drguyrofe.co.il", 1)[-1].split("?")[0].split("#")[0]
    return p == path or (path == "/" and p == "")


print("PERIOD", start, "to", end)
pages = q(["page"])
rows = q(["query", "page"])
for path, label in targets.items():
    pr = [r for r in pages if match(r["keys"][0], path)]
    print("TARGET", label, path)
    for r in pr:
        print(" PAGE", unquote(r["keys"][0]), "clicks", r["clicks"], "impr", r["impressions"], "pos", round(r["position"], 1))
    qr = sorted([r for r in rows if match(r["keys"][1], path)], key=lambda r: (-r["clicks"], -r["impressions"]))
    print(" QUERIES", len(qr), "clicks", sum(r["clicks"] for r in qr), "impr", sum(r["impressions"] for r in qr))
    for r in qr[:25]:
        print("  Q", r["keys"][0], "| clicks", r["clicks"], "| impr", r["impressions"], "| pos", round(r["position"], 1))
    g = [r for r in qr if any(w in r["keys"][0].lower() for w in GYN)]
    print(" GYN", len(g), "clicks", sum(r["clicks"] for r in g), "impr", sum(r["impressions"] for r in g))
    for r in g:
        print("  G", r["keys"][0], r["clicks"], r["impressions"], round(r["position"], 1))
