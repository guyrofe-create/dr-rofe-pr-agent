"""Read only: GSC numbers for drguyrofe.com About page and Wix static-page SEO tags. Writes nothing."""
import os, sys, json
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
site = "https://www.drguyrofe.com/"
KEYS = ("about", "אודות", "%D7%90%D7%95%D7%93%D7%95%D7%AA")


def q(dims):
    out, sr = [], 0
    while True:
        r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "type": "web", "rowLimit": 25000, "startRow": sr, "dataState": "all"})
        if r.status_code != 200:
            print("GSC ERR", r.status_code, r.text[:300]); return out
        rows = r.json().get("rows", [])
        out += rows
        if len(rows) < 25000:
            return out
        sr += 25000


def is_about(p):
    p = unquote(p).lower()
    return any(k in p for k in ("about", "אודות"))

print("PERIOD", start, "to", end)
pages = q(["page"])
print("TOTAL PAGES", len(pages), "clicks", sum(r["clicks"] for r in pages))
for r in sorted(pages, key=lambda r: -r["impressions"])[:15]:
    print(" TOP", unquote(r["keys"][0]), r["clicks"], r["impressions"], round(r["position"], 1))
ab = [r for r in pages if is_about(r["keys"][0])]
for r in ab:
    print("ABOUT PAGE", unquote(r["keys"][0]), "clicks", r["clicks"], "impr", r["impressions"], "pos", round(r["position"], 1))
rows = q(["query", "page"])
qr = sorted([r for r in rows if is_about(r["keys"][1])], key=lambda r: (-r["clicks"], -r["impressions"]))
print("ABOUT QUERIES", len(qr), "clicks", sum(r["clicks"] for r in qr), "impr", sum(r["impressions"] for r in qr))
for r in qr[:30]:
    print(" Q", r["keys"][0], "|", unquote(r["keys"][1]), r["clicks"], r["impressions"], round(r["position"], 1))

for prefix in ("WIX_PRIMARY_DRGUYROFE_COM", "WIX_DRGUYROFE_COM"):
    key, sid = os.environ.get(prefix + "_API"), os.environ.get(prefix + "_SITE_ID")
    print("WIX", prefix, "key set", bool(key), "site set", bool(sid))
    if not key or not sid:
        continue
    WH = {"Authorization": key, "wix-site-id": sid, "Content-Type": "application/json"}
    r = requests.get("https://www.wixapis.com/promote/seo/v1/item-seo-tags/STATIC_PAGE", headers=WH, timeout=60)
    print(" LIST STATUS", r.status_code)
    if r.status_code != 200:
        print(" BODY", r.text[:400]); continue
    for it in r.json().get("itemSeoTags", []):
        title = [t.get("children") for t in it.get("resolvedTags", it.get("tags", [])) if t.get("type") == "title"]
        print(" ITEM", it.get("itemId"), "override", it.get("hasOverride"), "title", title[:1])
    print(" PAGING", json.dumps(r.json().get("pagingMetadata", {}))[:200])
