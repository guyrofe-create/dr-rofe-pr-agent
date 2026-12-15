"""One-time, approved by Guy Dec 15, 2026: on drguyrofe.co.il page 855 ("משפחה בדרך")
change only the author card line "רופא נשים" to the approved wording. Nothing else."""
import json
import sys
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drguyrofe_about_update import auth, get, post  # noqa

PID = 855
OLD = "רופא נשים, יוצר תוכן רפואי, ומנחה הפודקאסט"
NEW = "יוצר תוכן רפואי, סופר ומפתח אפליקציות, ומנחה הפודקאסט"
a = auth()
r = get(f"/wp/v2/pages/{PID}", a, context="edit", _fields="id,link,status,content")
pg = r.json()
raw = pg["content"]["raw"]
link = unquote(pg["link"])
print("PAGE", PID, pg["status"], link, "len", len(raw), "old count", raw.count(OLD), "gyn count", raw.count("רופא נשים"))
if "משפחה-בדרך" not in link or raw.count(OLD) != 2 or raw.count("רופא נשים") != 2:
    print("UNEXPECTED STATE, nothing written")
    sys.exit(1)
bk = Path(__file__).resolve().parent / "backup"
bk.mkdir(exist_ok=True)
(bk / "famcard_before.json").write_text(json.dumps({"id": PID, "raw": raw}, ensure_ascii=False))
new = raw.replace(OLD, NEW)
w = post(f"/wp/v2/pages/{PID}", a, {"content": new})
print("SAVE", w.status_code)
after = get(f"/wp/v2/pages/{PID}", a, context="edit", _fields="content").json()["content"]["raw"]
print("MATCH", after == new, "gyn left", after.count("רופא נשים"), "new count", after.count(NEW), "len", len(after))
