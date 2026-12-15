"""Replace the remaining 'מומחה בגינקולוגיה ומיילדות' lines in snippet 15 (home, blog, בדיקות). Lints first."""
import re, subprocess, sys
from pathlib import Path
from drguyrofe_about_update import get, post

ROLE = "יוצר תוכן רפואי, סופר ומפתח אפליקציות"


def apply(auth):
    code = get("/code-snippets/v1/snippets/15", auth).json()["code"]
    out = Path("backup"); out.mkdir(exist_ok=True)
    (out / "snippet15_before2.php").write_text(code, encoding="utf-8")
    new = code
    for name, pat, rep in [
        ("is-sentence", r"הוא מומחה בגינקולוגיה ומיילדות בישראל\.", "הוא " + ROLE + "."),
        ("comma-israel", r", מומחה בגינקולוגיה ומיילדות בישראל", ", " + ROLE),
        ("comma", r", מומחה בגינקולוגיה ומיילדות", ", " + ROLE),
    ]:
        new, n = re.subn(pat, rep, new)
        print("REPLACE", name, n)
    for m in re.finditer("מומחה בגינקולוגיה", new):
        print("LEFT ~", new[max(0, m.start() - 90):m.end() + 30].replace("\n", " "))
    for m in re.finditer(re.escape(ROLE), new):
        print("NOW ~", new[max(0, m.start() - 70):m.end() + 40].replace("\n", " ")[:200])
    (out / "snippet15_after2.php").write_text(new, encoding="utf-8")
    Path("/tmp/lint.php").write_text("<?php\n" + new, encoding="utf-8")
    lint = subprocess.run(["php", "-l", "/tmp/lint.php"], capture_output=True, text=True)
    print("LINT", lint.returncode, lint.stdout.strip()[:120], lint.stderr.strip()[:300])
    if lint.returncode != 0 or new == code:
        print("NOT SAVED"); sys.exit(1)
    r = post("/code-snippets/v1/snippets/15", auth, {"code": new})
    print("SAVE HTTP", r.status_code)
    after = get("/code-snippets/v1/snippets/15", auth).json()
    print("SAVED MATCH", after.get("code") == new, "ACTIVE", after.get("active"))
