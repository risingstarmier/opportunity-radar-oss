from __future__ import annotations

import re
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from .http import validate_url_syntax_and_host
from .models import Source
from .settings import (
    add_custom_external_link,
    get_custom_external_links,
    get_effective_categories,
    get_profile,
    update_categories,
    update_profile,
)

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
ALLOWED_IMPORT_TYPES = {
    "rss",
    "ajo_rss",
    "inspire_jobs",
    "inspire_conf",
    "astro_web",
    "web_list",
    "page_watch",
    "pi_watch",
    "greenhouse",
    "lever",
    "ashby",
}


def _public_config(value: Any) -> Any:
    if isinstance(value, list):
        return [_public_config(v) for v in value]
    if isinstance(value, dict):
        return {
            k: _public_config(v) for k, v in value.items()
            if not re.search(r"key|token|password|secret|auth|cookie|headers|webhook", str(k), re.IGNORECASE)
            or k in {"keywords", "exclude_keywords", "include_keywords"}
        }
    return value


def export_recipe_dict(db: Session) -> dict[str, Any]:
    profile = get_profile(db)
    safe_profile = {
        "radar_name": profile["radar_name"],
        "radar_subtitle": profile["radar_subtitle"],
        "focus_topic": profile["focus_topic"],
        "region_mode": profile["region_mode"],
        "exclude_regions": list(profile.get("exclude_regions") or []),
        "user_stage": profile["user_stage"],
        "target_funding": profile.get("target_funding", "any"),
        "must_keywords": list(profile.get("must_keywords") or []),
        "exclude_keywords": list(profile.get("exclude_keywords") or []),
        "auto_sync_hours": int(profile.get("auto_sync_hours", 24)),
        "rsshub_base_url": profile.get("rsshub_base_url", ""),
    }
    sources = (
        db.execute(
            select(Source)
            .where(Source.source_type != "manual_clip")
            .order_by(Source.platform, Source.slug)
        )
        .scalars()
        .all()
    )
    return {
        "schema_version": 2,
        "profile": safe_profile,
        "categories": get_effective_categories(db),
        "sources": [
            {
                "slug": s.slug,
                "name": s.name,
                "platform": s.platform or s.name,
                "source_type": s.source_type,
                "url": s.url,
                "topic_tags": list(s.topic_tags or []),
                "enabled": bool(s.enabled),
                "lifecycle_status": s.lifecycle_status,
                "config": _public_config(s.config or {}),
            }
            for s in sources
        ],
        "external_links": get_custom_external_links(db),
    }


def export_recipe_yaml(db: Session) -> str:
    data = export_recipe_dict(db)
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100)


def import_recipe_yaml(
    db: Session,
    yaml_text: str,
    *,
    apply_profile: bool = True,
    replace_sources: bool = False,
) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML 格式有误，请检查缩进与引号：{exc}") from exc
    if not isinstance(raw, dict):
        raise TypeError("配方内容必须是合法的 YAML 对象")

    # Pre-validate all source entries BEFORE mutating DB (safe replace_sources!)
    valid_entries: list[dict[str, Any]] = []
    skipped = 0
    for entry in raw.get("sources") or []:
        if not isinstance(entry, dict):
            skipped += 1
            continue
        slug = str(entry.get("slug") or "").strip().lower()
        url = str(entry.get("url") or "").strip()
        stype = str(entry.get("source_type") or "rss").strip()
        if not SLUG_RE.match(slug) or stype not in ALLOWED_IMPORT_TYPES:
            skipped += 1
            continue
        try:
            url = validate_url_syntax_and_host(url)
        except ValueError:
            skipped += 1
            continue
        valid_entries.append({**entry, "slug": slug, "url": url, "source_type": stype})

    if apply_profile and isinstance(raw.get("profile"), dict):
        private_fields = {"share_personal_context", "background_brief", "preferences_note", "wizard_completed"}
        update_profile(db, {k: v for k, v in raw["profile"].items() if k not in private_fields})

    if apply_profile and isinstance(raw.get("categories"), list) and raw["categories"]:
        update_categories(db, raw["categories"])

    if replace_sources and valid_entries:
        old_sources = (
            db.execute(select(Source).where(Source.source_type != "manual_clip")).scalars().all()
        )
        from .system_health import backup_before_removing_sources

        backup_before_removing_sources(db, old_sources)
        keep = {v["slug"] for v in valid_entries}
        for os_item in old_sources:
            if os_item.slug in keep:
                continue
            db.delete(os_item)
        db.flush()

    created = updated = 0
    for entry in valid_entries:
        slug = entry["slug"]
        stype = entry["source_type"]
        url = entry["url"]
        existing = db.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
        fields = {
            "name": str(entry.get("name") or slug).strip()[:250],
            "platform": str(entry.get("platform") or entry.get("name") or slug).strip()[:120],
            "source_type": stype,
            "url": url,
            "topic_tags": [str(t).strip().lower() for t in (entry.get("topic_tags") or []) if str(t).strip()],
            "config": dict(entry.get("config") or {}),
            "pack_name": "recipe-import",
        }
        if existing is None:
            status = str(entry.get("lifecycle_status") or "ACTIVE").upper()
            if status not in {"ACTIVE", "PROBATION", "PAUSED", "ARCHIVED"}:
                status = "ACTIVE"
            db.add(
                Source(
                    slug=slug,
                    lifecycle_status=status,
                    enabled=status in {"ACTIVE", "PROBATION"},
                    **fields,
                )
            )
            created += 1
        else:
            for k, v in fields.items():
                setattr(existing, k, v)
            updated += 1
    db.commit()

    links_added = 0
    for link in raw.get("external_links") or []:
        if isinstance(link, dict) and link.get("url"):
            try:
                add_custom_external_link(db, link)
                links_added += 1
            except ValueError:
                pass

    return {
        "ok": True,
        "sources_created": created,
        "sources_updated": updated,
        "sources_skipped": skipped,
        "external_links_added": links_added,
        "message": f"配方导入完成：新增 {created} 个信源、更新 {updated} 个信源"
        + (f"、跳过非法条目 {skipped} 条" if skipped else "")
        + (f"、外链 {links_added} 条" if links_added else ""),
    }
