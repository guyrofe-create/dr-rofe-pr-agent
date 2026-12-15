"""Read only: which drguyrofe.com queries depend on clinic/location/clinical words. Writes nothing."""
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
def q(dims, days):
    end = date.today() - timedelta(days=2); start = end - timedelta(days=days)
    out, sr = [], 0
    while True:
        r = requests.post(SEARCH_ANALYTICS_URL.format(site=quote(site, safe="")), headers=H, timeout=60, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "type": "web", "rowLimit": 25000, "startRow": sr, "dataState": "all"})
        if r.status_code != 200:
            print("ERR", r.status_code, r.text[:200]); return out
        rows = r.json().get("rows", []); out += rows
        if len(rows) < 25000: return out
        sr += 25000
LOC = ("תל אביב", "ת\"א", "תא", "tel aviv", "הברזל", "רמת החייל", "מרפאה", "קליניקה", "clinic", "תור", "טלפון", "054", "רופא נשים", "רופאת נשים", "גינקולוג", "gynecolog", "מיילד", "אולטרסאונד", "obgyn", "ob-gyn", "פרטי")
NAME = ("רופא", "rofe", "רופה")
def page_kind(p):
    p = unquote(p)
    if p.rstrip("/") in ("https://www.drguyrofe.com", "https://drguyrofe.com"): return "HOME"
    if "אודות" in p or "about" in p.lower(): return "ABOUT"
    if "/post/" in p: return "POST"
    return "OTHER:" + p.replace("https://www.drguyrofe.com", "")[:40]
for days in (480, 90):
    rows = q(["query", "page"], days)
    print(f"=== LAST {days} DAYS, rows {len(rows)}, clicks {sum(r['clicks'] for r in rows)}, impr {sum(r['impressions'] for r in rows)}")
    agg = {}
    for r in rows:
        k = page_kind(r["keys"][1]); a = agg.setdefault(k, [0, 0]); a[0] += r["clicks"]; a[1] += r["impressions"]
    for k, v in sorted(agg.items(), key=lambda x: -x[1][1])[:10]:
        print(" PAGEKIND", k, "clicks", v[0], "impr", v[1])
    loc = [r for r in rows if any(w in r["keys"][0].lower() for w in LOC)]
    print(" LOCATION/CLINICAL QUERIES", len(loc), "clicks", sum(r["clicks"] for r in loc), "impr", sum(r["impressions"] for r in loc))
    for r in sorted(loc, key=lambda r: (-r["clicks"], -r["impressions"]))[:25]:
        print("  LQ", r["keys"][0], "|", page_kind(r["keys"][1]), r["clicks"], r["impressions"], round(r["position"], 1))
    nm = [r for r in rows if any(w in r["keys"][0].lower() for w in NAME) and page_kind(r["keys"][1]) in ("HOME", "ABOUT")]
    print(" NAME QUERIES on HOME/ABOUT", len(nm), "clicks", sum(r["clicks"] for r in nm), "impr", sum(r["impressions"] for r in nm))
    for r in sorted(nm, key=lambda r: (-r["clicks"], -r["impressions"]))[:15]:
        print("  NQ", r["keys"][0], "|", page_kind(r["keys"][1]), r["clicks"], r["impressions"], round(r["position"], 1))
