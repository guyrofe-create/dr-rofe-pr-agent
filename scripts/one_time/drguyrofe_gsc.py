"""Read only: Search Console numbers for the drguyrofe.co.il About page."""
import os, sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reputation_core.search_console import refresh_google_access_token, SEARCH_ANALYTICS_URL  # noqa

tok = refresh_google_access_token(os.environ["GOOGLE_OAUTH_CLIENT_ID"], os.environ["GOOGLE_OAUTH_CLIENT_SECRET"], os.environ["GOOGLE_OAUTH_REFRESH_TOKEN"])
H = {"Authorization": f"Bearer {tok}"}
end = date.today() - timedelta(days=2)
start = end - timedelta(days=480)
GYN = ("גינקולוג", "מיילד", "gynecolog", "gynaecolog", "obgyn", "ob-gyn", "נשים")


def q(site, dims):
    out, startrow = [], 0
    while True:
        r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "type": "web", "rowLimit": 25000, "startRow": startrow, "dataState": "all"})
        if r.status_code != 200:
            print(site, dims, "HTTP", r.status_code)
            return None
        rows = r.json().get("rows", [])
        out += rows
        if len(rows) < 25000:
            return out
        startrow += 25000


def is_about(p):
    return "/אודות" in unquote(p)


print("PERIOD", start, "to", end)
for site in ["sc-domain:drguyrofe.co.il", "https://www.drguyrofe.co.il/", "https://drguyrofe.co.il/"]:
    pages = q(site, ["page"])
    if pages is None:
        continue
    ab = [r for r in pages if is_about(r["keys"][0])]
    print("SITE", site)
    for r in ab:
        print(" PAGE", unquote(r["keys"][0]), "clicks", r["clicks"], "impr", r["impressions"], "pos", round(r["position"], 1))
    rows = q(site, ["query", "page"]) or []
    qr = [r for r in rows if is_about(r["keys"][1])]
    qr.sort(key=lambda r: (-r["clicks"], -r["impressions"]))
    print(" QUERIES", len(qr), "sum clicks", sum(r["clicks"] for r in qr), "sum impr", sum(r["impressions"] for r in qr))
    for r in qr:
        print("  Q", r["keys"][0], "| clicks", r["clicks"], "| impr", r["impressions"], "| pos", round(r["position"], 1))
    g = [r for r in qr if any(w in r["keys"][0].lower() for w in GYN)]
    print(" GYN queries", len(g), "clicks", sum(r["clicks"] for r in g), "impr", sum(r["impressions"] for r in g))
    for r in g:
        print("  G", r["keys"][0], r["clicks"], r["impressions"])
    break
