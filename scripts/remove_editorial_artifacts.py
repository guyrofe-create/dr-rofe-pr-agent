"""Remove editorial and review notes from already published articles.

Applies the exact sentence edits listed in config/editorial_artifact_cleanup.json
to one site at a time. A check-only run (the default) reads every article and
reports what would change, without writing anything. An apply run changes only
articles whose every listed sentence was found exactly once, keeps a backup of
each article before the change, and verifies the result afterwards.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from editorial_artifacts import find_editorial_artifacts  # noqa: E402

MANIFEST_PATH = PROJECT_ROOT / "config" / "editorial_artifact_cleanup.json"
BUSINESS_PROFILE_PATH = PROJECT_ROOT / "data" / "business_profile.json"
WIX_API_ROOT = "https://www.wixapis.com"
SITE_KEYS = ("DRGUYROFE_CO_IL", "DRGUYROFE_COM", "GUYROFE_COM")
# Same headers the publisher uses; the host's firewall rejects the default
# python-requests client with a non-JSON page.
WORDPRESS_HEADERS = {
    "Accept": "application/json",
    "Cache-Control": "no-cache",
    "User-Agent": "ReputationAgent/guy-rofe-pilot (+https://guyrofe.com)",
}


def confirmation_phrase(site_key: str) -> str:
    return f"REMOVE-EDITORIAL-NOTES-{site_key}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_site(site_key: str) -> dict:
    profile = json.loads(BUSINESS_PROFILE_PATH.read_text(encoding="utf-8"))
    site = next((s for s in profile["sites"] if s.get("key") == site_key), None)
    if not site:
        raise RuntimeError(f"Site {site_key} is not in the business profile")
    return site


def _digest(value) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- text edits

def apply_edits_to_text(text: str, edits: list[dict]) -> tuple[str, list[dict]]:
    """Apply exact sentence edits to one string; report each edit's outcome."""
    results = []
    for edit in edits:
        old, new = edit["old"], edit["new"]
        count = text.count(old)
        if count != 1:
            state = "already_applied" if count == 0 and new and new in text else (
                "not_found" if count == 0 else "found_more_than_once"
            )
            results.append({"old": old, "new": new, "state": state, "count": count})
            continue
        if new:
            text = text.replace(old, new, 1)
        else:
            for candidate in (" " + old, old + " ", old):
                if text.count(candidate) == 1:
                    text = text.replace(candidate, "", 1)
                    break
        results.append({"old": old, "new": new, "state": "applied", "count": 1})
    return text, results


_EMPTY_HTML = (
    re.compile(r"<(em|strong|i|b)>\s*</\1>"),
    re.compile(r"<p>\s*(?:&gt;|>)?\s*</p>\n?"),
    re.compile(r"<blockquote>\s*</blockquote>\n?"),
)


def tidy_html(html: str) -> str:
    previous = None
    while previous != html:
        previous = html
        for pattern in _EMPTY_HTML:
            html = pattern.sub("", html)
    return html


def plan_is_clean(results: list[dict]) -> bool:
    return bool(results) and all(r["state"] == "applied" for r in results)


# ----------------------------------------------------------------- WordPress

class WordPressSite:
    """WordPress REST client.

    The hosts' firewalls sometimes challenge the pretty /wp-json/ route for a
    runner IP, or throttle bursts, with a non-JSON page. Every call therefore
    tries the equivalent rest_route entry points too, and waits between tries.
    """

    ROUTES = ("pretty", "root_rest_route", "index_rest_route")

    def __init__(self, site: dict, session=requests):
        user = os.environ.get(site["user_env"], "").strip()
        password = os.environ.get(site["app_password_env"], "").strip()
        if not user or not password:
            raise RuntimeError(f"WordPress credentials for {site['key']} are not configured")
        self.auth = (user, password)
        self.root = site["base_url"].rstrip("/")
        self.endpoint = self.root + "/wp-json/wp/v2/posts"
        self.session = session
        self.retry_wait = 10

    def _target(self, route: str, path: str, params: dict) -> tuple[str, dict]:
        if route == "pretty":
            return f"{self.root}/wp-json{path}", params
        base = f"{self.root}/" if route == "root_rest_route" else f"{self.root}/index.php"
        return base, {"rest_route": path, **params}

    def _call(self, method: str, path: str, *, params: dict | None = None, payload=None, timeout=30):
        last_error = None
        for attempt in range(6):
            route = self.ROUTES[attempt % len(self.ROUTES)]
            url, query = self._target(route, path, dict(params or {}))
            kwargs = {"params": query, "auth": self.auth, "headers": WORDPRESS_HEADERS, "timeout": timeout}
            if payload is not None:
                kwargs["json"] = payload
            response = getattr(self.session, method)(url, **kwargs)
            status = getattr(response, "status_code", 200)
            if status in (429, 502, 503, 504):
                last_error = f"HTTP {status} on {route}"
            else:
                response.raise_for_status()
                try:
                    return response.json()
                except ValueError:
                    last_error = f"non-JSON answer on {route}"
            if attempt < 5:
                time.sleep(self.retry_wait * (attempt // len(self.ROUTES) + 1))
        raise RuntimeError(f"WordPress API unavailable after retries ({last_error})")

    def get(self, slug: str) -> dict:
        posts = self._call("get", "/wp/v2/posts", params={"slug": slug, "context": "edit", "status": "publish"})
        if not isinstance(posts, list) or len(posts) != 1:
            raise RuntimeError(f"Expected one published post for slug, found {len(posts) if isinstance(posts, list) else 0}")
        return posts[0]

    @staticmethod
    def body(post: dict) -> str:
        return post["content"]["raw"]

    def plan(self, post: dict, edits: list[dict]):
        updated, results = apply_edits_to_text(self.body(post), edits)
        return tidy_html(updated), results

    def write(self, post: dict, updated: str) -> None:
        result = self._call("post", f"/wp/v2/posts/{post['id']}", payload={"content": updated}, timeout=45)
        if not isinstance(result, dict) or result.get("id") != post["id"]:
            raise RuntimeError("WordPress did not confirm the update")


# ----------------------------------------------------------------------- Wix

def _text_nodes(node: dict):
    if node.get("type") == "TEXT":
        yield node
    for child in node.get("nodes") or []:
        yield from _text_nodes(child)


def _node_text(node: dict) -> str:
    return "".join(n["textData"].get("text", "") for n in _text_nodes(node))


def _prune_empty(nodes: list[dict]) -> list[dict]:
    kept = []
    for node in nodes:
        if node.get("nodes"):
            node["nodes"] = _prune_empty(node["nodes"])
        if node.get("type") == "TEXT" and not node["textData"].get("text"):
            continue
        if node.get("type") in {"PARAGRAPH", "BLOCKQUOTE"} and not _node_text(node).strip():
            continue
        kept.append(node)
    return kept


def apply_edits_to_rich_content(document: dict, edits: list[dict]):
    updated = copy.deepcopy(document)
    texts = list(_text_nodes({"nodes": updated.get("nodes") or []}))
    results = []
    for edit in edits:
        holders = [n for n in texts if edit["old"] in n["textData"].get("text", "")]
        total = sum(n["textData"]["text"].count(edit["old"]) for n in holders)
        if total != 1:
            whole = "\n".join(n["textData"].get("text", "") for n in texts)
            state = "already_applied" if total == 0 and edit["new"] and edit["new"] in whole else (
                "not_found" if total == 0 else "found_more_than_once"
            )
            results.append({"old": edit["old"], "new": edit["new"], "state": state, "count": total})
            continue
        node = holders[0]
        node["textData"]["text"], [result] = apply_edits_to_text(node["textData"]["text"], [edit])
        results.append(result)
    updated["nodes"] = _prune_empty(updated.get("nodes") or [])
    return updated, results


class WixSite:
    def __init__(self, site: dict, session=requests):
        api_key = os.environ.get(site["api_key_env"], "").strip()
        site_id = os.environ.get(site["site_id_env"], "").strip()
        if not api_key or not site_id:
            raise RuntimeError("Wix credentials are not configured")
        self.headers = {
            "Authorization": api_key,
            "wix-site-id": site_id,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self.session = session

    def get(self, slug: str) -> dict:
        response = self.session.get(
            f"{WIX_API_ROOT}/blog/v3/posts/slugs/{quote(slug, safe='')}",
            headers=self.headers,
            params=[("fieldsets", "RICH_CONTENT"), ("fieldsets", "URL")],
            timeout=30,
        )
        response.raise_for_status()
        post = (response.json() or {}).get("post") or {}
        if not post.get("id") or not post.get("richContent") or post.get("slug") != slug:
            raise RuntimeError("Wix returned no matching post with rich content")
        return post

    @staticmethod
    def body(post: dict) -> dict:
        return post["richContent"]

    def plan(self, post: dict, edits: list[dict]):
        return apply_edits_to_rich_content(post["richContent"], edits)

    def write(self, post: dict, updated: dict) -> None:
        response = self.session.patch(
            f"{WIX_API_ROOT}/blog/v3/draft-posts/{quote(str(post['id']), safe='')}",
            headers=self.headers,
            json={
                "draftPost": {"id": post["id"], "richContent": updated},
                "action": "UPDATE_PUBLISH",
                "fieldsets": ["RICH_CONTENT", "URL"],
            },
            timeout=45,
        )
        response.raise_for_status()


def _plain(body) -> str:
    if isinstance(body, dict):
        return "\n".join(n["textData"].get("text", "") for n in _text_nodes({"nodes": body.get("nodes") or []}))
    return body


# ------------------------------------------------------------------- runner

def run(site_key: str, *, apply: bool, receipts_dir: Path, only_slug: str = "",
        manifest: dict | None = None, client=None, pause: float = 0) -> dict:
    manifest = manifest or load_manifest()
    articles = [a for a in manifest["articles"] if a["site_key"] == site_key]
    if only_slug:
        articles = [a for a in articles if a["slug"] == only_slug]
        if len(articles) != 1:
            raise RuntimeError("only_slug must name exactly one article of this site")
    if client is None:
        site = load_site(site_key)
        client = WixSite(site) if site.get("platform") == "wix" else WordPressSite(site)
    receipts_dir.mkdir(parents=True, exist_ok=True)
    report = {"site_key": site_key, "mode": "apply" if apply else "check", "started_at": utc_now(), "articles": []}
    for index, article in enumerate(articles):
        if index and pause:
            time.sleep(pause)
        entry = {"url": article["url"], "slug": article["slug"]}
        try:
            post = client.get(article["slug"])
            updated, results = client.plan(post, article["edits"])
            entry["edits"] = results
            entry["ready"] = plan_is_clean(results)
            entry["already_clean"] = bool(results) and all(r["state"] == "already_applied" for r in results)
            if apply and entry["ready"]:
                backup = receipts_dir / f"backup-{post['id']}.json"
                backup.write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
                entry["sha256_before"] = _digest(client.body(post))
                client.write(post, updated)
                verified = None
                for _ in range(6):
                    verified = client.get(article["slug"])
                    text = _plain(client.body(verified))
                    if all(r["old"] not in text for r in results if r["old"] != r["new"]):
                        break
                    time.sleep(5)
                else:
                    raise RuntimeError("Update was accepted but the old sentences are still there")
                entry["sha256_after"] = _digest(client.body(verified))
                entry["remaining_notes"] = find_editorial_artifacts(_plain(client.body(verified)))
                entry["applied"] = True
        except Exception as exc:  # report every article, keep going
            entry["error"] = f"{type(exc).__name__}: {exc}"[:500]
        report["articles"].append(entry)
        state = "error" if entry.get("error") else "applied" if entry.get("applied") else "ready" if entry.get("ready") else "not ready"
        print(f"[{index + 1}/{len(articles)}] {state}: {article['slug']}", flush=True)
    report["completed_at"] = utc_now()
    report["summary"] = {
        "articles": len(report["articles"]),
        "ready": sum(1 for a in report["articles"] if a.get("ready")),
        "already_clean": sum(1 for a in report["articles"] if a.get("already_clean")),
        "applied": sum(1 for a in report["articles"] if a.get("applied")),
        "errors": sum(1 for a in report["articles"] if a.get("error")),
        "not_ready": sum(1 for a in report["articles"] if not a.get("ready") and not a.get("already_clean") and not a.get("error")),
    }
    (receipts_dir / f"report-{site_key}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, choices=SITE_KEYS)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    parser.add_argument("--only-slug", default="")
    parser.add_argument("--receipts", type=Path, default=Path("editorial-cleanup-receipts"))
    args = parser.parse_args()
    if args.apply and args.confirm != confirmation_phrase(args.site):
        raise PermissionError(f"Applying needs the exact confirmation {confirmation_phrase(args.site)}")
    report = run(args.site, apply=args.apply, receipts_dir=args.receipts, only_slug=args.only_slug, pause=3)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    for article in report["articles"]:
        state = "error" if article.get("error") else "applied" if article.get("applied") else (
            "ready" if article.get("ready") else "already clean" if article.get("already_clean") else "NOT READY"
        )
        print(f"- {state}: {article['url']}")
        for edit in article.get("edits", []):
            if edit["state"] != "applied":
                print(f"    {edit['state']}: {edit['old'][:90]}")
        if article.get("error"):
            print(f"    {article['error']}")
    return 1 if report["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
