"""Replace the homepage line 'למידע מקצועי נוסף ולפרטי המרפאה' in snippet 15. Keeps the link. Lints first."""
import re, subprocess, sys
from pathlib import Path
from drguyrofe_about_update import get, post

OLD = "למידע מקצועי נוסף ולפרטי המרפאה"
NEW = "למידע נוסף על ד״ר גיא רופא"


def apply(auth):
    code = get("/code-snippets/v1/snippets/15", auth).json()["code"]
    out = Path("backup"); out.mkdir(exist_ok=True)
    (out / "snippet15_before3.php").write_text(code, encoding="utf-8")
    n = code.count(OLD)
    print("FOUND", n)
    for m in re.finditer(re.escape(OLD), code):
        print("CTX ~", code[max(0, m.start() - 120):m.end() + 160].replace("\n", " "))
    if n != 1:
        print("NOT SAVED (expected exactly 1)"); sys.exit(1)
    new = code.replace(OLD, NEW)
    (out / "snippet15_after3.php").write_text(new, encoding="utf-8")
    Path("/tmp/lint.php").write_text("<?php\n" + new, encoding="utf-8")
    lint = subprocess.run(["php", "-l", "/tmp/lint.php"], capture_output=True, text=True)
    print("LINT", lint.returncode, lint.stdout.strip()[:120], lint.stderr.strip()[:300])
    if lint.returncode != 0:
        print("NOT SAVED"); sys.exit(1)
    r = post("/code-snippets/v1/snippets/15", auth, {"code": new})
    print("SAVE HTTP", r.status_code)
    after = get("/code-snippets/v1/snippets/15", auth).json()
    print("SAVED MATCH", after.get("code") == new, "ACTIVE", after.get("active"))
