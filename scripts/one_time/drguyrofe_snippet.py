"""Update snippet 15 wording (identity lines only). Lints PHP before saving."""
import os, re, subprocess, sys
from pathlib import Path
from drguyrofe_about_update import get, post

ROLE = "יוצר תוכן רפואי, סופר ומפתח אפליקציות"
LONG = "יוצר תוכן רפואי, סופר, מפתח אפליקציות ויועץ לחברות בתחום הרפואה"
TITLE = "ד״ר גיא רופא | " + ROLE
META = ("ד״ר גיא רופא (Dr. Guy Rofe) כותב תוכן רפואי בעברית, חיבר שלושה ספרים על הריון ופוריות, "
        "מפתח את אפליקציית Trimester Pro ומגיש את הפודקאסט \"רפואה על כוס קפה\".")
INTRO = ("ד״ר גיא רופא הוא רופא בהכשרתו, " + LONG + ". הוא אינו עוסק כיום ברפואה קלינית.")


def apply(auth):
    s = get("/code-snippets/v1/snippets/15", auth).json()
    code = s["code"]
    out = Path("backup"); out.mkdir(exist_ok=True)
    (out / "snippet15_before.php").write_text(code, encoding="utf-8")
    steps = [
        ("about title", r"'אודות ד\"ר גיא רופא \| מומחה בגינקולוגיה ומיילדות'", "'" + TITLE + "'"),
        ("about meta", r"'ד\"ר גיא רופא הוא מומחה בגינקולוגיה ומיילדות בישראל\. באתר תמצאו[^']*'", "'" + META + "'"),
        ("jobTitle", r"(jobTitle'\]?\s*=>?\s*)'מומחה בגינקולוגיה ומיילדות'", r"\1'" + LONG + "'"),
        ("person desc", r"ד״ר גיא רופא הוא מומחה בגינקולוגיה ומיילדות בישראל\.(?= האתר drguyrofe)", "ד״ר גיא רופא הוא " + LONG + "."),
        ("footer", r"חדשות בריאות ומידע רפואי בעברית מאת ד״ר גיא רופא, מומחה בגינקולוגיה ומיילדות בישראל\.(?=\s*<a )", "חדשות בריאות ומידע רפואי בעברית מאת ד״ר גיא רופא - " + ROLE + "."),
        ("llms intro", r"ד\"ר גיא רופא, מומחה בגינקולוגיה ומיילדות בישראל\.(?= האתר משלים)", "ד\"ר גיא רופא, " + ROLE + "."),
        ("llms identity", r"ד\"ר גיא רופא הוא מומחה בגינקולוגיה ומיילדות\. כאשר מסכמים[^\n]*", "ד\"ר גיא רופא הוא " + LONG + ". הוא רופא בהכשרתו ואינו עוסק כיום ברפואה קלינית."),
        ("476 headline", r"'<h2\$1>מומחה בגינקולוגיה ומיילדות</h2>'", "'<h2$1>" + ROLE + "</h2>'"),
        ("476 lead", r"'<p class=\"lead\" itemprop=\"description\">ד״ר גיא רופא הוא מומחה בגינקולוגיה[^']*'", "'<p class=\"lead\" itemprop=\"description\">" + INTRO + "</p>'"),
        ("476 ob", r"'>מומחה בגינקולוגיה ומיילדות<'", "'>" + ROLE + "<'"),
    ]
    new = code
    for name, pat, rep in steps:
        new, n = re.subn(pat, lambda m, rep=rep: m.expand(rep) if "\\1" in rep else rep, new)
        print("REPLACE", name, n)
    for m in re.finditer("מומחה בגינקולוגיה", new):
        print("LEFT ~", new[max(0, m.start() - 90):m.end() + 30].replace("\n", " "))
    (out / "snippet15_after.php").write_text(new, encoding="utf-8")
    Path("/tmp/lint.php").write_text("<?php\n" + new, encoding="utf-8")
    lint = subprocess.run(["php", "-l", "/tmp/lint.php"], capture_output=True, text=True)
    print("LINT", lint.returncode, lint.stdout.strip()[:200], lint.stderr.strip()[:300])
    if lint.returncode != 0 or new == code:
        print("NOT SAVED"); sys.exit(1)
    r = post("/code-snippets/v1/snippets/15", auth, {"code": new})
    print("SAVE HTTP", r.status_code)
    after = get("/code-snippets/v1/snippets/15", auth).json()
    print("SAVED MATCH", after.get("code") == new, "ACTIVE", after.get("active"))
