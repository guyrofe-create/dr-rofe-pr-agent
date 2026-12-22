"""Blogger publisher via Google Blogger API v3 (OAuth2 refresh token).

Required secrets:
    GOOGLE_OAUTH_CLIENT_ID
    GOOGLE_OAUTH_CLIENT_SECRET
    GOOGLE_OAUTH_REFRESH_TOKEN   - obtained once via Google OAuth Playground
    BLOGGER_BLOG_ID              - numeric blog ID (from Blogger dashboard)
"""
import html

import requests
from editorial_artifacts import strip_editorial_artifacts_html
from publication_policy import enforce_publication_policy
from . import common, google_oauth


def is_configured():
    return not common.missing_secrets(
        "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET",
        "GOOGLE_OAUTH_REFRESH_TOKEN", "BLOGGER_BLOG_ID",
    )


def _access_token():
    return google_oauth.refresh_access_token(session=requests)


def publish(
    title,
    body_html,
    url=None,
    image_url=None,
    alt_text=None,
    disclosure=None,
    access_token=None,
):
    blog_id = common.env("BLOGGER_BLOG_ID")
    token = access_token or _access_token()
    # Notes are removed from the approved excerpt; the policy check then stops
    # the post only for text that still breaks it.
    body_html = strip_editorial_artifacts_html(body_html)
    enforce_publication_policy(body_html)
    content = body_html
    if image_url:
        content = (
            f'<p><img src="{html.escape(image_url, quote=True)}" '
            f'alt="{html.escape(alt_text or title, quote=True)}"></p>'
            + content
        )
    if url:
        content += f'<p><a href="{url}">קריאה מלאה באתר</a></p>'
    if disclosure:
        content += (
            '<p><small>'
            + html.escape(disclosure.strip())
            + "</small></p>"
        )

    resp = requests.post(
        f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": title, "content": content},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("url", "published")


def reconcile(title, canonical_url, *, access_token=None):
    """Return a verified existing post, or ``None`` when it is absent.

    Blogger's search is intentionally treated only as a candidate lookup.  A
    result is conclusive only when both the title and the approved canonical
    link match exactly, preventing an unrelated fuzzy search hit from being
    recorded as the publication receipt.
    """
    blog_id = common.env("BLOGGER_BLOG_ID")
    token = access_token or _access_token()
    resp = requests.get(
        f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/search",
        headers={"Authorization": f"Bearer {token}"},
        params={"q": title, "fetchBodies": True, "orderBy": "published"},
        timeout=30,
    )
    resp.raise_for_status()
    for post in resp.json().get("items") or []:
        if post.get("title") != title:
            continue
        if canonical_url not in str(post.get("content") or ""):
            continue
        url = str(post.get("url") or "").strip()
        if url:
            return {
                "url": url,
                "provider_receipt": {
                    "id": post.get("id"),
                    "published": post.get("published"),
                    "updated": post.get("updated"),
                },
            }
    return None


def check_token_health():
    if not is_configured():
        return False, "not configured"
    try:
        token = _access_token()
        blog_id = common.env("BLOGGER_BLOG_ID")
        resp = requests.get(
            f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}",
            headers={"Authorization": f"Bearer {token}"}, timeout=15,
        )
        if resp.status_code == 200:
            return True, resp.json().get("name", "ok")
        return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return False, str(e)
