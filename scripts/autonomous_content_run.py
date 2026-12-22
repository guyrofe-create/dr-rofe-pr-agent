#!/usr/bin/env python3
"""Generate cadence-due drafts and a manifest for approval-bundle preparation."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

try:
    from scripts.daily_run import (
        content_is_frozen,
        generate_article,
        save_draft,
        topic_for_generation,
    )
    from scripts.reputation_core.content_cadence import (
        due_jobs,
        load_cadence,
        local_now,
        record_generation,
        week_key,
    )
    from scripts.reputation_core.topic_ledger import record_topic_event
except ModuleNotFoundError:
    from daily_run import (
        content_is_frozen,
        generate_article,
        save_draft,
        topic_for_generation,
    )
    from reputation_core.content_cadence import (
        due_jobs,
        load_cadence,
        local_now,
        record_generation,
        week_key,
    )
    from reputation_core.topic_ledger import record_topic_event


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CADENCE = ROOT / "config" / "content_cadence.json"
DEFAULT_STATE = ROOT / "data" / "content_cadence_state.json"
DEFAULT_NEWS_BRIEFS = ROOT / "opportunity_drafts"
DEFAULT_MEDIA_BRIEFS = ROOT / "opportunity_drafts" / "media"
DEFAULT_APPROVAL_INDEX = ROOT / "approval_bundles" / "index.json"
DEFAULT_ASSET_REGISTRY = ROOT / "data" / "asset_registry.json"
DEFAULT_TOPIC_LEDGER = ROOT / "data" / "content_topic_ledger.json"

SITE_HOSTS = {
    "GUYROFE_COM": "guyrofe.com",
    "DRGUYROFE_CO_IL": "drguyrofe.co.il",
    "DRGUYROFE_COM": "drguyrofe.com",
    "GUYROFE_WIX_MEDIA_ARCHIVE": "guyrofe.wixsite.com",
}


def _load_json(path: Path, default: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def stalled_asset_for_site(site_key: str, registry_path: Path = DEFAULT_ASSET_REGISTRY) -> dict | None:
    """Hold routine volume after 42 days and two measured no-improvement cycles."""
    host = SITE_HOSTS.get(site_key)
    if not host:
        return None
    registry = _load_json(registry_path, {"assets": []})
    for asset in registry.get("assets", []):
        if host not in str(asset.get("url") or ""):
            continue
        if (
            int(asset.get("no_improvement_days") or 0) >= 42
            and int(asset.get("consecutive_no_improvement_measurements") or 0) >= 2
        ):
            return asset
    return None


def unused_news_brief(
    brief_dir: Path,
    state: dict,
    *,
    now: datetime | None = None,
    max_age_hours: int = 36,
) -> tuple[Path, dict] | None:
    now = now or datetime.now(timezone.utc)
    used = {
        item.get("source_brief")
        for item in state.get("generated", [])
        if item.get("source_brief")
    }
    candidates = []
    for path in brief_dir.glob("health-news-*.json"):
        try:
            brief = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        relative = (
            path.resolve().relative_to(ROOT).as_posix()
            if path.resolve().is_relative_to(ROOT)
            else str(path.resolve())
        )
        if relative in used:
            continue
        if (
            brief.get("status") != "draft_brief_requires_editorial_review"
            or brief.get("destination_site_key") != "DRGUYROFE_CO_IL"
            or not brief.get("analyzed_news_url")
        ):
            continue
        try:
            created_at = datetime.fromisoformat(
                str(brief.get("created_at") or "").replace("Z", "+00:00")
            )
        except ValueError:
            continue
        age_hours = (now - created_at).total_seconds() / 3600
        if age_hours < -2 or age_hours > max_age_hours:
            continue
        candidates.append((brief.get("created_at", ""), path, brief, relative))
    if not candidates:
        return None
    _created_at, path, brief, relative = max(candidates, key=lambda item: item[0])
    return path, {**brief, "_relative_path": relative}


def unused_media_brief(
    brief_dir: Path,
    state: dict,
) -> tuple[Path, dict] | None:
    used = {
        item.get("source_brief")
        for item in state.get("generated", [])
        if item.get("source_brief")
    }
    candidates = []
    for path in brief_dir.glob("media-transcript-*.json"):
        try:
            brief = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        relative = (
            path.resolve().relative_to(ROOT).as_posix()
            if path.resolve().is_relative_to(ROOT)
            else str(path.resolve())
        )
        if relative in used:
            continue
        platform_urls = brief.get("platform_urls") or {}
        podcast_links_valid = (
            brief.get("source_media_type") != "podcast"
            or (
                str(platform_urls.get("spotify") or "").startswith(
                    "https://open.spotify.com/"
                )
                and str(platform_urls.get("apple_podcasts") or "").startswith(
                    "https://podcasts.apple.com/"
                )
                and str(platform_urls.get("youtube") or "").startswith(
                    ("https://www.youtube.com/watch", "https://youtube.com/watch", "https://youtu.be/")
                )
            )
        )
        if (
            brief.get("status") != "transcript_ready_for_editorial_review"
            or brief.get("destination_site_key") != "GUYROFE_WIX_MEDIA_ARCHIVE"
            or not str(brief.get("source_media_url") or "").startswith(
                ("https://", "http://")
            )
            or not str(brief.get("transcript_markdown") or "").strip()
            or not podcast_links_valid
        ):
            continue
        candidates.append((brief.get("created_at", ""), path, brief, relative))
    if not candidates:
        return None
    _created_at, path, brief, relative = max(candidates, key=lambda item: item[0])
    return path, {**brief, "_relative_path": relative}


def media_archive_job(cadence: dict, state: dict, now: datetime) -> dict | None:
    stream = cadence["streams"]["media_archive"]
    minimum_days = int(stream["minimum_days_between_publications"])
    generated = [
        item for item in state.get("generated", [])
        if item.get("stream") == "media_archive"
    ]
    if generated:
        latest = max(str(item.get("created_at") or "") for item in generated)
        try:
            latest_at = datetime.fromisoformat(latest.replace("Z", "+00:00"))
        except ValueError:
            latest_at = now
        if (now - latest_at).total_seconds() < minimum_days * 86400:
            return None
    return {
        "stream": "media_archive",
        "site_key": stream["site_key"],
        "channels": [],
        "week": f"event-{now.date().isoformat()}",
        "local_date": now.date().isoformat(),
        "weekday": "event_driven",
        "public_execution_allowed": False,
    }


def unbundled_generated_jobs(state: dict, approval_index_path: Path) -> list[dict]:
    """Recover generated drafts whose licensed-photo bundle previously failed."""
    approval_index = _load_json(approval_index_path, {"bundles": []})
    bundled = {
        item.get("draft_path")
        for item in approval_index.get("bundles", [])
        if item.get("draft_path")
    }
    recoveries = []
    for item in state.get("generated", []):
        draft_path = item.get("draft_path")
        if not draft_path or draft_path in bundled:
            continue
        path = Path(draft_path)
        if not path.is_absolute():
            path = ROOT / path
        if not path.is_file():
            continue
        recoveries.append({
            **item,
            "destination_site_key": item["site_key"],
            "scheduled_channels": item.get("channels", []),
            "draft_path": draft_path,
            "status": "existing_draft_ready_for_bundle_retry",
            "public_execution_allowed": False,
        })
    return recoveries


def generate_job(
    job: dict,
    now: datetime,
    news_brief_dir: Path,
    state: dict | None = None,
    max_news_brief_age_hours: int = 36,
    media_brief_dir: Path = DEFAULT_MEDIA_BRIEFS,
    topic_override: str | None = None,
    topic_ledger_path: Path | None = None,
) -> dict | None:
    metadata = {
        "content_stream": job["stream"],
        "destination_site_key": job["site_key"],
        "scheduled_channels": job["channels"],
        "cadence_week": job["week"],
        "cadence_local_date": job["local_date"],
        "public_execution_allowed": False,
    }
    if job["stream"] == "canonical_depth":
        topic_index, topic = topic_for_generation(
            now, stream=job["stream"], topic_override=topic_override
        )
        if topic_ledger_path:
            record_topic_event(
                topic_ledger_path, topic=topic, status="generation_started",
                occurred_at=now.isoformat(), stream=job["stream"],
                source="autonomous_content",
            )
        title, content = generate_article(topic)
    elif job["stream"] == "health_news":
        topic_source = job.get("topic_source", "fresh_news_radar")
        if topic_source == "mayo_public_catalog":
            topic_index, topic = topic_for_generation(
                now, stream=job["stream"]
            )
            if topic_ledger_path:
                record_topic_event(
                    topic_ledger_path, topic=topic, status="generation_started",
                    occurred_at=now.isoformat(), stream=job["stream"],
                    source="autonomous_content",
                )
            context = (
                "\nכללים מיוחדים להסבר רפואי לציבור:\n"
                "- Mayo Clinic Diseases & Conditions משמש רק לאיתור רעיון.\n"
                "- אין להעתיק, לתרגם או לשכתב תוכן מ-Mayo Clinic.\n"
                "- בסס את המאמר על לפחות שני מקורות רפואיים רשמיים או ראשוניים ישירים.\n"
                "- כתוב הסבר עצמאי, נגיש ומועיל מכל תחום רפואי.\n"
                "- ענה על כוונת חיפוש אחת והימנע מחפיפה למאמרים קיימים.\n"
            )
            title, content = generate_article(
                topic,
                editorial_context=context,
                use_web_search=True,
            )
            metadata["topic_seed_source"] = (
                "https://www.mayoclinic.org/diseases-conditions"
            )
            metadata["topic_seed_usage"] = "discovery_only"
        else:
            selected = unused_news_brief(
                news_brief_dir,
                state or {"generated": []},
                now=now,
                max_age_hours=max_news_brief_age_hours,
            )
            if not selected:
                return None
            _brief_path, brief = selected
            news_url = brief["analyzed_news_url"]
            topic_index = 90
            topic = brief["working_title"]
            if topic_ledger_path:
                record_topic_event(
                    topic_ledger_path, topic=topic, status="generation_started",
                    occurred_at=now.isoformat(), stream=job["stream"],
                    source="autonomous_content",
                )
            context = (
            "\nכללים מיוחדים לניתוח חדשות רפואיות:\n"
            f"- יעד הפרסום הראשי של המאמר: {brief['destination_url']}\n"
            f"- כתבת החדשות שהמאמר מגיב עליה: {news_url}\n"
            "- קשר לכתבת החדשות בגוף המאמר בטקסט עוגן תיאורי וברור.\n"
            "- אין להעתיק את הכתבה או להסתמך עליה כמקור רפואי, ואין לכתוב "
            "זאת במאמר: הקורא רואה רק את המאמר, בלי הערות עריכה.\n"
            "- השתמש בחיפוש רשת כדי לאתר את המחקר או המסמך הראשוני שעליו "
            "נשענת הכותרת, ובדוק אותו מול לפחות שני מקורות רפואיים מוסדיים "
            "ישירים נוספים.\n"
            "- הסבר מה נטען, מה הנתונים באמת מראים, מה המגבלות ומה המשמעות "
            "המעשית; הפרד קשר מסיבתיות והימנע מכותרת סנסציונית.\n"
        )
            title, content = generate_article(
                topic,
                editorial_context=context,
                allowed_external_urls={news_url},
                required_urls={news_url},
                use_web_search=True,
            )
            metadata["source_brief"] = brief["_relative_path"]
            metadata["analyzed_news_url"] = news_url
    elif job["stream"] == "evergreen_knowledge":
        topic_index, topic = topic_for_generation(
            now, stream=job["stream"]
        )
        if topic_ledger_path:
            record_topic_event(
                topic_ledger_path, topic=topic, status="generation_started",
                occurred_at=now.isoformat(), stream=job["stream"],
                source="autonomous_content",
            )
        context = (
            "\nכללים מיוחדים למרכז הידע drguyrofe.com:\n"
            "- כתוב מדריך רפואי ירוק-עד ומעמיק, לא תגובה לחדשות.\n"
            "- ענה על כוונת חיפוש רפואית אחת באופן מלא וברור.\n"
            "- אל תשכתב ואל תסכם מאמר מאתר אחר שבבעלות הלקוח.\n"
            "- קשר לאתר הרשמי רק כאשר הקישור מוסיף הקשר אמיתי לקורא.\n"
        )
        title, content = generate_article(topic, editorial_context=context)
    elif job["stream"] == "media_archive":
        selected = unused_media_brief(media_brief_dir, state or {"generated": []})
        if not selected:
            return None
        _brief_path, brief = selected
        topic_index = 95
        topic = brief["working_title"]
        if topic_ledger_path:
            record_topic_event(
                topic_ledger_path, topic=topic, status="generation_started",
                occurred_at=now.isoformat(), stream=job["stream"],
                source="autonomous_content",
            )
        title = brief["working_title"]
        content = str(brief["transcript_markdown"]).strip()
        if not content.startswith("# "):
            content = f"# {title}\n\n{content}"
        platform_urls = brief.get("platform_urls") or {}
        original_links = []
        if platform_urls.get("spotify"):
            original_links.append(
                f"- [האזנה ב‑Spotify]({platform_urls['spotify']})"
            )
        if platform_urls.get("apple_podcasts"):
            original_links.append(
                f"- [האזנה ב‑Apple Podcasts]({platform_urls['apple_podcasts']})"
            )
        if platform_urls.get("youtube"):
            original_links.append(
                f"- [צפייה והאזנה ב‑YouTube]({platform_urls['youtube']})"
            )
        if original_links:
            content = (
                f"{content.rstrip()}\n\n## האזנה לפרק המקורי\n\n"
                + "\n".join(original_links)
            )
        metadata["source_brief"] = brief["_relative_path"]
        metadata["source_media_url"] = brief["source_media_url"]
        metadata["source_media_type"] = brief.get("source_media_type", "media")
        metadata["source_media_urls"] = platform_urls
    else:
        raise ValueError(f"Unknown content stream: {job['stream']}")

    path = save_draft(
        topic_index,
        topic,
        title,
        content,
        now=now,
        metadata=metadata,
    )
    if topic_ledger_path:
        record_topic_event(
            topic_ledger_path,
            topic=topic,
            title=title,
            stream=job["stream"],
            draft_path=path.as_posix(),
            status="draft_ready",
            occurred_at=now.isoformat(),
            source="autonomous_content",
        )
    return {
        **job,
        **metadata,
        "draft_path": path.as_posix(),
        "topic": topic,
        "title": title,
        "status": "draft_ready_for_bundle",
    }


def run(
    *,
    cadence_path: Path = DEFAULT_CADENCE,
    state_path: Path = DEFAULT_STATE,
    news_brief_dir: Path = DEFAULT_NEWS_BRIEFS,
    media_brief_dir: Path = DEFAULT_MEDIA_BRIEFS,
    manifest_path: Path,
    now: datetime | None = None,
    force_stream: str | None = None,
    topic_override: str | None = None,
    topic_ledger_path: Path = DEFAULT_TOPIC_LEDGER,
) -> dict:
    now = now or datetime.now(timezone.utc)
    cadence = load_cadence(cadence_path)
    state = _load_json(state_path, {"version": 1, "generated": []})
    manifest = {
        "version": 1,
        "run_at": now.isoformat(),
        "approval_required_before_publication": True,
        "jobs": [],
        "skipped": [],
        "errors": [],
        "recoveries": [],
    }
    if content_is_frozen():
        manifest["skipped"].append({
            "stream": "all",
            "reason": "command_center_content_freeze",
            "public_execution_allowed": False,
        })
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return manifest
    manifest["jobs"].extend(
        unbundled_generated_jobs(state, DEFAULT_APPROVAL_INDEX)
    )
    if topic_override:
        if force_stream not in (None, "canonical_depth"):
            raise ValueError("A manual topic override is limited to women's health")
        force_stream = "canonical_depth"
    if force_stream:
        if force_stream not in {
            "canonical_depth", "health_news", "evergreen_knowledge"
        }:
            raise ValueError(
                "Manual topic verification is limited to an owned medical content stream"
            )
        localized = local_now(now, cadence)
        stream = cadence["streams"][force_stream]
        planned_jobs = [{
            "stream": force_stream,
            "site_key": stream["site_key"],
            "channels": [],
            "week": week_key(now, cadence),
            "local_date": localized.date().isoformat(),
            "weekday": "manual_verification",
            "topic_source": (
                "mayo_public_catalog"
                if force_stream == "health_news"
                else "approved_stream_policy"
            ),
            "public_execution_allowed": False,
        }]
    else:
        planned_jobs = due_jobs(cadence, state, now)
        event_job = media_archive_job(cadence, state, now)
        if event_job and unused_media_brief(media_brief_dir, state):
            planned_jobs.append(event_job)
    for job in planned_jobs:
        stalled = stalled_asset_for_site(job["site_key"])
        if stalled and not force_stream:
            manifest["skipped"].append({
                **job,
                "reason": "asset_tactic_change_required_after_42_days",
                "asset_url": stalled.get("url"),
                "no_improvement_days": stalled.get("no_improvement_days"),
                "public_execution_allowed": False,
            })
            continue
        try:
            result = generate_job(
                job,
                now,
                news_brief_dir,
                state,
                cadence["quality_policy"]["max_news_brief_age_hours"],
                media_brief_dir,
                topic_override=(
                    topic_override
                    if job["stream"] == "canonical_depth"
                    else None
                ),
                topic_ledger_path=topic_ledger_path,
            )
        except Exception as first_exc:
            # Keep the medical quality gate strict, but do not let one model
            # miss erase the whole publication slot. One bounded retry uses a
            # different durable topic; news falls back to the approved public
            # catalog rather than repeating the failed brief.
            if force_stream or job["stream"] == "media_archive":
                manifest["errors"].append({
                    **job,
                    "error_type": type(first_exc).__name__,
                    "error": str(first_exc)[:500],
                })
                continue
            fallback_job = {**job, "generation_attempt": 2}
            if (
                job["stream"] == "health_news"
                and job.get("topic_source") != "mayo_public_catalog"
            ):
                fallback_job["topic_source"] = "mayo_public_catalog"
            try:
                result = generate_job(
                    fallback_job,
                    now,
                    news_brief_dir,
                    state,
                    cadence["quality_policy"]["max_news_brief_age_hours"],
                    media_brief_dir,
                    topic_ledger_path=topic_ledger_path,
                )
                manifest["recoveries"].append({
                    **job,
                    "failed_error_type": type(first_exc).__name__,
                    "failed_error": str(first_exc)[:500],
                    "fallback_topic_source": fallback_job.get("topic_source"),
                    "fallback_topic": (result or {}).get("topic"),
                    "status": "recovered_with_distinct_topic",
                })
            except Exception as fallback_exc:
                manifest["errors"].append({
                    **job,
                    "error_type": type(fallback_exc).__name__,
                    "error": str(fallback_exc)[:500],
                    "first_error_type": type(first_exc).__name__,
                    "first_error": str(first_exc)[:500],
                })
                continue
        try:
            if result is None:
                manifest["skipped"].append({
                    **job,
                    "reason": "no_unused_eligible_health_news_brief",
                })
                continue
            manifest["jobs"].append(result)
            state = record_generation(
                state,
                {
                    **job,
                    "source_brief": result.get("source_brief"),
                    "topic": result.get("topic"),
                    "title": result.get("title"),
                },
                result["draft_path"],
                now.isoformat(),
            )
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(
                json.dumps(state, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:
            manifest["errors"].append({
                **job,
                "error_type": type(exc).__name__,
                "error": str(exc)[:500],
            })
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cadence", type=Path, default=DEFAULT_CADENCE)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--news-brief-dir", type=Path, default=DEFAULT_NEWS_BRIEFS)
    parser.add_argument("--media-brief-dir", type=Path, default=DEFAULT_MEDIA_BRIEFS)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--force-stream",
        choices=("canonical_depth", "health_news", "evergreen_knowledge"),
        help="Create one approval-gated draft even when today's cadence is complete.",
    )
    parser.add_argument(
        "--topic-ledger", type=Path, default=DEFAULT_TOPIC_LEDGER,
        help="Durable unbounded topic lifecycle ledger.",
    )
    parser.add_argument(
        "--force-topic",
        help="Use one exact, scope-checked, non-duplicate women's health topic.",
    )
    args = parser.parse_args()
    manifest = run(
        cadence_path=args.cadence,
        state_path=args.state,
        news_brief_dir=args.news_brief_dir,
        media_brief_dir=args.media_brief_dir,
        manifest_path=args.manifest,
        force_stream=args.force_stream,
        topic_override=args.force_topic,
        topic_ledger_path=args.topic_ledger,
    )
    print(json.dumps({
        "drafts_ready": len(manifest["jobs"]),
        "skipped": len(manifest["skipped"]),
        "errors": len(manifest["errors"]),
        "public_execution_allowed": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
