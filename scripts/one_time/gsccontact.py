"""Read only: GSC queries for the contact page and homepage, plus search appearance. Writes nothing."""
import os, sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, unquote
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reputation_core.search_console import refresh_google_access_token, SEARCH_ANALYTICS_URL  # noqa
tok = refresh_google_access_token(os.environ["GOOGLE_OAUTH_CLIENT_ID"], os.environ["GOOGLE_OAUTH_CLIENT_SECRET"], os.environ["GOOGLE_OAUTH_REFRESH_TOKEN"])
H = {"Authorization": f"Bearer {tok}"}
site = "https://www.drguyrofe.com/"
def q(dims, days, filters=None):
    end = date.today() - timedelta(days=2); start = end - timedelta(days=days)
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims, "type": "web", "rowLimit": 25000, "dataState": "all"}
    if filters: body["dimensionFilterGroups"] = [{"filters": filters}]
    r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json=body)
    if r.status_code != 200:
        print("ERR", r.status_code, r.text[:200]); return []
    return r.json().get("rows", [])
def kind(p):
    p = unquote(p)
    if p.rstrip("/") in ("https://www.drguyrofe.com", "https://drguyrofe.com"): return "HOME"
    if "קשר" in p or "contact" in p.lower(): return "CONTACT"
    return None
for days in (480, 90):
    rows = q(["query", "page"], days)
    for k in ("CONTACT", "HOME"):
        sel = [r for r in rows if kind(r["keys"][1]) == k]
        print(f"=== {days}d {k}: queries {len(sel)} clicks {sum(r['clicks'] for r in sel)} impr {sum(r['impressions'] for r in sel)}")
        for r in sorted(sel, key=lambda r: (-r["clicks"], -r["impressions"]))[:25]:
            print("  ", r["keys"][0], "|", r["clicks"], r["impressions"], round(r["position"], 1))
    pages = q(["page"], days)
    for r in pages:
        if kind(r["keys"][0]):
            print(f"  PAGE {days}d", unquote(r["keys"][0]), r["clicks"], r["impressions"], round(r["position"], 1))
    sa = q(["searchAppearance"], days)
    print(f"=== {days}d searchAppearance:", [(r["keys"][0], r["clicks"], r["impressions"]) for r in sa])
