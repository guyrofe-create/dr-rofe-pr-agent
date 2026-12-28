"""Remove one approved hyperlink from an existing Wix Blog post, keeping its text."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests


API_ROOT = "https://www.wixapis.com"
SLUG = "שימור-פוריות-אלקטיבי-הקפאת-ביציות-דר-גיא-רופא"
PUBLIC_URL = f"https://www.drguyrofe.com/post/{SLUG}"
TARGET_URL = "https://baby-booom.co.il/"
TARGET_HOST = "baby-booom.co.il"
ANCHOR_TEXT = "מציאת שותף להורות משותפת"
CONFIRM = "REMOVE-LINK-APPROVED-BY-GUY-2026-12-28"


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


def _all_nodes(node: dict):
    yield node
    for child in node.get("nodes") or []:
        yield from _all_nodes(child)


def _iter_nodes(document: dict):
    for root in document.get("nodes") or []:
        yield from _all_nodes(root)


def _is_target(link: dict) -> bool:
    return TARGET_HOST in str(link.get("url") or "")


def target_links(document: dict) -> list[dict]:
    found = []
    for node in _iter_nodes(document):
        if node.get("type") != "TEXT":
            continue
        for decoration in (node.get("textData") or {}).get("decorations") or []:
            link = (decoration.get("linkData") or {}).get("link") or {}
            if _is_target(link):
                found.append({"text": (node.get("textData") or {}).get("text"), "link": link})
    return found


def all_text(document: dict) -> str:
    return "".join(
        str((node.get("textData") or {}).get("text") or "")
        for node in _iter_nodes(document)
        if node.get("type") == "TEXT"
    )


def other_link_urls(document: dict) -> list[str]:
    urls = []
    for node in _iter_nodes(document):
        for decoration in (node.get("textData") or {}).get("decorations") or []:
            link = (decoration.get("linkData") or {}).get("link") or {}
            if link.get("url") and not _is_target(link):
                urls.append(link["url"])
    return urls


def remove_link(document: dict) -> tuple[dict, bool]:
    """Drop only the LINK decoration to the target; every other byte stays."""
    if any(TARGET_HOST in json.dumps(n.get("textData") or {}, ensure_ascii=False) and n.get("type") != "TEXT"
           for n in _iter_nodes(document)):
        raise RuntimeError("Target appears outside a text link")
    updated = copy.deepcopy(document)
    removed = 0
    for node in _iter_nodes(updated):
        if node.get("type") != "TEXT":
            continue
        text_data = node.get("textData") or {}
        decorations = text_data.get("decorations") or []
        keep = []
        for decoration in decorations:
            link = (decoration.get("linkData") or {}).get("link") or {}
            if decoration.get("type") == "LINK" and _is_target(link):
                if text_data.get("text") != ANCHOR_TEXT or link.get("url") != TARGET_URL:
                    raise RuntimeError("Target link has unexpected anchor or URL")
                removed += 1
                continue
            keep.append(decoration)
        if len(keep) != len(decorations):
            if keep:
                text_data["decorations"] = keep
            else:
                text_data.pop("decorations", None)
    if removed > 1:
        raise RuntimeError(f"Expected at most one target link, found {removed}")
    if TARGET_HOST in json.dumps(updated, ensure_ascii=False):
        raise RuntimeError("Target host still present after removal")
    if all_text(updated) != all_text(document):
        raise RuntimeError("Text changed unexpectedly")
    if other_link_urls(updated) != other_link_urls(document):
        raise RuntimeError("Other links changed unexpectedly")
    return updated, removed == 1


def _digest(value: dict) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _get_post(*, session=requests) -> dict:
    response = session.get(
        f"{API_ROOT}/blog/v3/posts/slugs/{quote(SLUG, safe='')}",
        headers=_headers(),
        params=[("fieldsets", "RICH_CONTENT"), ("fieldsets", "URL")],
        timeout=30,
    )
    _raise(response, "published post lookup")
    post = (response.json() or {}).get("post") or {}
    if not post.get("id") or not post.get("richContent") or post.get("slug") != SLUG:
        raise RuntimeError("Wix returned no matching post or rich content")
    return post


def _live_ok(*, session=requests) -> bool:
    response = session.get(PUBLIC_URL, params={"nocache": str(int(time.time()))}, timeout=30)
    response.raise_for_status()
    body = response.text
    return TARGET_HOST not in body and ANCHOR_TEXT in body


def run(receipt_path: Path, *, session=requests) -> dict:
    before = _get_post(session=session)
    updated, changed = remove_link(before["richContent"])
    receipt = {
        "post_id": before["id"],
        "slug": SLUG,
        "public_url": PUBLIC_URL,
        "removed_target": TARGET_URL,
        "kept_text": ANCHOR_TEXT,
        "changed": changed,
        "rich_content_sha256_before": _digest(before["richContent"]),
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
                "draftPost": {"id": before["id"], "richContent": updated},
                "action": "UPDATE_PUBLISH",
                "fieldsets": ["RICH_CONTENT", "URL"],
            },
            timeout=45,
        )
        _raise(response, "existing post update and publish")

    live = False
    for _ in range(24):
        after = _get_post(session=session)
        api_ok = (
            not target_links(after["richContent"])
            and all_text(after["richContent"]) == all_text(before["richContent"])
            and other_link_urls(after["richContent"]) == other_link_urls(before["richContent"])
        )
        live = _live_ok(session=session)
        if api_ok and live:
            break
        time.sleep(5)
    else:
        raise RuntimeError("Wix update was accepted but verification did not converge")
    if after.get("title") != before.get("title"):
        raise RuntimeError("Title changed unexpectedly")
    receipt.update(
        {
            "rich_content_sha256_after": _digest(after["richContent"]),
            "api_verified": True,
            "live_verified": live,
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
