"""Read only: are drguyrofe.com and the archive site in the same Wix account? Prints no ids."""
import os, requests
a = os.environ.get("WIX_PRIMARY_DRGUYROFE_COM_ACCOUNT_ID", "")
b = os.environ.get("WIX_DRGUYROFE_COM_ACCOUNT_ID", "")
print("ACCOUNTS SET", bool(a), bool(b), "SAME ACCOUNT", a == b and bool(a))
for prefix in ("WIX_PRIMARY_DRGUYROFE_COM", "WIX_DRGUYROFE_COM"):
    H = {"Authorization": os.environ[prefix + "_API"], "wix-account-id": os.environ[prefix + "_ACCOUNT_ID"], "Content-Type": "application/json"}
    r = requests.post("https://www.wixapis.com/site-list/v2/sites/query", headers=H, json={"query": {"cursorPaging": {"limit": 50}}}, timeout=60)
    print(prefix, "SITE LIST", r.status_code)
    if r.ok:
        for s in r.json().get("sites", []):
            print("  SITE", s.get("displayName"), s.get("viewUrl"))
    else:
        print("  ", r.text[:200])
