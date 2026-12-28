"""Put back the approved baby-booom link as a regular (followed) link, same text and place."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

from scripts.remove_wix_post_link import (
    ANCHOR_TEXT,
    API_ROOT,
    PUBLIC_URL,
    SLUG,
    TARGET_HOST,
    TARGET_URL,
    _get_post,
    _headers,
    _iter_nodes,
    _raise,
    all_text,
    other_link_urls,
    target_links,
)

CONFIRM = "RESTORE-FOLLOWED-LINK-APPROVED-BY-GUY-2026-12-28"
PARAGRAPH_MARKER = "בנפרד ממנו, מי ששוקלת הורות מחוץ למסגרת זוגית יכולה לבחון גם"


def _link_decoration() -> dict:
    return {
        "type": "LINK",
        "linkData": {"link": {"url": TARGET_URL, "target": "BLANK", "rel": {"nofollow": False}}},
    }


def _paragraph_text(node: dict) -> str:
    return "".join(str((n.get("textData") or {}).get("text") or "") for n in _iter_nodes({"nodes": [node]}))


def _split_anchor(document: dict) -> None:
    """If Wix merged the anchor into a longer text node, split it out in place."""
    hits = []
    for root in document.get("nodes") or []:
        if PARAGRAPH_MARKER not in _paragraph_text(root):
            continue
        for parent in _iter_nodes({"nodes": [root]}):
            for index, child in enumerate(parent.get("nodes") or []):
                text = str((child.get("textData") or {}).get("text") or "")
                if child.get("type") == "TEXT" and text.count(ANCHOR_TEXT) == 1:
                    hits.append((parent, index, child, text))
    if len(hits) != 1:
        raise RuntimeError(f"Expected one text node containing the anchor, found {len(hits)}")
    parent, index, child, text = hits[0]
    before, after = text.split(ANCHOR_TEXT)
    pieces = []
    for piece_text in (before, ANCHOR_TEXT, after):
        if not piece_text:
            continue
        piece = copy.deepcopy(child)
        piece["textData"]["text"] = piece_text
        if piece_text != text:
            piece["_id"] = str(uuid.uuid4())
        pieces.append(piece)
    pieces[0]["_id"] = child.get("_id", pieces[0].get("_id"))
    parent["nodes"][index:index + 1] = pieces


def restore_link(document: dict) -> tuple[dict, bool]:
    existing = target_links(document)
    if existing:
        if len(existing) == 1 and existing[0]["text"] == ANCHOR_TEXT and not (
            existing[0]["link"].get("rel") or {}
        ).get("nofollow"):
            return copy.deepcopy(document), False
        if len(existing) == 1 and existing[0]["text"] == ANCHOR_TEXT:
            updated = copy.deepcopy(document)
            for node in _iter_nodes(updated):
                for decoration in (node.get("textData") or {}).get("decorations") or []:
                    link = (decoration.get("linkData") or {}).get("link") or {}
                    if TARGET_HOST in str(link.get("url") or ""):
                        link["rel"] = {"nofollow": False}
            return updated, True
        raise RuntimeError("Unexpected existing target link")

    updated = copy.deepcopy(document)
    candidates = []
    for root in updated.get("nodes") or []:
        if PARAGRAPH_MARKER not in _paragraph_text(root):
            continue
        for node in _iter_nodes({"nodes": [root]}):
            if node.get("type") == "TEXT" and (node.get("textData") or {}).get("text") == ANCHOR_TEXT:
                candidates.append(node)
    if not candidates:
        _split_anchor(updated)
        for root in updated.get("nodes") or []:
            if PARAGRAPH_MARKER not in _paragraph_text(root):
                continue
            for node in _iter_nodes({"nodes": [root]}):
                if node.get("type") == "TEXT" and (node.get("textData") or {}).get("text") == ANCHOR_TEXT:
                    candidates.append(node)
    if len(candidates) != 1:
        raise RuntimeError(f"Expected one anchor text node, found {len(candidates)}")
    text_data = candidates[0].setdefault("textData", {})
    if any(d.get("type") == "LINK" for d in text_data.get("decorations") or []):
        raise RuntimeError("Anchor already carries another link")
    text_data["decorations"] = list(text_data.get("decorations") or []) + [_link_decoration()]
    if all_text(updated) != all_text(document):
        raise RuntimeError("Text changed unexpectedly")
    if other_link_urls(updated) != other_link_urls(document):
        raise RuntimeError("Other links changed unexpectedly")
    return updated, True


def _digest(value: dict) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def live_anchor_tags(body: str) -> list[str]:
    return [tag for tag in re.findall(r"<a\b[^>]*>", body) if TARGET_HOST in tag]


def _live_ok(*, session=requests) -> tuple[bool, list[str]]:
    response = session.get(PUBLIC_URL, params={"nocache": str(int(time.time()))}, timeout=30)
    response.raise_for_status()
    tags = live_anchor_tags(response.text)
    ok = len(tags) >= 1 and all("nofollow" not in tag.lower() for tag in tags) and ANCHOR_TEXT in response.text
    return ok, tags


def run(receipt_path: Path, *, session=requests) -> dict:
    before = _get_post(session=session)
    updated, changed = restore_link(before["richContent"])
    receipt = {
        "post_id": before["id"],
        "slug": SLUG,
        "restored_target": TARGET_URL,
        "anchor": ANCHOR_TEXT,
        "nofollow": False,
        "changed": changed,
        "rich_content_sha256_before": _digest(before["richContent"]),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(
        json.dumps({**receipt, "backup_post": before}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if changed:
        response = session.patch(
            f"{API_ROOT}/blog/v3/draft-posts/{quote(str(before['id']), safe='')}",
            headers=_headers(),
            json={
                "draftPost": {"id": before["id"], "richContent": updated},
                "action": "UPDATE_PUBLISH",
                "fieldsets": ["RICH_CONTENT", "URL"],
            },
            timeout=45,
        )
        _raise(response, "existing post update and publish")

    tags: list[str] = []
    for _ in range(24):
        after = _get_post(session=session)
        links = target_links(after["richContent"])
        api_ok = (
            len(links) == 1
            and links[0]["text"] == ANCHOR_TEXT
            and not (links[0]["link"].get("rel") or {}).get("nofollow")
            and all_text(after["richContent"]) == all_text(before["richContent"])
            and other_link_urls(after["richContent"]) == other_link_urls(before["richContent"])
        )
        live, tags = _live_ok(session=session)
        if api_ok and live:
            break
        time.sleep(5)
    else:
        raise RuntimeError(f"Verification did not converge; live tags: {tags}")
    if after.get("title") != before.get("title"):
        raise RuntimeError("Title changed unexpectedly")
    receipt.update(
        {
            "api_link": links[0]["link"],
            "live_anchor_tags": tags,
            "rich_content_sha256_after": _digest(after["richContent"]),
            "api_verified": True,
            "live_verified": True,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.confirm != CONFIRM:
        raise PermissionError("Exact one-time confirmation is required")
    print(json.dumps(run(args.receipt), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
