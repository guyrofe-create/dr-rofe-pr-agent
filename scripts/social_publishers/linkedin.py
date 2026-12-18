"""LinkedIn member publishing through the official Share on LinkedIn API."""
import os
import re
from urllib.parse import quote, unquote

import requests
from publication_policy import enforce_publication_policy
from reputation_core.book_promotion import ensure_book_line

from .common import linkable_urls

USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
UGC_POST_URL = "https://api.linkedin.com/v2/ugcPosts/{urn}"
SHARE_URL = "https://api.linkedin.com/v2/shares/{share_id}"
PUBLISH_URL = "https://api.linkedin.com/v2/ugcPosts"
REGISTER_UPLOAD_URL = "https://api.linkedin.com/v2/assets?action=registerUpload"


def _token():
    return os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip()


def is_configured():
    return bool(_token())


def _headers():
    return {
        "Authorization": f"Bearer {_token()}",
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }


def current_member():
    if not _token():
        raise RuntimeError("LINKEDIN_ACCESS_TOKEN is not configured")
    response = requests.get(
        USERINFO_URL,
        headers={"Authorization": f"Bearer {_token()}"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    member_id = str(data.get("sub", "")).strip()
    if not member_id:
        raise RuntimeError("LinkedIn userinfo did not return a member identifier")
    return {
        "id": member_id,
        "person_urn": f"urn:li:person:{member_id}",
        "name": data.get("name") or "",
    }


def _upload_image(owner_urn, image_bytes):
    response = requests.post(
        REGISTER_UPLOAD_URL,
        headers=_headers(),
        json={
            "registerUploadRequest": {
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "owner": owner_urn,
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent",
                    }
                ],
                "supportedUploadMechanism": ["SYNCHRONOUS_UPLOAD"],
            }
        },
        timeout=30,
    )
    response.raise_for_status()
    value = response.json()["value"]
    mechanism = value["uploadMechanism"][
        "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"
    ]
    upload = requests.put(
        mechanism["uploadUrl"],
        headers={
            "Authorization": f"Bearer {_token()}",
            "Content-Type": "image/png",
        },
        data=image_bytes,
        timeout=60,
    )
    upload.raise_for_status()
    return value["asset"]


def build_commentary(title, body, url=None, disclosure=None):
    """The exact post text: content, books line, article link, disclosure.

    Every post links to the owner's books page, and every URL is written so
    LinkedIn links the whole address (Hebrew paths are percent-encoded).
    """
    text = ensure_book_line(f"{title}\n\n{body}".strip(), "linkedin")
    if url:
        text += f"\n\n{url}"
    if disclosure:
        text += f"\n\n{disclosure.strip()}"
    return linkable_urls(enforce_publication_policy(text))


def post_urn(value):
    """Accept a post URN or a linkedin.com/feed/update/... URL."""
    value = unquote((value or "").strip())
    match = re.search(r"urn:li:(?:share|ugcPost|activity):\d+", value)
    if not match:
        raise ValueError("No LinkedIn post URN found")
    return match.group(0)


def delete(value):
    """Delete one of the member's own posts. Returns the endpoint that did it."""
    if not _token():
        raise RuntimeError("LINKEDIN_ACCESS_TOKEN is not configured")
    urn = post_urn(value)
    attempts = [UGC_POST_URL.format(urn=quote(urn, safe=""))]
    if urn.startswith("urn:li:share:"):
        attempts.append(SHARE_URL.format(share_id=urn.rsplit(":", 1)[1]))
    errors = []
    for endpoint in attempts:
        response = requests.delete(endpoint, headers=_headers(), timeout=30)
        print(f"LinkedIn: DELETE {endpoint} -> HTTP {response.status_code}")
        if response.status_code in (200, 202, 204):
            return endpoint
        errors.append(f"{response.status_code} {response.text[:300]}")
    raise RuntimeError(f"LinkedIn did not delete {urn}: " + " | ".join(errors))


def publish(
    title,
    body,
    url=None,
    image_bytes=None,
    alt_text=None,
    disclosure=None,
):
    member = current_member()
    text = build_commentary(title, body, url, disclosure)
    print(f"LinkedIn: COMMENTARY SENT ->\n{text}")
    share_content = {
        "shareCommentary": {"text": text},
        "shareMediaCategory": "NONE",
    }
    if image_bytes:
        share_content.update(
            {
                "shareMediaCategory": "IMAGE",
                "media": [
                    {
                        "status": "READY",
                        "media": _upload_image(member["person_urn"], image_bytes),
                        "description": {"text": (alt_text or title)[:300]},
                        "title": {"text": title[:200]},
                    }
                ],
            }
        )
    payload = {
        "author": member["person_urn"],
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": share_content
        },
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
        },
    }
    response = requests.post(PUBLISH_URL, headers=_headers(), json=payload, timeout=30)
    response.raise_for_status()
    post_urn = response.headers.get("x-restli-id", "").strip()
    if not post_urn:
        raise RuntimeError("LinkedIn accepted the post but returned no post identifier")
    return f"https://www.linkedin.com/feed/update/{quote(post_urn, safe=':')}/"
