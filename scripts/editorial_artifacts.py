"""Keep editorial-process language out of published articles.

Generated articles sometimes leak notes meant for the editor, such as
"כל טענה רפואית מחייבת ביקורת אנושית לפני פרסום" or "הטיוטה נועדה...".
Readers of a published article should never see draft or review notes.

``find_editorial_artifacts`` reports such sentences, and
``strip_editorial_artifacts`` removes them conservatively: it drops the review
clause and keeps the general-information disclaimer when one is present.
"""
from __future__ import annotations

import re

# Phrases that only make sense before publication. Kept narrow on purpose so
# that ordinary medical text (for example "טיוטת הנחיה של FDA") still passes.
ARTIFACT_PATTERNS = (
    re.compile(r"לפני\s+(?:ה)?פרסום"),
    re.compile(r"(?:^|[\s*>(\"'״])(?:ה|ב|מה|שבה|ל)טיוטה(?=$|[\s.,:;!?*)\"'״])"),
    re.compile(r"טיוטה\s+זו"),
    re.compile(r"המיועד(?:ת|ים|ות)?\s+לפרסום"),
    re.compile(r"החלטת\s+פרסום"),
    re.compile(r"\bbefore\s+publication\b", re.IGNORECASE),
    re.compile(r"\bthis\s+draft\b", re.IGNORECASE),
    # Notes about the role of the news item that a health-news article reacts to.
    re.compile(r"(?:כתב(?:ה|ת)\S*|הכתבה)\s+(?:\S+\s+)?(?:ה|ש)?נבדק(?:ת|ה)(?!\S)"),
    re.compile(r"קישור\s+עריכתי|הקשר\s+(?:עריכתי|מערכתי)|הדיון\s+העריכתי"),
    re.compile(r"מושא\s+הניתוח"),
    # "Not a medical source" counts as a note only when it speaks about the
    # news item or the link, or about the role something plays ("משמשת כמקור").
    # A reader caveat such as "פוסט ברשת אינו מקור רפואי אמין" passes.
    re.compile(
        r"(?=[^.!?]*(?:כתב(?:ה|ת)|קישור|הקישור))[^.!?]*"
        r"(?:אינה|אינו|ולא|לא)\s+(?:משמש(?:ת)?\s+(?:כאן\s+)?)?(?:כ)?מקור\s+"
        r"(?:רפואי|לראיות|ראייתי)"
    ),
    re.compile(r"(?:אינה|אינו)\s+משמש(?:ת)?\s+(?:כאן\s+)?(?:כ)?מקור\s+(?:רפואי|לראיות|ראייתי)"),
    # Notes about how the article was prepared: what was removed or replaced,
    # an earlier version, or the pipeline's own source rules.
    # Each needs words about the text itself, so that "הגידול הוסר לחלוטין"
    # or "בגרסה הקודמת של ההנחיה" in medical text pass.
    re.compile(r"(?:ב|מה|ה)?גרסה\s+(?:ה)?קודמת\s+של\s+(?:ה)?(?:מאמר|טקסט|נוסח|טיוטה)"),
    re.compile(r"הקישור\s+הקודם"),
    re.compile(
        r"(?=[^.!?]*(?:קישור|ייחוס|הפניה|דומיין|המסמך|מקור))[^.!?]*"
        r"הוסר(?:ה|ו)?\s+(?:במפורש|לחלוטין|מהמאמר|מהטקסט|מהנוסח)"
    ),
    re.compile(r"רשימת\s+המקורות(?:\s+\S+)?\s+המאושרים"),
    re.compile(r"בקרת\s+(?:ה)?מקורות"),
    re.compile(r"בעת\s+הכנת\s+(?:ה)?(?:מאמר|טקסט|נוסח)"),
    # "Serves here only as ..." describes the role of something in the article.
    re.compile(
        r"(?=[^.!?]*(?:כתב(?:ה|ת)|קישור|הכותרת))[^.!?]*"
        r"משמש(?:ת|ים|ות)?\s+כאן\s[^.!?]*(?:בלבד|מקור\s+רפואי)"
    ),
)

# Pipeline jargon inside a sentence that is otherwise a useful caveat for the
# reader ("המקורות המותרים", "אתר מוסדי מאושר"). It is not a note, so it never
# blocks anything; strip_editorial_artifacts rewrites it in place so the
# caveat stays and only the jargon goes.
_JARGON_RENAMES = (
    (re.compile(r"\s*במסגרת\s+המקורות\s+(?:ה)?מותרים"), ""),
    (re.compile(r"(מקור|אתר|מאגר|פרסום)\s+מוסדי\s+(?:ה)?מאושר"), r"\1 מוסדי"),
    (re.compile(r"(ה)(מקור|אתר|מאגר|פרסום)\s+המוסדי\s+המאושר"), r"\1\2 המוסדי"),
)

# News-item wording that can be fixed in place instead of dropping the sentence.
_NEWS_RENAMES = (
    (re.compile(r"כתבת החדשות (?:ה|ש)נבדק(?:ת|ה)(?!\S)"), "כתבת החדשות"),
    (re.compile(r"כתבת הבריאות (?:ה|ש)נבדק(?:ת|ה)(?!\S)"), "כתבת הבריאות"),
    (re.compile(r"הכתבה (?:ה|ש)נבדק(?:ת|ה)(?!\S)"), "הכתבה"),
    (re.compile(r"כתבת (\S+) (?:ה|ש)נבדק(?:ת|ה)(?!\S)"), r"כתבת \1"),
)

# Trailing review clauses, removed from the end of an otherwise useful sentence.
_REVIEW_CLAUSES = (
    re.compile(r",?\s+(?:ו|ולכן\s+)?כל\s+(?:ה)?טענ[^.]*$"),
    re.compile(r",?\s+ו(?:מחייב|מחייבת|מחייבים|מחייבות)\s[^.]*$"),
    re.compile(r",?\s+ויש\s+להעביר\S*\s[^.]*$"),
)

# "הטיוטה" is feminine and "המאמר" is masculine, so verbs that follow change too.
_MASCULINE = {
    "נועדה": "נועד",
    "ונועדה": "ונועד",
    "מיועדת": "מיועד",
    "מספקת": "מספק",
    "ומספקת": "ומספק",
    "מבוססת": "מבוסס",
    "אינה": "אינו",
    "ואינה": "ואינו",
    "מחייבת": "מחייב",
    "ומחייבת": "ומחייב",
}

_LINE_PREFIX = re.compile(r"^(\s*(?:>\s*)?(?:\*\*[^*]+:\*\*\s*)?(?:\*\*|\*)?)")
_LINE_SUFFIX = re.compile(r"((?:\*\*|\*)?\s*)$")


def is_editorial_artifact(text: str) -> bool:
    return any(pattern.search(text or "") for pattern in ARTIFACT_PATTERNS)


def _sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+", text) if part]


def find_editorial_artifacts(content: str) -> list[str]:
    """Return every sentence in ``content`` that reads as an editorial note."""
    found = []
    for line in (content or "").splitlines():
        if not is_editorial_artifact(line):
            continue
        prefix = _LINE_PREFIX.match(line).group(1)
        if is_editorial_artifact(prefix):
            # A labelled line such as "**כתבה נבדקת ...:** [link]" is a note as a whole.
            found.append(prefix.strip(" >*").rstrip(":").strip())
        body = line[len(prefix):]
        for sentence in _sentences(body.strip()):
            if is_editorial_artifact(sentence):
                found.append(sentence.rstrip("* ").strip())
    return found


def rewrite_sentence(sentence: str) -> str:
    """Return the sentence without its editorial note, or "" to drop it."""
    if not is_editorial_artifact(sentence):
        return sentence
    for pattern, replacement in _NEWS_RENAMES:
        sentence = pattern.sub(replacement, sentence)
    if not is_editorial_artifact(sentence):
        return sentence
    match = re.match(r"^(טיוטה זו|הטיוטה|המידע בטיוטה זו)\s", sentence)
    if match:
        if match.group(1).startswith("המידע"):
            sentence = sentence.replace("המידע בטיוטה זו", "המידע במאמר זה", 1)
        else:
            subject = "מאמר זה" if match.group(1) == "טיוטה זו" else "המאמר"
            sentence = sentence.replace(match.group(1), subject, 1)
            sentence = " ".join(_MASCULINE.get(word, word) for word in sentence.split(" "))
        if not is_editorial_artifact(sentence):
            return sentence
    core = sentence.rstrip(".").rstrip()
    for clause in _REVIEW_CLAUSES:
        shorter = clause.sub("", core)
        if shorter != core:
            shorter = shorter.strip().rstrip(",")
            if len(shorter.split()) >= 4 and not is_editorial_artifact(shorter):
                return shorter + "."
            break
    return ""


def has_pipeline_jargon(text: str) -> bool:
    return any(pattern.search(text or "") for pattern, _ in _JARGON_RENAMES)


def remove_pipeline_jargon(text: str) -> str:
    """Rewrite the pipeline's internal source-rule wording in plain words."""
    for pattern, replacement in _JARGON_RENAMES:
        text = pattern.sub(replacement, text)
    return text


def strip_editorial_artifacts(content: str) -> str:
    """Remove editorial notes from Markdown, line by line, keeping formatting."""
    lines_out = []
    for line in remove_pipeline_jargon(content or "").splitlines():
        if not is_editorial_artifact(line):
            lines_out.append(line)
            continue
        prefix = _LINE_PREFIX.match(line).group(1)
        if is_editorial_artifact(prefix):
            # A labelled line such as "**כתבה נבדקת ...:** [link]" is a note as a whole.
            continue
        rest = line[len(prefix):]
        suffix = _LINE_SUFFIX.search(rest).group(1)
        body = rest[: len(rest) - len(suffix)] if suffix else rest
        kept = [new for new in (rewrite_sentence(s) for s in _sentences(body)) if new]
        if kept:
            lines_out.append(prefix + " ".join(kept) + suffix)
        elif suffix.strip() and not prefix.strip("> ").strip() and lines_out:
            # Keep the closing emphasis marker of a paragraph that began earlier.
            lines_out[-1] = lines_out[-1].rstrip() + suffix.strip()
    cleaned = "\n".join(lines_out)
    if content.endswith("\n"):
        cleaned += "\n"
    return cleaned


_HTML_BLOCK = re.compile(r"(<(p|li|h[1-6]|blockquote)\b[^>]*>)(.*?)(</\2>)", re.DOTALL)


def strip_editorial_artifacts_html(html: str) -> str:
    """Remove editorial notes from simple HTML, one block element at a time."""

    def clean(match: re.Match) -> str:
        opening, _tag, inner, closing = match.groups()
        if not is_editorial_artifact(inner):
            return match.group(0)
        kept = [new for new in (rewrite_sentence(s) for s in _sentences(inner.strip())) if new]
        return opening + " ".join(kept) + closing if kept else ""

    return _HTML_BLOCK.sub(clean, remove_pipeline_jargon(html or ""))
