"""Read only: look for the owner/contact email of drguyrofe.com. Prints no keys or ids."""
import os, re, requests
TARGET = "guyrofe@gmail.com"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
p = "WIX_PRIMARY_DRGUYROFE_COM"
H = {"Authorization": os.environ[p + "_API"], "wix-site-id": os.environ[p + "_SITE_ID"], "Content-Type": "application/json"}
HA = dict(H); HA["wix-account-id"] = os.environ.get(p + "_ACCOUNT_ID", "")
def show(name, r):
    print(name, r.status_code)
    emails = sorted(set(EMAIL.findall(r.text)))
    print("  EMAILS", emails)
    print("  GUYROFE_GMAIL_PRESENT", TARGET in r.text.lower())
    if not r.ok:
        print("  ERR", r.text[:200])
r = requests.get("https://www.wixapis.com/site-properties/v4/properties", headers=H, timeout=60)
show("SITE_PROPERTIES", r)
if r.ok:
    pr = r.json().get("properties", {})
    print("  BUSINESS_NAME", pr.get("businessName"), "| EMAIL", pr.get("email"))
for name, hdr in (("CONTRIBUTORS_SITE", H), ("CONTRIBUTORS_ACCT", HA)):
    r = requests.get("https://www.wixapis.com/roles-management/v2/contributors/query", headers=hdr, timeout=60)
    show(name, r)
    if r.ok:
        print("  COUNT", len(r.json().get("contributors", [])))
