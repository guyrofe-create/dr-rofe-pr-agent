#!/usr/bin/env python3
"""Generate reviewed medical drafts and publish approved drafts to Medium.

Scheduled runs generate a durable draft only. Publishing is a separate,
explicitly approved workflow-dispatch operation.
"""

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

import requests
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

try:
    from scripts.reputation_core.strategy import client_content_plan, load_client_profile
    from scripts.reputation_core.ai_usage import record_ai_usage
    from scripts.reputation_core.content_routing import topic_is_duplicate
    from scripts.reputation_core.topic_ledger import ledger_topic_values
    from scripts.reputation_core.medical_evidence import audit_medical_claim_sources
    from scripts.reputation_core.entity_contract import (
        apply_article_contract,
        audit_article_entity_contract,
    )
    from scripts.editorial_artifacts import (
        find_editorial_artifacts,
        strip_editorial_artifacts,
    )
    from scripts.publication_policy import (
        CTA_PROMPT,
        REPUTATION_KNOWLEDGE_PROMPT,
        enforce_publication_policy,
        prepare_for_publication,
    )
except ModuleNotFoundError:
    from reputation_core.strategy import client_content_plan, load_client_profile
    from reputation_core.ai_usage import record_ai_usage
    from reputation_core.content_routing import topic_is_duplicate
    from reputation_core.topic_ledger import ledger_topic_values
    from reputation_core.medical_evidence import audit_medical_claim_sources
    from reputation_core.entity_contract import (
        apply_article_contract,
        audit_article_entity_contract,
    )
    from editorial_artifacts import (
        find_editorial_artifacts,
        strip_editorial_artifacts,
    )
    from publication_policy import (
        CTA_PROMPT,
        REPUTATION_KNOWLEDGE_PROMPT,
        enforce_publication_policy,
        prepare_for_publication,
    )


CONTENT_PLAN = client_content_plan()
TOPICS = CONTENT_PLAN.get("topics", [])
TAGS = CONTENT_PLAN.get("tags", [])
MIN_ARTICLE_WORDS = 900
TARGET_ARTICLE_WORDS = "1100-1400"
MAX_ARTICLE_WORDS = 1800
LOG_LINES = []
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLIENT_PROFILE = load_client_profile()
CLIENT_FACTS = CLIENT_PROFILE["canonical_facts"]
TRUSTED_MEDICAL_SOURCE_DOMAINS = frozenset(
    {
        "who.int",
        "cdc.gov",
        "nih.gov",
        "ncbi.nlm.nih.gov",
        "medlineplus.gov",
        "fda.gov",
        "nhs.uk",
        "nice.org.uk",
        "gov.il",
        "health.gov.il",
        "acog.org",
        "rcog.org.uk",
        "figo.org",
        "asrm.org",
        "eshre.eu",
        "menopause.org",
        "ema.europa.eu",
        "ecdc.europa.eu",
        "cochranelibrary.com",
        "doi.org",
    }
)
OFFICIAL_MEDICAL_SOURCE_DOMAINS = TRUSTED_MEDICAL_SOURCE_DOMAINS - {
    "doi.org",
    "cochranelibrary.com",
}


def utc_now():
    return datetime.now(timezone.utc)


def content_is_frozen():
    path = PROJECT_ROOT / "data" / "command_center.json"
    try:
        with path.open("r", encoding="utf-8") as handle:
            return bool(json.load(handle).get("content_freeze"))
    except (OSError, ValueError, TypeError):
        return False


def log(msg):
    ts = utc_now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    LOG_LINES.append(line)


def write_run_log(path=None):
    output = Path(path or os.environ.get("RUN_LOG_PATH", "run_log.txt"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(LOG_LINES) + "\n", encoding="utf-8")
    return output


def draft_root():
    return Path(os.environ.get("CONTENT_DRAFT_DIR", "content_drafts"))


class TopicPoolExhausted(RuntimeError):
    """All configured subjects already exist in the durable draft history."""


def historical_topics(topic_ledger_path=None):
    """Return every durable topic, led by the unbounded editorial ledger."""
    root = draft_root()
    ledger_path = Path(
        topic_ledger_path
        or os.environ.get("CONTENT_TOPIC_LEDGER_PATH", "")
        or PROJECT_ROOT / "data" / "content_topic_ledger.json"
    )
    values = ledger_topic_values(ledger_path)
    try:
        index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        index = {"drafts": []}
    for item in index.get("drafts", []):
        values.extend([str(item.get("topic") or ""), str(item.get("title") or "")])
    for path in root.glob("*.md"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        topic = re.search(r"^topic:\s*(.+)$", text, flags=re.MULTILINE)
        title = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
        if topic:
            raw = topic.group(1).strip()
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                pass
            values.append(str(raw))
        if title:
            values.append(title.group(1).strip())
    return list(dict.fromkeys(value for value in values if value.strip()))


def stream_topic_policy(stream):
    policies = CONTENT_PLAN.get("stream_topic_policies") or {}
    try:
        return policies[stream]
    except KeyError as exc:
        raise ValueError(f"Missing topic policy for content stream: {stream}") from exc


def topic_matches_stream(topic, stream):
    """Apply the installation's public editorial scope before generation."""
    policy = stream_topic_policy(stream)
    required = [str(term).lower() for term in policy.get("required_terms_any", [])]
    searchable = str(topic or "").lower()
    return bool(searchable) and (
        not required or any(term in searchable for term in required)
    )


def selected_topic(now=None, *, stream="canonical_depth"):
    if not TOPICS:
        raise RuntimeError("installation has no approved content topics")
    now = now or utc_now()
    week = now.isocalendar()[1]
    day = now.weekday()
    start = (week * 3 + day) % len(TOPICS)
    history = historical_topics()

    ordered_indexes = [
        (start + offset) % len(TOPICS) for offset in range(len(TOPICS))
    ]
    never_used = [index for index in ordered_indexes if (
        topic_matches_stream(TOPICS[index], stream)
        and not any(topic_is_duplicate(TOPICS[index], prior) for prior in history)
    )]
    if never_used:
        index = never_used[0]
    else:
        raise TopicPoolExhausted(
            "all configured topics were already used; topic reuse is forbidden"
        )
    return index, TOPICS[index]


def propose_novel_topic(*, stream="canonical_depth"):
    """Ask for a new search intent and reject anything overlapping durable history."""
    from openai import OpenAI

    history = historical_topics()
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    forbidden = "\n".join(f"- {item}" for item in history)
    policy = stream_topic_policy(stream)
    role = policy["public_role"]
    catalog_lines = "\n".join(
        f"- {item['name']}: {item['url']} ({item['usage']})"
        for item in policy.get("catalog_sources", [])
    )
    catalog_instruction = (
        "\nלצורך גילוי רעיון בלבד, בדוק את האינדקס הציבורי הבא. "
        "אין להעתיק ממנו ואין להשתמש בו כמקור רפואי למאמר:\n"
        f"{catalog_lines}\n"
        if catalog_lines else ""
    )
    prompt = f"""הצע נושא אחד חדש למאמר רפואי בעברית.
תפקיד הנכס: {role}.
זרם התוכן: {stream}.
אסור לחזור, להרחיב, לנסח מחדש או להחליף זווית של אף נושא שכבר קיים.
בחר כוונת חיפוש רפואית מובחנת וספציפית שאינה חופפת לרשימה.
אל תציע חדשות, שירות, טיפול אישי או נושא שאינו ניתן לביסוס במקורות מוסדיים.
הנושא חייב להתאים במדויק לתפקיד הנכס המתואר לעיל.
{catalog_instruction}
החזר שורה אחת בלבד, ללא מספור וללא הסבר.

נושאים וכותרות שכבר שימשו ואסורים מעתה:
{forbidden}"""
    rejected_candidates = []
    max_attempts = 5
    for _attempt in range(max_attempts):
        request = {
            "model": os.environ.get("OPENAI_CONTENT_MODEL", "gpt-5.6"),
            "input": prompt,
            "reasoning": {"effort": "low"},
            "text": {"verbosity": "low"},
            "max_output_tokens": 500,
        }
        if catalog_lines:
            request["tools"] = [{"type": "web_search"}]
        response = client.responses.create(**request)
        record_ai_usage(
            response,
            operation="novel_topic_generation",
            model=os.environ.get("OPENAI_CONTENT_MODEL", "gpt-5.6"),
        )
        candidate = " ".join((response.output_text or "").strip().split())
        candidate = re.sub(r"^(?:[-*]|\d+[.)])\s*", "", candidate)
        if (
            4 <= len(candidate.split()) <= 18
            and topic_matches_stream(candidate, stream)
            and not any(topic_is_duplicate(candidate, prior) for prior in history)
            and not any(
                topic_is_duplicate(candidate, prior)
                for prior in rejected_candidates
            )
        ):
            digest = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
            return 80 + int(digest[:2], 16) % 10, candidate
        if candidate:
            rejected_candidates.append(candidate)
        rejected_list = "\n".join(
            f"- {item}" for item in rejected_candidates
        )
        prompt += (
            "\nההצעה האחרונה נדחתה כחופפת או לא תקינה. "
            "אל תחזור עליה ואל תציע וריאציה סמנטית שלה. "
            "בחר נושא מתחום אחר בתוך זרם התוכן.\n"
            f"מועמדים שנדחו ואסור להציע שוב:\n{rejected_list}"
        )
    raise RuntimeError(
        f"OpenAI could not propose a genuinely new topic after {max_attempts} "
        f"attempts; last candidate: {rejected_candidates[-1] if rejected_candidates else ''}"
    )


def topic_for_generation(
    now=None, *, stream="canonical_depth", topic_override=None
):
    if topic_override is not None:
        topic = " ".join(str(topic_override).split())
        if not topic_matches_stream(topic, stream):
            raise ValueError(
                f"Manual topic does not fit the approved {stream} content scope"
            )
        if any(topic_is_duplicate(topic, prior) for prior in historical_topics()):
            raise ValueError(
                "Manual topic overlaps an existing editorial topic; "
                "no draft was generated"
            )
        digest = hashlib.sha256(topic.encode("utf-8")).hexdigest()
        return 80 + int(digest[:2], 16) % 10, topic
    if stream == "canonical_depth":
        try:
            return selected_topic(now, stream=stream)
        except TopicPoolExhausted:
            pass
    return propose_novel_topic(stream=stream)


def clean_generated_markdown(content):
    content = (content or "").strip()
    fenced = re.fullmatch(
        r"```(?:markdown|md)?\s*\n?(.*?)\n?```\s*",
        content,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if fenced:
        content = fenced.group(1).strip()
    return content


def _source_domain(url):
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _domain_is_allowed(domain, allowed):
    return any(domain == item or domain.endswith(f".{item}") for item in allowed)


def medical_source_urls(content):
    match = re.search(
        r"^#{2,3}\s+מקורות\b(?P<section>.*)\Z",
        content,
        flags=re.MULTILINE | re.DOTALL,
    )
    if not match:
        return set()
    return {
        url.rstrip(".,;)")
        for url in re.findall(r"https?://[^\s>)\]]+", match.group("section"))
    }


def inline_medical_citations(content):
    """Return descriptive, external Markdown citations placed before Sources."""
    body = re.split(
        r"^#{2,3}\s+מקורות\b",
        content or "",
        maxsplit=1,
        flags=re.MULTILINE,
    )[0]
    citations = []
    for anchor, url in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", body):
        clean_url = url.rstrip(".,;)")
        if _source_domain(clean_url) == _source_domain(
            CLIENT_FACTS["canonical_site"]
        ):
            continue
        clean_anchor = " ".join(re.sub(r"[*_`#]", "", anchor).split())
        citations.append((clean_anchor, clean_url))
    return citations


def synchronize_inline_sources(content):
    """Copy every inline evidence URL into the final Sources list."""
    citations = inline_medical_citations(content)
    if not citations:
        return content
    source_urls = medical_source_urls(content)
    missing = []
    for anchor, url in citations:
        if url not in source_urls and url not in {item[1] for item in missing}:
            missing.append((anchor, url))
    # Editorial news links belong in the article body, not the medical
    # bibliography. Only approved evidence domains are synchronized here.
    missing = [
        (anchor, url) for anchor, url in missing
        if _domain_is_allowed(_source_domain(url), TRUSTED_MEDICAL_SOURCE_DOMAINS)
    ]
    if not missing:
        return content
    addition = "\n".join(f"- [{anchor}]({url})" for anchor, url in missing)
    return content.rstrip() + "\n" + addition + "\n"


def _descriptive_anchor(anchor):
    generic = {
        "כאן",
        "מקור",
        "למקור",
        "קישור",
        "למידע נוסף",
        "לחצו כאן",
        "read more",
        "source",
        "here",
    }
    normalized = " ".join((anchor or "").lower().split())
    return normalized not in generic and len(normalized) >= 10


def validate_generated_article(
    content,
    *,
    allowed_external_urls=None,
    required_urls=None,
):
    allowed_external_urls = {
        str(url).rstrip(".,;)")
        for url in (allowed_external_urls or [])
    }
    required_urls = {
        str(url).rstrip(".,;)")
        for url in (required_urls or [])
    }
    enforce_publication_policy(content)
    title = next(
        (
            line.removeprefix("#").strip()
            for line in content.splitlines()
            if re.match(r"^#\s+\S", line)
        ),
        "",
    )
    if not title:
        raise ValueError("generated article is missing an H1 title")
    plain_text = re.sub(r"https?://\S+", " ", content)
    plain_text = re.sub(r"[#*_`>\[\]()]+", " ", plain_text)
    word_count = len(re.findall(r"\S+", plain_text))
    if not MIN_ARTICLE_WORDS <= word_count <= MAX_ARTICLE_WORDS:
        raise ValueError(
            f"generated article has {word_count} words; "
            f"expected {MIN_ARTICLE_WORDS}-{MAX_ARTICLE_WORDS}"
        )
    if CONTENT_PLAN.get("medical_content") and not re.search(
        r"^#{2,3}\s+מקורות\b", content, flags=re.MULTILINE
    ):
        raise ValueError("generated medical article is missing a Sources section")
    all_urls = {
        url.rstrip(".,;)")
        for url in re.findall(r"https?://[^\s>)\]]+", content)
    }
    if CONTENT_PLAN.get("medical_content"):
        source_urls = medical_source_urls(content)
        if len(source_urls) < 2:
            raise ValueError(
                "generated medical article needs at least 2 direct source URLs"
            )
        untrusted = sorted(
            url
            for url in all_urls
            if _source_domain(url)
            != _source_domain(CLIENT_FACTS["canonical_site"])
            if url not in allowed_external_urls
            if not _domain_is_allowed(
                _source_domain(url), TRUSTED_MEDICAL_SOURCE_DOMAINS
            )
        )
        if untrusted:
            raise ValueError(
                "generated medical article contains a non-approved medical "
                f"source domain: {untrusted[0]}"
            )
        official_count = sum(
            _domain_is_allowed(
                _source_domain(url), OFFICIAL_MEDICAL_SOURCE_DOMAINS
            )
            for url in source_urls
        )
        if official_count < 2:
            raise ValueError(
                "generated medical article needs at least 2 official "
                "institutional medical sources"
            )
        inline_citations = inline_medical_citations(content)
        inline_urls = {url for _anchor, url in inline_citations}
        if len(inline_urls) < 2:
            raise ValueError(
                "generated medical article needs at least 2 inline evidence links"
            )
        official_inline_count = sum(
            _domain_is_allowed(
                _source_domain(url), OFFICIAL_MEDICAL_SOURCE_DOMAINS
            )
            for url in inline_urls
        )
        if official_inline_count < 2:
            raise ValueError(
                "generated medical article needs at least 2 inline official "
                "institutional evidence links"
            )
        if not inline_urls.issubset(source_urls):
            raise ValueError(
                "every inline evidence link must also appear in Sources"
            )
        if any(not _descriptive_anchor(anchor) for anchor, _url in inline_citations):
            raise ValueError(
                "inline evidence links need descriptive anchor text"
            )
        if any(urlparse(url).path in {"", "/"} for url in inline_urls):
            raise ValueError(
                "inline evidence links must point to a direct source page"
            )
        evidence_audit = audit_medical_claim_sources(content)
        if not evidence_audit["ready_for_medical_approval"]:
            missing_sections = sorted({
                item["section"] for item in evidence_audit["unsupported_claims"]
            })
            raise ValueError(
                "medical claim sections are missing direct inline evidence: "
                + ", ".join(missing_sections[:6])
            )
        missing_required = sorted(required_urls - all_urls)
        if missing_required:
            raise ValueError(
                "generated article is missing a required editorial URL: "
                f"{missing_required[0]}"
            )
    entity_report = audit_article_entity_contract(content, CLIENT_PROFILE)
    if not entity_report.passed:
        raise ValueError(
            "generated article failed entity contract: "
            + "; ".join(entity_report.errors)
        )
    return title, word_count


def generation_messages(base_prompt, previous_content=None, last_error=None):
    messages = [{"role": "user", "content": base_prompt}]
    if previous_content:
        messages.extend(
            [
                {"role": "assistant", "content": previous_content},
                {
                    "role": "user",
                    "content": (
                        "המאמר הזה לא עבר בקרת איכות: "
                        f"{last_error}. תקן במפורש את הכשל הזה, ואל תכתוב "
                        "במאמר דבר על התיקון: לא מה הוסר או הוחלף, לא גרסה "
                        "קודמת, ולא כללי בחירת המקורות (כגון מקורות מותרים "
                        "או מאושרים). הקורא רואה רק את המאמר המוגמר. אם קיים URL "
                        "מדומיין שאינו מאושר, הסר אותו ואת הייחוס אליו והחלף "
                        "אותו רק במקור מוסדי מאושר או DOI ישיר. אל תשאיר "
                        "קישורים לאתרי כנסים, חדשות או שיווק כמקור רפואי. "
                        "ודא שלפחות שני קישורים שונים למקורות רפואיים מוסדיים "
                        "רשמיים מופיעים גם בגוף וגם בסעיף המקורות. הוסף קישור "
                        "ישיר תומך לכל סעיף רפואי, כולל סעיף הסיכום. "
                        "אם חסר קישור חובה לכתבת החדשות, הכנס אותו בגוף "
                        "המאמר בניסוח טבעי, בלי להוסיף אותו לסעיף המקורות "
                        "ובלי לכתוב הערה על תפקיד הקישור. "
                        "ודא שכל קישור ראיות שמופיע בגוף מופיע באותו URL גם "
                        "בסעיף המקורות. לאחר התיקון, הרחב ושפר את אותו מאמר עד "
                        f"{TARGET_ARTICLE_WORDS} "
                        "מילים. שמור על הכותרת, המבנה והמידע הקיים, הוסף "
                        "הסברים שימושיים שאינם חוזרים על עצמם, ואל תתחיל "
                        "מאמר חדש. החזר רק את המאמר המורחב."
                    ),
                },
            ]
        )
    elif last_error:
        messages[0]["content"] += (
            "\n\nהניסיון הקודם נכשל: "
            f"{last_error}. ודא שהתשובה מלאה ועומדת בכל הדרישות."
        )
    return messages


def generate_article(
    topic,
    *,
    editorial_context=None,
    allowed_external_urls=None,
    required_urls=None,
    use_web_search=False,
):
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    content_kind = "מאמר רפואי מקצועי" if CONTENT_PLAN.get("medical_content") else "מאמר מקצועי"
    medical_rules = (
        "- כל טענה רפואית חייבת להישען על מקור רפואי סמכותי\n"
        '- הוסף בסוף סעיף "מקורות" ובו לפחות שני קישורים ישירים למקורות '
        "רפואיים מוסדיים רשמיים שעליהם מבוסס המאמר\n"
        "- מקורות מותרים בלבד: WHO, רשויות בריאות ממשלתיות, NIH/NCBI, "
        "CDC, FDA, NHS/NICE, משרד הבריאות הישראלי, EMA/ECDC, ACOG, "
        "RCOG, FIGO, ASRM, ESHRE, The Menopause Society, Cochrane "
        "ומאמרים מדעיים דרך DOI\n"
        "- אסור להשתמש כבסיס רפואי באתרי חדשות, בלוגים, רשתות חברתיות, "
        "אתרי מרפאות מסחריות, אתרי תוכן שיווקי או מקור שאינו ברשימה "
        "המאושרת"
        if CONTENT_PLAN.get("medical_content")
        else "- כל טענה מהותית חייבת להישען על מקור סמכותי"
    )
    base_prompt = f"""כתוב {content_kind} מוגמר ומוכן לפרסום בשפת {CONTENT_PLAN.get('language', 'he')} עבור {CLIENT_FACTS['primary_name']}.
התפקיד הנוכחי המאושר: {CLIENT_FACTS['current_role']}.

נושא: {topic}

דרישות:
- אורך יעד: {TARGET_ARTICLE_WORDS} מילים; לעולם לא פחות
  מ-{MIN_ARTICLE_WORDS} מילים, ובלי מלל מנופח או חזרות מלאכותיות
- שפה: עברית מקצועית אך נגישה לקהל רחב
- מבנה: כותרת ראשית H1, מבוא, 4-6 סעיפים עם כותרות H2, סיכום
- הכותרת תסתיים פעם אחת בלבד ב-"| {CLIENT_FACTS['primary_name']}"
- מיד לאחר הכותרת תופיע שורת מחבר מקושרת לפרופיל הרשמי
- לפני המקורות תופיע תיבת "על המחבר" עם התפקיד והסטטוס הנוכחיים המאושרים
- אין להזכיר את שם הלקוח בגוף המאמר; הוא יופיע רק בכותרת, בשורת המחבר ובתיבת המחבר
- שלב בגוף המאמר לפחות שני קישורים ישירים למקורות סמכותיים, צמודים לטענה
  שהם תומכים בה, עם טקסט עוגן תיאורי; אותם URLs יופיעו גם בסעיף המקורות
- בכל סעיף H2 הכולל טענה רפואית מהותית חייב להופיע לפחות קישור ראייתי ישיר
  בתוך אותו סעיף; רשימת מקורות בסוף אינה מחליפה תמיכה מקומית בטענות
- אל תשתמש בעוגנים גנריים כגון "כאן", "מקור" או "למידע נוסף", ואל תקשר
  לעמוד בית או לדף חיפוש במקום למסמך, להנחיה או למחקר המדויקים
- לטענות רפואיות העדף לפי הסדר: הנחיה מקצועית רשמית, סקירה שיטתית או מחקר
  ראשוני, ורשות בריאות; אתר חדשות אינו מקור רפואי גם אם הדומיין חזק
- אל תצטט עמודי כנס, מאגר תקצירים, אתר חדשות או דף אירוע כמקור רפואי; אם
  המחקר המקורי אינו זמין ב-DOI או במאגר מוסדי, אל תבסס עליו טענה. מותר
  ורצוי לכתוב לקורא הסתייגות עניינית (למשל שהמחקר המלא לא פורסם, או שהנתונים
  הם טענות מהכתבה ולא ממצאים שאומתו), אבל בלי להזכיר כללים פנימיים של בחירת
  מקורות כמו "מקורות מותרים" או "מאושרים"
- פתח בתשובה ישירה וקצרה לשאלה המרכזית ורק לאחר מכן הרחב
- השתמש בטבלה רק כאשר היא משפרת השוואה אמיתית; אין להוסיף טבלה לקישוט
- הוסף FAQ רק אם קיימות שאלות שימושיות שלא נענו היטב בגוף המאמר
- העדף מקורות ראשוניים ורשמיים, והפרד בבירור בין עובדות לבין ניתוח מקורי
- {CTA_PROMPT}
- {REPUTATION_KNOWLEDGE_PROMPT}
- אין להמציא נתונים, שיעורי הצלחה, תארים או ניסיון אישי
- אין להציג את הלקוח באופן שסותר את הסטטוס המאושר:
  {CLIENT_FACTS['public_status_he']}
- אין להזמין לייעוץ, ליצירת קשר או לקביעת תור
- אין לייחס ל{CLIENT_FACTS['primary_name']} אמירות, הדגשות או המלצות אישיות שלא סופקו
{medical_rules}
{editorial_context or ""}
- המאמר יוצג לקוראים כמו שהוא: אין לכתוב בו הערות עריכה או תהליך, ואין
  להזכיר טיוטה, ביקורת לפני פרסום, נוסח המיועד לפרסום או בדיקה שעוד נדרשת;
  הבהרה שהמידע כללי ואינו מחליף ייעוץ רפואי אישי מותרת
- פורמט: Markdown
- אין לעטוף את התשובה בבלוק קוד ואין לכתוב את המילה markdown

החזר רק את המאמר."""
    if required_urls:
        required_links = "\n".join(f"- {url}" for url in sorted(required_urls))
        base_prompt += (
            "\n\nקישורי עריכה שחובה לכלול בגוף המאמר כקישורי Markdown "
            "עם טקסט עוגן תיאורי, ולא רק ברשימת המקורות:\n"
            f"{required_links}\n"
            "אלה קישורים לכתבות חדשות שהמאמר מגיב עליהן, לא מקורות רפואיים: "
            "קשר אליהן בגוף המאמר בניסוח טבעי (למשל \"הכתבה ב-ynet\"), "
            "אל תכלול אותן בסעיף המקורות, ואל תכתוב במאמר הערה על תפקיד "
            "הקישור (כגון \"כתבה נבדקת\", \"קישור עריכתי\" או \"אינה "
            "משמשת מקור רפואי\")."
        )
    last_error = None
    previous_content = None
    max_attempts = 4
    for attempt in range(1, max_attempts + 1):
        content = request_generated_article(
            client,
            generation_messages(
                base_prompt,
                previous_content=previous_content,
                last_error=last_error,
            ),
            use_web_search=use_web_search,
        )
        content = apply_article_contract(
            clean_generated_markdown(content),
            CLIENT_PROFILE,
        )
        content = synchronize_inline_sources(content)
        content = strip_editorial_artifacts(content)
        if not content:
            last_error = "הוחזרה תשובה ריקה"
            continue
        previous_content = content
        try:
            leftover = find_editorial_artifacts(content)
            if leftover:
                raise ValueError(
                    "המאמר כולל הערות עריכה שאסור שיופיעו בפרסום: "
                    + " | ".join(leftover[:3])
                )
            title, word_count = validate_generated_article(
                content,
                allowed_external_urls=allowed_external_urls,
                required_urls=required_urls,
            )
            log(f"Draft quality passed: {word_count} words")
            return title, content
        except ValueError as exc:
            last_error = str(exc)
            log(
                f"Draft quality attempt {attempt}/{max_attempts} "
                f"failed: {last_error}"
            )

    raise RuntimeError(f"OpenAI draft failed quality checks: {last_error}")


def request_generated_article(client, messages, *, use_web_search=False):
    request = {
        "model": os.environ.get("OPENAI_CONTENT_MODEL", "gpt-5.6"),
        "input": messages,
        "reasoning": {"effort": "low"},
        "text": {"verbosity": "high"},
        "max_output_tokens": 4500,
    }
    if use_web_search:
        request["tools"] = [{"type": "web_search"}]
    response = client.responses.create(
        **request,
    )
    record_ai_usage(
        response,
        operation="article_generation",
        model=request["model"],
    )
    return response.output_text or ""


def draft_run_suffix(now):
    """Return a collision-resistant suffix for one explicit generation run."""
    github_run_id = re.sub(r"[^A-Za-z0-9_-]", "", os.environ.get("GITHUB_RUN_ID", ""))
    github_run_attempt = re.sub(
        r"[^A-Za-z0-9_-]", "", os.environ.get("GITHUB_RUN_ATTEMPT", "")
    )
    if github_run_id:
        return (
            f"run-{github_run_id}-attempt-{github_run_attempt}"
            if github_run_attempt
            else f"run-{github_run_id}"
        )
    return now.strftime("%H%M%S-%f")


def save_draft(topic_index, topic, title, content, now=None, metadata=None):
    now = now or utc_now()
    root = draft_root()
    root.mkdir(parents=True, exist_ok=True)
    path = root / (
        f"{now:%Y-%m-%d}-topic-{topic_index:02d}-{draft_run_suffix(now)}.md"
    )
    scheduling = dict(metadata or {})
    metadata_lines = "".join(
        f"{key}: {json.dumps(value, ensure_ascii=False)}\n"
        for key, value in scheduling.items()
    )
    metadata_block = (
        "<!--\n"
        "status: pending_medical_review\n"
        f"generated_at: {now.isoformat()}\n"
        f"topic: {topic}\n"
        f"{metadata_lines}"
        "-->\n\n"
    )
    body = content if re.search(r"^#\s+", content, flags=re.MULTILINE) else f"# {title}\n\n{content}"
    path.write_text(metadata_block + body.rstrip() + "\n", encoding="utf-8")
    update_draft_index(path, topic, title, content, now, metadata=scheduling)
    return path


def update_draft_index(
    path,
    topic,
    title,
    content,
    generated_at,
    metadata=None,
):
    index_path = draft_root() / "index.json"
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        payload = {"drafts": []}
    relative_path = path.as_posix()
    if not path.is_absolute():
        relative_path = path.as_posix()
    excerpt = re.sub(r"[#*_`>-]", "", content)
    excerpt = " ".join(excerpt.split())[:240]
    item = {
        "path": relative_path,
        "title": title,
        "topic": topic,
        "excerpt": excerpt,
        "generated_at": generated_at.isoformat(),
        **dict(metadata or {}),
    }
    drafts = [
        existing
        for existing in payload.get("drafts", [])
        if existing.get("path") != relative_path
    ]
    drafts.append(item)
    payload["drafts"] = sorted(
        drafts, key=lambda value: value.get("generated_at", ""), reverse=True
    )[:30]
    index_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def resolve_draft_path(value):
    if not value:
        raise ValueError("DRAFT_PATH is required in publish mode")
    root = draft_root().resolve()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    else:
        candidate = candidate.resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("DRAFT_PATH must be inside the content draft directory")
    if candidate.suffix.lower() != ".md" or not candidate.is_file():
        raise ValueError(f"Draft does not exist: {candidate}")
    return candidate


def load_draft(path):
    content = path.read_text(encoding="utf-8")
    content = re.sub(r"\A<!--.*?-->\s*", "", content, flags=re.DOTALL)
    title = next(
        (line.lstrip("#").strip() for line in content.splitlines() if line.startswith("#")),
        "",
    )
    if not title or not content.strip():
        raise ValueError(f"Draft is missing a Markdown title or body: {path}")
    return title, content.strip()


def record_publication(draft_path, url):
    draft_path = draft_path.resolve()
    try:
        draft_value = draft_path.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(
            "Published draft must be inside the project directory"
        ) from exc

    published_dir = draft_root() / "published"
    published_dir.mkdir(parents=True, exist_ok=True)
    output = published_dir / f"{draft_path.stem}.json"
    output.write_text(
        json.dumps(
            {
                "draft": draft_value,
                "published_at": utc_now().isoformat(),
                "url": url,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    index_path = draft_root() / "publications.json"
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        payload = {"publications": []}
    item = {
        "draft": draft_value,
        "published_at": utc_now().isoformat(),
        "url": url,
    }
    publications = [
        existing
        for existing in payload.get("publications", [])
        if existing.get("draft") != draft_value
    ]
    publications.append(item)
    payload["publications"] = publications
    index_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output


def publish_via_api(token, title, content):
    log("Using Method A: legacy Medium API token")
    resp = requests.get(
        "https://api.medium.com/v1/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    resp.raise_for_status()
    user_id = resp.json()["data"]["id"]
    resp = requests.post(
        f"https://api.medium.com/v1/users/{user_id}/posts",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={
            "title": title,
            "contentFormat": "markdown",
            "content": content,
            "tags": TAGS,
            "publishStatus": "public",
            "license": "all-rights-reserved",
        },
        timeout=30,
    )
    resp.raise_for_status()
    url = (resp.json().get("data") or {}).get("url")
    if not url or not url.startswith("https://medium.com/"):
        raise RuntimeError("Medium API did not return a published story URL")
    return url


def goto_with_retry(page, url, attempts=2):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            # Medium is a long-lived SPA. networkidle never becomes reliable.
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(1_500)
            return
        except Exception as exc:
            last_error = exc
            log(f"Navigation attempt {attempt}/{attempts} failed: {exc}")
            if attempt < attempts:
                page.wait_for_timeout(2_000)
    raise last_error


def save_medium_debug(page):
    try:
        Path("medium_debug.html").write_text(page.content(), encoding="utf-8")
        page.screenshot(path="medium_debug.png", full_page=True)
        log("Saved medium_debug.html and medium_debug.png")
    except Exception as exc:
        log(f"Could not save Medium diagnostics: {exc}")


def publish_via_cookie(sid, title, content_md):
    log("Using Method B: Medium session cookie")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"],
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            )
        )
        context.add_cookies(
            [
                {
                    "name": "sid",
                    "value": sid,
                    "domain": ".medium.com",
                    "path": "/",
                    "httpOnly": True,
                    "secure": True,
                }
            ]
        )
        page = context.new_page()
        page.set_default_timeout(30_000)

        try:
            log("Verifying Medium session...")
            goto_with_retry(page, "https://medium.com/me/stories/drafts")
            if any(part in page.url.lower() for part in ("signin", "login", "m/signin")):
                raise RuntimeError("Medium session expired; refresh the MEDIUM_SID secret")

            log("Opening Medium editor...")
            goto_with_retry(page, "https://medium.com/new-story")

            title_el = page.locator('h1[data-placeholder="Title"]').first
            title_el.wait_for(state="visible", timeout=30_000)
            log("Typing title and approved body...")
            title_el.click()
            title_el.fill(title)
            page.keyboard.press("Enter")

            plain = content_md
            for symbol in ("### ", "## ", "# ", "**", "__"):
                plain = plain.replace(symbol, "")
            page.keyboard.type(plain, delay=1)

            log("Publishing approved Medium draft...")
            first_publish = page.locator("button:has-text('Publish')").first
            first_publish.wait_for(state="visible", timeout=20_000)
            first_publish.click()
            confirm = page.locator("button:has-text('Publish now')").first
            confirm.wait_for(state="visible", timeout=20_000)
            editor_url = page.url
            confirm.click()
            page.wait_for_timeout(5_000)

            url = page.url
            if url == editor_url or "new-story" in url or url.endswith("/edit"):
                raise RuntimeError("Medium did not confirm publication with a story URL")
            if not url.startswith("https://medium.com/"):
                raise RuntimeError(f"Unexpected Medium result URL: {url}")
            log(f"Medium confirmed publication: {url}")
            return url
        except Exception:
            save_medium_debug(page)
            raise
        finally:
            browser.close()


def generate_mode():
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY secret is not set")
    index, topic = topic_for_generation()
    log(f"Topic: {topic}")
    log("Generating medical draft via OpenAI...")
    title, content = generate_article(topic)
    path = save_draft(index, topic, title, content)
    generated_path_file = os.environ.get("GENERATED_DRAFT_PATH_FILE")
    if generated_path_file:
        output = Path(generated_path_file)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(path.as_posix() + "\n", encoding="utf-8")
    log(f"Draft saved for medical review: {path}")
    log("No content was published")


def publish_mode():
    path = resolve_draft_path(os.environ.get("DRAFT_PATH"))
    title, content = load_draft(path)
    content = prepare_for_publication(content)
    medium_token = os.environ.get("MEDIUM_TOKEN")
    medium_sid = os.environ.get("MEDIUM_SID")
    if not medium_token and not medium_sid:
        raise RuntimeError("Set either MEDIUM_TOKEN or MEDIUM_SID in GitHub Secrets")
    log(f"Publishing approved draft: {path}")
    if medium_token:
        url = publish_via_api(medium_token, title, content)
    else:
        url = publish_via_cookie(medium_sid, title, content)
    result_path = record_publication(path, url)
    log(f"Publication recorded: {result_path}")


def main():
    LOG_LINES.clear()
    log(f"=== {CLIENT_PROFILE['display_name']} Content Workflow - Starting ===")
    log(f"Date: {utc_now():%Y-%m-%d %H:%M UTC}")

    if content_is_frozen():
        log("CONTENT FREEZE: generation and publication paused")
        return

    mode = os.environ.get("RUN_MODE", "generate").strip().lower()
    if mode == "generate":
        generate_mode()
    elif mode == "publish":
        publish_mode()
    else:
        raise ValueError(f"Unsupported RUN_MODE: {mode}")
    log("=== Done ===")


if __name__ == "__main__":
    exit_code = 0
    try:
        main()
    except Exception as exc:
        log(f"ERROR: {type(exc).__name__}: {exc}")
        exit_code = 1
    finally:
        write_run_log()
    raise SystemExit(exit_code)
