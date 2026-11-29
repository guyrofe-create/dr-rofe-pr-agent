"""Apply one narrowly scoped, verified edit to an existing Wix Blog post."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests


API_ROOT = "https://www.wixapis.com"
TARGET_URL = "https://baby-booom.co.il/"
ANCHOR_TEXT = "מציאת שותף להורות משותפת"
INSERT_AFTER = "המטרה היא לשמר את פוטנציאל הפוריות לעתיד"
PREFIX = (
    "שימור פוריות הוא הליך רפואי לשימור אפשרות ביולוגית לעתיד. "
    "בנפרד ממנו, מי ששוקלת הורות מחוץ למסגרת זוגית יכולה לבחון גם "
)
SUFFIX = (
    " — מסלול משפחתי ומשפטי שאינו טיפול רפואי ואינו תחליף "
    "לייעוץ רפואי או משפטי."
)


def _headers() -> dict[str, str]:
    api_key = os.environ.get("WIX_PRIMARY_DRGUYROFE_COM_API", "").strip()
    site_id = os.environ.get("WIX_PRIMARY_DRGUYROFE_COM_SITE_ID", "").strip()
    if not api_key or not site_id:
        raise RuntimeError("Primary Wix credentials are not configured")
    return {
        "Authorization": api_key,
        "wix-site-id": site_id,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _raise(response, action: str) -> None:
    if response.status_code < 400:
        return
    try:
        detail = json.dumps(response.json(), ensure_ascii=False)[:1000]
    except (TypeError, ValueError):
        detail = response.text[:1000]
    raise RuntimeError(f"Wix {action} failed: HTTP {response.status_code}: {detail}")


def _text(node: dict) -> str:
    own = str((node.get("textData") or {}).get("text") or "")
    return own + "".join(_text(child) for child in node.get("nodes") or [])


def _all_nodes(node: dict):
    yield node
    for child in node.get("nodes") or []:
        yield from _all_nodes(child)


def _target_links(document: dict) -> list[dict]:
    matches = []
    for root in document.get("nodes") or []:
        for node in _all_nodes(root):
            if node.get("type") != "TEXT":
                continue
            for decoration in (node.get("textData") or {}).get("decorations") or []:
                link = ((decoration.get("linkData") or {}).get("link") or {})
                if link.get("url", "").rstrip("/") == TARGET_URL.rstrip("/"):
                    matches.append({"text": (node.get("textData") or {}).get("text"), "link": link})
    return matches


def _id() -> str:
    return str(uuid.uuid4())


def build_paragraph() -> dict:
    return {
        "_id": _id(),
        "type": "PARAGRAPH",
        "paragraphData": {},
        "nodes": [
            {"_id": _id(), "type": "TEXT", "textData": {"text": PREFIX}},
            {
                "_id": _id(),
                "type": "TEXT",
                "textData": {
                    "text": ANCHOR_TEXT,
                    "decorations": [
                        {
                            "type": "LINK",
                            "linkData": {
                                "link": {
                                    "url": TARGET_URL,
                                    "target": "BLANK",
                                    "rel": {"nofollow": True},
                                }
                            },
                        }
                    ],
                },
            },
            {"_id": _id(), "type": "TEXT", "textData": {"text": SUFFIX}},
        ],
    }


def insert_once(document: dict) -> tuple[dict, bool]:
    existing = _target_links(document)
    if existing:
        valid = any(
            item["text"] == ANCHOR_TEXT
            and (item["link"].get("rel") or {}).get("nofollow") is True
            for item in existing
        )
        if not valid:
            raise RuntimeError("Target URL already exists with unexpected anchor or rel metadata")
        return copy.deepcopy(document), False

    updated = copy.deepcopy(document)
    roots = updated.get("nodes") or []
    positions = [index for index, node in enumerate(roots) if INSERT_AFTER in _text(node)]
    if len(positions) != 1:
        raise RuntimeError(f"Expected one insertion marker, found {len(positions)}")
    roots.insert(positions[0] + 1, build_paragraph())
    updated["nodes"] = roots
    return updated, True


def _digest(value: dict) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _get_post(slug: str, *, session=requests) -> dict:
    response = session.get(
        f"{API_ROOT}/blog/v3/posts/slugs/{quote(slug, safe='')}",
        headers=_headers(),
        params=[("fieldsets", "RICH_CONTENT"), ("fieldsets", "URL")],
        timeout=30,
    )
    _raise(response, "published post lookup")
    post = (response.json() or {}).get("post") or {}
    if not post.get("id") or not post.get("richContent"):
        raise RuntimeError("Wix returned no identifiable post or rich content")
    return post


def _live_link_visible(public_url: str, *, session=requests) -> bool:
    response = session.get(public_url, timeout=30)
    response.raise_for_status()
    body = response.text
    return ANCHOR_TEXT in body and TARGET_URL.rstrip("/") in body


def edit(slug: str, public_url: str, receipt_path: Path, *, session=requests) -> dict:
    before = _get_post(slug, session=session)
    if before.get("slug") != slug:
        raise RuntimeError("Wix returned a different slug")
    if public_url.rstrip("/") != (
        f"https://www.drguyrofe.com/post/{slug}"
    ).rstrip("/"):
        raise RuntimeError("Public URL does not match the approved Wix article")

    updated_document, changed = insert_once(before["richContent"])
    receipt = {
        "post_id": before["id"],
        "slug": slug,
        "public_url": public_url,
        "title_before": before.get("title"),
        "rich_content_sha256_before": _digest(before["richContent"]),
        "requested_anchor": ANCHOR_TEXT,
        "requested_target": TARGET_URL,
        "nofollow": True,
        "changed": changed,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(
        json.dumps({**receipt, "backup_post": before}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if changed:
        response = session.patch(
            f"{API_ROOT}/blog/v3/draft-posts/{quote(str(before['id']), safe='')}",
            headers=_headers(),
            json={
                "draftPost": {"id": before["id"], "richContent": updated_document},
                "action": "UPDATE_PUBLISH",
                "fieldsets": ["RICH_CONTENT", "URL"],
            },
            timeout=45,
        )
        _raise(response, "existing post update and publish")

    verified = None
    live_visible = False
    for _ in range(24):
        verified = _get_post(slug, session=session)
        links = _target_links(verified["richContent"])
        api_ok = any(
            item["text"] == ANCHOR_TEXT
            and (item["link"].get("rel") or {}).get("nofollow") is True
            for item in links
        )
        live_visible = _live_link_visible(public_url, session=session)
        if api_ok and live_visible:
            break
        time.sleep(5)
    else:
        raise RuntimeError("Wix update was accepted but live verification did not converge")

    if verified.get("title") != before.get("title") or verified.get("slug") != slug:
        raise RuntimeError("Title or slug changed unexpectedly")
    receipt.update(
        {
            "title_after": verified.get("title"),
            "rich_content_sha256_after": _digest(verified["richContent"]),
            "api_verified": True,
            "live_verified": live_visible,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--public-url", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.confirm != "EDIT-APPROVED-BY-GUY-2026-11-29":
        raise PermissionError("Exact one-time edit confirmation is required")
    print(json.dumps(edit(args.slug, args.public_url, args.receipt), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
