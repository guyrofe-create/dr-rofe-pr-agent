"""Read only: which key is drguyrofe.com, find the About page, list CMS collections. Writes nothing."""
import os, json
from urllib.parse import unquote
import requests
for prefix in ("WIX_PRIMARY_DRGUYROFE_COM", "WIX_DRGUYROFE_COM"):
    key, sid = os.environ.get(prefix + "_API"), os.environ.get(prefix + "_SITE_ID")
    if not key or not sid:
        print(prefix, "missing"); continue
    H = {"Authorization": key, "wix-site-id": sid, "Content-Type": "application/json"}
    r = requests.get("https://www.wixapis.com/site-properties/v4/properties", headers=H, timeout=60)
    print(prefix, "PROPS", r.status_code, (r.json().get("properties", {}).get("siteDisplayName") if r.ok else r.text[:200]))
    r = requests.post("https://www.wixapis.com/ricos/v1/site-context/static-pages/list", headers=H, json={"paging": {"limit": 100}}, timeout=60)
    print(prefix, "PAGES", r.status_code)
    if r.ok:
        for it in r.json().get("items", []):
            print("  PAGE", json.dumps({k: (unquote(str(v)) if isinstance(v, str) else v) for k, v in it.items()}, ensure_ascii=False)[:300])
    else:
        print("  ", r.text[:300])
    r = requests.get("https://www.wixapis.com/wix-data/v2/collections?paging.limit=100", headers=H, timeout=60)
    print(prefix, "COLLECTIONS", r.status_code)
    if r.ok:
        for c in r.json().get("collections", []):
            print("  COLL", c.get("id"), c.get("displayName"), c.get("collectionType"))
    else:
        print("  ", r.text[:300])
