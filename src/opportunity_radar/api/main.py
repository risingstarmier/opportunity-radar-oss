from __future__ import annotations

import base64
import re
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from .. import __version__, card_facts, card_language, radar_scope, semantic, translation
from ..advisor import compute_profile_match, get_or_generate_advisor
from ..assistant import (
    chat_with_assistant,
    clear_assistant_history,
    generate_voice_briefing_script,
    get_assistant_history,
)
from ..calendar_export import build_opportunities_ics
from ..config import PROJECT_ROOT
from ..daily_report import generate_daily_report, list_daily_reports
from ..db import SessionLocal, engine, get_db, init_db
from ..deep_crawl import deep_enrich_single_opportunity, deep_enrich_top_opportunities
from ..demo import seed_demo_opportunities
from ..discovery import clip_opportunity, discover_sources
from ..employment import build_employment_view
from ..enrichment import count_pending_enrichment, enrich_opportunities
from ..heat import compute_opportunity_heat, recompute_heat_tiers
from ..http import validate_url_syntax_and_host
from ..ingestion.bundle_workspace import (
    apply_bundle_selection,
    build_bundle_workspace,
    create_bundle_region,
    delete_bundle_region,
    reset_bundle_customizations,
    update_bundle_region,
)
from ..ingestion.packs import (
    add_source_to_pack,
    apply_source_pack,
    apply_starter_bundle,
    compose_starter_bundle,
    create_custom_source_pack,
    delete_custom_source_pack,
    get_bundle_matrix,
    list_source_packs,
    list_starter_bundles,
    remove_source_from_pack,
    source_tracks_for,
    uninstall_source_pack,
)
from ..ingestion.probe import probe_source_url
from ..ingestion.sync import SyncInProgressError, dedupe_existing_opportunities, run_sync
from ..llm import list_remote_models, test_llm_connection
from ..memory import (
    archive_expired_opportunities,
    get_memory,
    rebuild_preference_memory,
    update_memory,
)
from ..mobile_access import (
    MOBILE_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    build_sanitized_mobile_snapshot,
    check_remote_request_gate,
    client_rate_key,
    export_mobile_static_site,
    get_mobile_network_bundle,
    get_mobile_settings_public,
    is_local_console_request,
    is_mobile_authenticated,
    issue_mobile_session_cookie,
    render_standalone_mobile_html,
    sanitize_briefing_for_unauthenticated_visitor,
    update_mobile_settings,
    verify_pin_or_ticket,
)
from ..models import Opportunity, Source, SyncRun
from ..normalization import infer_funding_tier, is_china_location, matches_region_policy
from ..notify import (
    get_notify_public,
    send_digest_notification,
    send_test_notification,
    update_notify_settings,
)
from ..progress import finish_progress, get_all_progress, start_progress, update_progress
from ..recipes import export_recipe_yaml, import_recipe_yaml
from ..rss_export import build_daily_reports_rss, build_integrations_info, build_opportunities_rss
from ..scheduler import run_autopilot_cycle, start_autopilot_scheduler, stop_autopilot_scheduler
from ..search_engine import hybrid_search_opportunities, smart_search_opportunities
from ..settings import (
    LLM_PROVIDERS,
    add_custom_external_link,
    delete_custom_external_link,
    get_effective_categories,
    get_effective_external_links,
    get_llm_public,
    get_llm_raw,
    get_profile,
    get_voice_public,
    update_categories,
    update_llm_settings,
    update_profile,
    update_voice_settings,
)
from ..subfields import classify_subfield, list_subfields, subfield_label_for
from ..system_health import (
    backup_before_removing_sources,
    create_db_backup,
    get_system_health,
    repair_single_source,
    restore_db_backup,
    run_system_self_heal,
    safe_system_reset,
)
from ..voice import synthesize_speech, transcribe_audio

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
SourceType = Literal[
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
    "manual_clip",
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    start_autopilot_scheduler()
    stop_translation = translation.start(SessionLocal, engine)
    stop_semantic = semantic.start(SessionLocal, engine)
    try:
        yield
    finally:
        stop_translation()
        stop_semantic()
        stop_autopilot_scheduler()


app = FastAPI(
    title="Opportunity Radar API",
    version=__version__,
    description="Local service for monitoring sources and tracking applications.",
    lifespan=lifespan,
)


@app.middleware("http")
async def _mobile_security_gate_middleware(request: Request, call_next):
    if not is_local_console_request(request):
        db_gen = app.dependency_overrides.get(get_db, get_db)()
        try:
            db = next(db_gen)
            blocked = check_remote_request_gate(request, db)
            if blocked is not None:
                status_code, msg = blocked
                return JSONResponse(status_code=status_code, content={"detail": msg})
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass
    return await call_next(request)


@app.middleware("http")
async def _security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=()")
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8010",
        "http://localhost:8010",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization"],
)


class SourceCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=128)
    name: str = Field(min_length=1, max_length=256)
    platform: str = Field(default="", max_length=128)
    source_type: SourceType = "rss"
    url: str = Field(min_length=4, max_length=2000)
    topic_tags: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    lifecycle_status: Literal["ACTIVE", "PROBATION", "PAUSED", "ARCHIVED"] = "ACTIVE"

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        slug = value.strip().lower()
        if not SLUG_RE.match(slug):
            raise ValueError("slug 仅允许小写字母、数字、- 和 _，且需以字母或数字开头")
        return slug

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("name 不能为空")
        return name

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_url_syntax_and_host(value)


class SourceUpdate(BaseModel):
    name: str | None = None
    platform: str | None = None
    url: str | None = None
    enabled: bool | None = None
    lifecycle_status: Literal["ACTIVE", "PROBATION", "PAUSED", "ARCHIVED"] | None = None
    config: dict[str, Any] | None = None


class ProbeRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2000)
    prefer_mode: Literal["auto", "web_list", "page_watch", "pi_watch"] = "auto"


class ApplyPackRequest(BaseModel):
    lifecycle_status: Literal["ACTIVE", "PROBATION"] = "ACTIVE"


class ApplyBundleRequest(BaseModel):
    tracks: list[str] | None = None
    include_global_hubs: bool = False
    apply_profile: bool = True
    replace_existing: bool = False


class ComposeBundleRequest(BaseModel):
    selected_slugs: list[str] | None = None
    regions: list[str] = Field(min_length=1)
    tracks: list[str] | None = None
    include_global_hubs: bool = True
    apply_profile: bool = True
    replace_existing: bool = False
    dry_run: bool = False


class BundleRegionTopicPayload(BaseModel):
    id: str | None = None
    label: str = ""
    emoji: str | None = None
    desc: str | None = None
    source_slugs: list[str] = Field(default_factory=list)


class BundleRegionUpdateRequest(BaseModel):
    title: str | None = None
    emoji: str | None = None
    countries: str | None = None
    subtitle: str | None = None
    hidden: bool | None = None
    hidden_topics: list[str] | None = None
    topic_lists: dict[str, list[str] | None] | None = None
    extra_topics: list[BundleRegionTopicPayload] | None = None
    topics: list[BundleRegionTopicPayload] | None = None


class BundleRegionCreateRequest(BaseModel):
    board: str = "cn"
    title: str = ""
    emoji: str | None = None
    countries: str | None = None
    subtitle: str | None = None
    topics: list[BundleRegionTopicPayload] = Field(default_factory=list)


class ApplySelectionRequest(BaseModel):
    source_slugs: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    apply_profile: bool = True
    replace_existing: bool = False


class CreatePackRequest(BaseModel):
    name: str = Field(default="", max_length=64)
    title: str = Field(min_length=1, max_length=120)
    description: str = ""
    include_active_sources: bool = False


class PackSourceAddRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=128)
    name: str = Field(min_length=1, max_length=256)
    platform: str = ""
    source_type: SourceType = "web_list"
    url: str = Field(min_length=4, max_length=2000)
    topic_tags: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_url_syntax_and_host(value)


class OpportunityStatusRequest(BaseModel):
    user_status: Literal["new", "saved", "preparing", "applied", "hidden"] | None = None
    user_note: str | None = Field(default=None, max_length=1000)


class EventRequest(BaseModel):
    event_type: str
    target_type: str = "document"
    target_id: str | int


class ProfileUpdateRequest(BaseModel):
    radar_name: str | None = None
    radar_subtitle: str | None = None
    focus_topic: str | None = None
    region_mode: Literal["global", "overseas_only", "china_only"] | None = None
    exclude_regions: list[str] | None = None
    user_stage: Literal[
        "any", "undergrad", "gap_bachelor", "master", "phd", "postdoc", "professional"
    ] | None = None
    preferences_note: str | None = None
    wizard_completed: bool | None = None
    auto_sync_hours: int | None = Field(default=None, ge=0, le=168)
    target_funding: Literal["any", "funded_only", "full_only"] | None = None
    must_keywords: list[str] | None = None
    exclude_keywords: list[str] | None = None
    background_brief: str | None = None
    share_personal_context: bool | None = None
    rsshub_base_url: str | None = None


class HeatRecomputeRequest(BaseModel):
    auto_deep_crawl_hot: bool = False
    deep_crawl_limit: int = Field(default=4, ge=1, le=6)


class LLMUpdateRequest(BaseModel):
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    auto_enrich_on_sync: bool | None = None
    daily_enrich_limit: int | None = Field(default=None, ge=0, le=500)


class LLMTestRequest(BaseModel):
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None


class VoiceUpdateRequest(BaseModel):
    provider: Literal["siliconflow", "browser", "openai"] | None = None
    base_url: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    tts_model: str | None = None
    tts_voice: str | None = None
    asr_model: str | None = None
    speed: float | None = Field(default=None, ge=0.6, le=1.8)


class VoiceTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: str | None = None
    speed: float | None = Field(default=None, ge=0.6, le=1.8)


class VoiceASRRequest(BaseModel):
    audio_base64: str = Field(min_length=16)
    filename: str = "voice.webm"
    mime_type: str = "audio/webm"


NotifyChannelType = Literal[
    "none",
    "email",
    "ntfy",
    "bark",
    "discord",
    "slack",
    "telegram",
    "feishu",
    "dingtalk",
    "wecom",
    "webhook",
]


class NotifyUpdateRequest(BaseModel):
    channel: NotifyChannelType | None = None
    webhook_url: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_to: str | None = None
    clear_secret: bool = False
    urgent_days: int | None = Field(default=None, ge=1, le=60)
    min_match_score: int | None = Field(default=None, ge=0, le=100)
    include_hot_only: bool | None = None
    autopilot_enabled: bool | None = None
    autopilot_time: str | None = None
    autopilot_sync: bool | None = None
    autopilot_enrich: bool | None = None
    autopilot_push: bool | None = None


class NotifyTestRequest(BaseModel):
    channel: NotifyChannelType | None = None
    webhook_url: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_to: str | None = None


class DailyReportGenerateRequest(BaseModel):
    use_llm: bool = True
    push: bool = False


class SourceRepairRequest(BaseModel):
    fallback_to_external: bool = False


class SystemHealRequest(BaseModel):
    remove_offtopic_sources: bool = True
    resync_errored: bool = True


class SystemBackupRequest(BaseModel):
    tag: str = Field(default="manual", max_length=28)


class SystemRestoreRequest(BaseModel):
    filename: str = Field(min_length=8, max_length=120)


class SystemResetRequest(BaseModel):
    scope: Literal["clean_noise", "reset_opportunities", "factory_reset"]
    preserve_secrets: bool = True


class DeepEnrichBatchRequest(BaseModel):
    limit: int = Field(default=6, ge=1, le=12)
    force: bool = False


class MemoryUpdateRequest(BaseModel):
    assistant_notes: list[str] | None = None
    add_note: str | None = Field(default=None, max_length=160)
    liked_keywords: list[str] | None = None
    disliked_keywords: list[str] | None = None
    reset: bool = False


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    focused_opportunity_id: int | None = None


class LocalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=400)
    pool_ids: list[int] = Field(max_length=100_000)


class SmartSearchRequest(BaseModel):
    pool_ids: list[int] | None = Field(default=None, max_length=100_000)
    query: str = Field(min_length=1, max_length=400)
    use_llm: bool = True
    limit: int = Field(default=40, ge=1, le=120)


class CategoriesUpdateRequest(BaseModel):
    items: list[dict[str, str]]


class EnrichRequest(BaseModel):
    limit: int | None = Field(default=None, ge=1, le=200)
    force: bool = False
    target_ids: list[int] | None = Field(default=None, max_length=200)

class ClipRequest(BaseModel):
    url: str = ""
    raw_text: str = ""
    category_hint: str = ""


class DiscoverRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=400)
    region_mode: Literal["global", "overseas_only", "china_only"] | None = None


class BatchSourceItem(BaseModel):
    slug: str = Field(min_length=2, max_length=128)
    name: str = Field(min_length=1, max_length=256)
    platform: str = Field(default="", max_length=128)
    source_type: SourceType = "web_list"
    url: str = Field(min_length=4, max_length=2000)
    topic_tags: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_url_syntax_and_host(value)


class BatchSourcesRequest(BaseModel):
    items: list[BatchSourceItem]


class BulkSourcesRequest(BaseModel):
    action: Literal["pause", "enable", "uninstall"]
    tracks: list[str] = Field(default_factory=list, max_length=12)
    slugs: list[str] = Field(default_factory=list, max_length=500)


class ExternalLinkCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    platform: str = ""
    url: str = Field(min_length=4, max_length=2000)
    note: str = ""
    badge: str = "快捷外链"

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return validate_url_syntax_and_host(value)


class RecipeImportRequest(BaseModel):
    yaml_text: str = Field(min_length=4)
    apply_profile: bool = True
    replace_sources: bool = False



def _source_dict(src: Source, count: int | None = None) -> dict[str, Any]:
    return {
        "id": src.id,
        "slug": src.slug,
        "name": src.name,
        "platform": src.platform or src.name,
        "source_type": src.source_type,
        "url": src.url,
        "topic_tags": list(src.topic_tags or []),
        "tracks": source_tracks_for(src),
        "reliability_tier": src.reliability_tier,
        "difficulty_tier": src.difficulty_tier,
        "config": dict(src.config or {}),
        "enabled": src.enabled,
        "lifecycle_status": src.lifecycle_status,
        "pack_name": src.pack_name,
        "last_checked_at": src.last_checked_at.isoformat() if src.last_checked_at else None,
        "last_error": src.last_error,
        "last_fetched": src.last_fetched,
        "last_inserted": src.last_inserted,
        "doc_count": count if count is not None else 0,
    }


def _opportunity_item(
    opp: Opportunity,
    source_slug: str,
    labels: dict[str, str],
    *,
    overrides=None,
    translation_pair: tuple[str, str] | None = None,
    idx: int = 0,
    match_score: int = 75,
    match_reasons: list[str] | None = None,
    heat_score: int | None = None,
    heat_tier: str | None = None,
    signal_count: int | None = None,
    heat_reasons: list[str] | None = None,
) -> dict[str, Any]:
    summary = opp.summary or ""
    zh_title, zh_oneliner, kind, preview = card_language.display(opp, translation_pair)
    is_enriched = bool(translation.chinese(opp.zh_title) and opp.enriched_at is not None)
    employment = build_employment_view(opp)
    funding_tier = (
        opp.funding_tier
        if opp.funding_tier and opp.funding_tier != "unknown"
        else infer_funding_tier(opp.funding)
    )
    track, track_reason = radar_scope.classify(opp, overrides)
    checked = opp.source.last_checked_at
    if checked and checked.tzinfo is None:
        checked = checked.replace(tzinfo=UTC)
    recent = (opp.raw or {}).get("_radar_change")
    if (opp.user_status not in {"saved", "preparing", "applied"}
            or not isinstance(recent, dict) or not isinstance(recent.get("at"), str)
            or not isinstance(recent.get("lines"), list)
            or not all(isinstance(line, str) for line in recent["lines"])):
        recent = None
    eff_heat_score = heat_score if heat_score is not None else int(opp.heat_score or 50)
    eff_heat_tier = heat_tier or opp.heat_tier or "L1_cold"
    eff_sig_cnt = signal_count if signal_count is not None else int(opp.signal_count or 1)
    eff_heat_reasons = list(heat_reasons if heat_reasons is not None else (opp.heat_reasons or []))
    sf_key = opp.subfield or ""
    sf_lbl = opp.subfield_label or ""
    if not sf_key:
        sf_key, sf_lbl = classify_subfield(
            title=opp.title or "",
            zh_title=opp.zh_title or "",
            summary=summary,
            institution=opp.institution or "",
            tags=list(opp.tags or []),
        )
    elif not sf_lbl:
        sf_lbl = subfield_label_for(sf_key)
    card = card_language.present_card(opp, translation_pair, track=track)
    facts = card_facts.facts(opp, track, employment, card)
    category = facts["categories"][0]
    category_label = facts["stage"] or {"phd": "博士", "master": "硕士"}.get(category) or labels.get(category, category)
    return {
        "id": opp.id,
        "title": opp.title,
        "url": opp.url,
        "source": source_slug,
        "track": track,
        "track_reason": track_reason,
        "platform": opp.platform,
        "also_platforms": list(opp.also_platforms or []),
        "score": opp.fit_score,
        "reason": zh_oneliner,
        "card": {
            "kind": kind, "excerpt": preview, **card, **facts,
            "location": card_language.gloss(opp.location),
            "eligibility": card_language.gloss(opp.eligibility),
            "funding": card_language.gloss(opp.funding),
            "mode": card_language.gloss(employment.get("work_mode")),
            "salary": card_language.gloss(employment.get("salary")),
        },
        "summary": summary,
        "tags": list(opp.tags or []),
        "type": category,
        "subfield": sf_key,
        "subfield_label": sf_lbl,
        "published_at": opp.published_at.isoformat() if opp.published_at else None,
        "label": category_label,
        "zh_title": zh_title,
        "zh_oneliner": zh_oneliner,
        "heat_score": eff_heat_score,
        "heat_tier": eff_heat_tier,
        "signal_count": eff_sig_cnt,
        "heat_reasons": eff_heat_reasons,
        "rank": idx,
        "match_score": match_score,
        "match_reasons": list(match_reasons or []),
        "user_status": opp.user_status or "new",
        "user_note": opp.user_note or "",
        "opportunity": {
            "category": category,
            "category_label": category_label,
            "subfield": sf_key,
            "subfield_label": sf_lbl,
            "zh_title": zh_title,
            "institution": opp.institution or "官方机构",
            "location": opp.location or "待确认",
            "deadline": opp.deadline or "见官网",
            "source_checked_at": checked.isoformat() if checked else None,
            "source_failed": bool(opp.source.last_error),
            "recent_change": recent,
            "funding": opp.funding or "详见官网",
            "funding_tier": funding_tier,
            "eligibility": opp.eligibility or "详见官方申请说明",
            "zh_oneliner": zh_oneliner,
            "action_checklist": list(opp.action_checklist or []),
            "apply_url": opp.apply_url or opp.url,
            "platform": opp.platform,
            "also_platforms": list(opp.also_platforms or []),
            "stage_tags": list(opp.stage_tags or []),
            "red_flags": list(opp.red_flags or []),
            "fit_label": opp.fit_label or "",
            "fit_reason": opp.fit_reason or "",
            "evidence_quote": opp.evidence_quote or "",
            "employment": employment,
            "is_enriched": is_enriched,
            "detail_fetched": bool(opp.detail_text and len(opp.detail_text) >= 40),
            "detail_chars": len(opp.detail_text or ""),
            "heat_score": eff_heat_score,
            "heat_tier": eff_heat_tier,
            "signal_count": eff_sig_cnt,
            "heat_reasons": eff_heat_reasons,
            "user_status": opp.user_status or "new",
            "user_note": opp.user_note or "",
            "is_china": is_china_location(
                text_blob=f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''}"
            ),
            "fit_score": opp.fit_score,
            "match_score": match_score,
            "match_reasons": list(match_reasons or []),
        },
    }


def _list_opportunities(
    db: Session, *, category: str | None = None, platform: str | None = None, limit: int | None = 250
) -> list[dict[str, Any]]:
    cats = get_effective_categories(db)
    labels = {c["key"]: c["label"] for c in cats}
    profile = get_profile(db)
    memory = get_memory(db)
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])
    stmt = (
        select(Opportunity, Source.slug)
        .options(contains_eager(Opportunity.source))
        .join(Source, Source.id == Opportunity.source_id)
        .where(
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
        )
    )
    if category:
        stmt = stmt.where(Opportunity.category == category)
    if platform:
        stmt = stmt.where(Opportunity.platform == platform)
    rows = db.execute(stmt).all()
    overrides = radar_scope.choices(db)
    scored = []
    for opp, slug in rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {(opp.summary or '')[:300]}"
        if not matches_region_policy(
            text_blob=blob,
            region_mode=region_mode,
            exclude_regions=exclude_regions,
        ):
            continue
        ms, rs = compute_profile_match(opp, profile, memory=memory)
        hs, ht, sc, hr = compute_opportunity_heat(opp, match_score=ms)
        scored.append((opp, slug, ms, rs, hs, ht, sc, hr))
    scored.sort(key=lambda x: (x[2], x[4], float(x[0].fit_score or 0.0), x[0].id), reverse=True)
    translations = translation.cached(db, [row[0].id for row in scored[:limit]])
    return [
        _opportunity_item(
            opp,
            slug,
            labels,
            overrides=overrides,
            translation_pair=translations.get(opp.id),
            idx=i + 1,
            match_score=ms,
            match_reasons=rs,
            heat_score=hs,
            heat_tier=ht,
            signal_count=sc,
            heat_reasons=hr,
        )
        for i, (opp, slug, ms, rs, hs, ht, sc, hr) in enumerate(scored[:limit])
    ]


@app.put("/api/v1/radar/{opportunity_id}/{track}")
def set_track(
    request: Request,
    opportunity_id: int,
    track: Literal["research", "employment", "auto"],
    db: Session = Depends(get_db),  # noqa: B008
):
    from ..models import RadarChoice

    if not is_local_console_request(request):
        raise HTTPException(403)
    opp = db.get(Opportunity, opportunity_id)
    if not opp:
        raise HTTPException(404)
    choice = db.get(RadarChoice, opportunity_id)
    if track == "auto":
        if choice:
            db.delete(choice)
    else:
        db.merge(RadarChoice(opportunity_id=opp.id, url=opp.canonical_url, track=track))
    db.commit()
    return {"ok": True}


@app.post("/api/v1/events/preview")
def event_preview(request: Request, split: int | None = None, db: Session = Depends(get_db)):  # noqa: B008
    from ..events import project

    if not is_local_console_request(request):
        raise HTTPException(403)
    ids = [x["id"] for x in _list_opportunities(db, limit=None)]
    if split is not None and split not in ids:
        raise HTTPException(404)
    return project(db, ids, split)


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    import os

    from ..search_index import VERSION

    return {
        "status": "ok",
        "version": __version__,
        "time": datetime.now(UTC).isoformat(),
        "desktop": os.getenv("OR_NATIVE_HOST") == "1",
        "index": VERSION[:12],
        "schema": "events-1",
    }


@app.get("/api/v1/sync/state")
def sync_state(request: Request, db: Session = Depends(get_db)):  # noqa: B008
    if not is_local_console_request(request):
        raise HTTPException(403)
    from ..scheduler import paused

    last = db.scalar(select(SyncRun).order_by(SyncRun.id.desc()).limit(1))
    issues = db.scalars(
        select(Source.name).where(
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            Source.last_error.is_not(None),
            Source.last_error != "",
        )
    ).all()
    return {
        "paused": paused(),
        "tasks": get_all_progress(),
        "failed": issues,
        "last": last.finished_at.isoformat() if last and last.finished_at else "",
        "inserted": last.inserted if last else 0,
        "updated": last.updated if last else 0,
    }


@app.get("/api/v1/tasks/progress")
def tasks_progress_api() -> dict[str, Any]:
    return get_all_progress()


@app.get("/api/v1/meta")
def meta(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return {
        "categories": get_effective_categories(db),
        "external_links": _merged_external_links(db),
        "profile": get_profile(db),
        "llm": get_llm_public(db),
    }


@app.get("/api/v1/settings")
def get_settings_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return {
        "profile": get_profile(db),
        "llm": get_llm_public(db),
        "voice": get_voice_public(db),
        "notify": get_notify_public(db),
        "memory": get_memory(db),
        "categories": get_effective_categories(db),
        "pending_enrichment": count_pending_enrichment(db),
    }


@app.put("/api/v1/settings/profile")
def put_profile_api(
    payload: ProfileUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    patch = payload.model_dump(exclude_none=True)
    if patch.get("rsshub_base_url"):
        try:
            patch["rsshub_base_url"] = validate_url_syntax_and_host(
                patch["rsshub_base_url"], allow_local=True
            ).rstrip("/")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return update_profile(db, patch)


class SemanticSettings(BaseModel):
    mode: Literal["off", "local", "cloud"]
    api_key: str | None = Field(None, max_length=512)
    clear: bool = False


@app.get("/api/v1/settings/semantic")
def semantic_status(db: Session = Depends(get_db)):  # noqa: B008
    return semantic.public_config(db)


@app.post("/api/v1/settings/semantic/test")
def semantic_test(payload: SemanticSettings, db: Session = Depends(get_db)):  # noqa: B008
    if payload.mode != "cloud":
        raise HTTPException(status_code=422,detail="请选择硅基流动。")
    key = (payload.api_key or "").strip() or semantic.config(db)[1]
    if not key:
        raise HTTPException(status_code=422,detail="请填写硅基流动 API Key。")
    try:
        semantic.encode("cloud", key, ["Opportunity Radar"], query=True)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, OverflowError) as exc:
        raise HTTPException(status_code=400,detail="连接失败，请检查密钥、额度和网络。") from exc
    return {"ok":True}


@app.put("/api/v1/settings/semantic")
def semantic_settings(payload: SemanticSettings, db: Session = Depends(get_db)):  # noqa: B008
    try:
        return semantic.update(db, payload.mode, payload.api_key, payload.clear)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/v1/settings/llm")
def put_llm_api(
    payload: LLMUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return update_llm_settings(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/settings/llm/test")
def test_llm_api(
    payload: LLMTestRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    raw = get_llm_raw(db)
    target_provider = (payload.provider or raw["provider"] or "").strip().lower()
    prov_meta = LLM_PROVIDERS.get(target_provider) or {}
    same_provider = target_provider == raw["provider"]

    base_url = (
        payload.base_url
        or (raw["base_url"] if same_provider else prov_meta.get("base_url") or "")
    ).strip().rstrip("/")
    model = (
        payload.model
        or (raw["model"] if same_provider else prov_meta.get("default_model") or "")
    ).strip()

    if not base_url:
        return {"ok": False, "model": model, "latency_ms": 0, "message": "请先填写接口地址（Base URL）"}
    try:
        validate_url_syntax_and_host(base_url, allow_local=target_provider in {"ollama", "custom"})
    except ValueError as exc:
        return {"ok": False, "model": model, "latency_ms": 0, "message": f"接口地址不合法：{exc}"}

    incoming_key = (payload.api_key or "").strip()
    is_key_optional = bool(prov_meta.get("key_optional", False)) or target_provider == "ollama"
    target_netloc = urlsplit(base_url).netloc.lower()
    stored_netloc = urlsplit(str(raw.get("base_url") or "")).netloc.lower()
    official_netloc = urlsplit(str(prov_meta.get("base_url") or "")).netloc.lower()
    same_host = bool(target_netloc and target_netloc == stored_netloc)

    if incoming_key and "••••" not in incoming_key and incoming_key != "本地免 Key":
        api_key = incoming_key
    elif is_key_optional:
        api_key = "ollama"
    elif same_provider and same_host:
        api_key = raw["effective_api_key"]
    elif target_provider == "custom":
        api_key = str((raw.get("provider_keys") or {}).get(f"custom:{target_netloc}") or "")
    elif official_netloc and target_netloc == official_netloc:
        # Only allow saved key for target_provider when hitting that provider's EXACT official host!
        api_key = str((raw.get("provider_keys") or {}).get(target_provider) or "")
    else:
        api_key = ""

    if not api_key:
        return {
            "ok": False,
            "model": model,
            "latency_ms": 0,
            "message": "请先填写当前平台对应的 API Key 再测试（出于安全考虑，不会跨平台复用其他 Key）",
        }
    return test_llm_connection(base_url=base_url, api_key=api_key, model=model)


@app.post("/api/v1/settings/llm/models")
def list_llm_models_api(
    payload: LLMTestRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    raw = get_llm_raw(db)
    target_provider = (payload.provider or raw["provider"] or "").strip().lower()
    prov_meta = LLM_PROVIDERS.get(target_provider) or {}
    same_provider = target_provider == raw["provider"]
    base_url = (
        payload.base_url
        or (raw["base_url"] if same_provider else prov_meta.get("base_url") or "")
    ).strip().rstrip("/")
    if not base_url:
        return {"ok": False, "models": [], "message": "请先填写接口地址（Base URL）"}
    try:
        validate_url_syntax_and_host(base_url, allow_local=target_provider in {"ollama", "custom"})
    except ValueError as exc:
        return {"ok": False, "models": [], "message": f"接口地址不合法：{exc}"}

    incoming_key = (payload.api_key or "").strip()
    is_key_optional = bool(prov_meta.get("key_optional", False)) or target_provider == "ollama"
    target_netloc = urlsplit(base_url).netloc.lower()
    stored_netloc = urlsplit(str(raw.get("base_url") or "")).netloc.lower()
    official_netloc = urlsplit(str(prov_meta.get("base_url") or "")).netloc.lower()
    same_host = bool(target_netloc and target_netloc == stored_netloc)

    if incoming_key and "••••" not in incoming_key and incoming_key != "本地免 Key":
        api_key = incoming_key
    elif is_key_optional:
        api_key = "ollama"
    elif same_provider and same_host:
        api_key = raw["effective_api_key"]
    elif target_provider == "custom":
        api_key = str((raw.get("provider_keys") or {}).get(f"custom:{target_netloc}") or "")
    elif official_netloc and target_netloc == official_netloc:
        api_key = str((raw.get("provider_keys") or {}).get(target_provider) or "")
    else:
        api_key = ""

    if not api_key and not is_key_optional:
        return {"ok": False, "models": [], "message": "请先粘贴当前平台的 API Key，即可实时拉取最新模型列表"}
    return list_remote_models(base_url=base_url, api_key=api_key)


@app.put("/api/v1/settings/voice")
def put_voice_api(
    payload: VoiceUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return update_voice_settings(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/v1/settings/notify")
def put_notify_api(
    payload: NotifyUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return update_notify_settings(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/notify/test")
def test_notify_api(
    payload: NotifyTestRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return send_test_notification(db, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/notify/digest")
def send_digest_notify_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    try:
        return send_digest_notification(db)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/demo/seed")
def seed_demo_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return seed_demo_opportunities(db)


@app.get("/api/v1/reports/daily")
def get_daily_reports_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    items = list_daily_reports(db)
    return {"latest": items[0] if items else None, "history": items}


@app.post("/api/v1/reports/daily/generate")
def generate_daily_report_api(
    payload: DailyReportGenerateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return generate_daily_report(db, use_llm=payload.use_llm, push=payload.push)


@app.post("/api/v1/autopilot/run")
def run_autopilot_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return run_autopilot_cycle(db)


@app.get("/api/v1/integrations/info")
def integrations_info_api(request: Request) -> dict[str, Any]:
    base = str(request.base_url).rstrip("/")
    return build_integrations_info(base_url=base, project_root=str(PROJECT_ROOT))


@app.get("/feed.xml")
@app.get("/api/v1/feed.xml")
def opportunities_rss_feed(
    request: Request,
    category: str | None = None,
    subfield: str | None = None,
    min_match: int = Query(default=0, ge=0, le=100),
    hot_only: bool = False,
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),  # noqa: B008
) -> Response:
    xml_body = build_opportunities_rss(
        db,
        base_url=str(request.base_url).rstrip("/"),
        category=category,
        subfield=subfield,
        min_match=min_match,
        hot_only=hot_only,
        limit=limit,
    )
    return Response(content=xml_body, media_type="application/rss+xml; charset=utf-8")


@app.get("/reports/daily.xml")
@app.get("/api/v1/reports/daily.xml")
def daily_reports_rss_feed(
    request: Request, db: Session = Depends(get_db)  # noqa: B008
) -> Response:
    xml_body = build_daily_reports_rss(db, base_url=str(request.base_url).rstrip("/"))
    return Response(content=xml_body, media_type="application/rss+xml; charset=utf-8")


@app.post("/api/v1/voice/tts")
def voice_tts_api(
    payload: VoiceTTSRequest, db: Session = Depends(get_db)  # noqa: B008
) -> Response:
    try:
        audio_bytes, media_type = synthesize_speech(
            db,
            text=payload.text,
            voice_override=payload.voice,
            speed_override=payload.speed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(content=audio_bytes, media_type=media_type)


@app.post("/api/v1/voice/asr")
def voice_asr_api(
    payload: VoiceASRRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        raw_b64 = payload.audio_base64.split(",", 1)[-1]
        audio_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"无效音频编码：{exc}") from exc
    try:
        return transcribe_audio(
            db,
            audio_bytes=audio_bytes,
            filename=payload.filename,
            content_type=payload.mime_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.put("/api/v1/settings/categories")
def put_categories_api(
    payload: CategoriesUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> list[dict[str, str]]:
    try:
        return update_categories(db, payload.items)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _merged_external_links(db: Session) -> list[dict[str, Any]]:
    return get_effective_external_links(db)


@app.get("/api/v1/external-links")
def external_links(db: Session = Depends(get_db)) -> list[dict[str, Any]]:  # noqa: B008
    return _merged_external_links(db)


@app.post("/api/v1/external-links")
def add_external_link_api(
    payload: ExternalLinkCreate, db: Session = Depends(get_db)  # noqa: B008
) -> list[dict[str, Any]]:
    try:
        add_custom_external_link(db, payload.model_dump())
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _merged_external_links(db)


@app.delete("/api/v1/external-links")
def delete_external_link_api(
    url: str = Query(min_length=4), db: Session = Depends(get_db)  # noqa: B008
) -> list[dict[str, Any]]:
    delete_custom_external_link(db, url)
    return _merged_external_links(db)


@app.get("/api/v1/briefing")
def briefing(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    profile = get_profile(db)
    items = _list_opportunities(db, limit=None)
    heat_summary = {
        "hot": sum(1 for x in items if x.get("heat_tier") == "L3_hot"),
        "warm": sum(1 for x in items if x.get("heat_tier") == "L2_warm"),
        "cold": sum(1 for x in items if x.get("heat_tier") == "L1_cold"),
    }
    payload_out = {
        "domain_slug": "opportunities",
        "domain_name": profile["radar_name"],
        "is_opportunity_mode": True,
        "profile": profile,
        "llm": get_llm_public(db),
        "voice": get_voice_public(db),
        "notify": get_notify_public(db),
        "memory": get_memory(db),
        "heat_summary": heat_summary,
        "pending_enrichment": count_pending_enrichment(db),
        "advisor": get_or_generate_advisor(db, force=False, allow_llm=False),
        "opportunities": items,
        "total": len(items),
        "generated_at": datetime.now(UTC).isoformat(),
        "categories": get_effective_categories(db),
        "subfields": list_subfields(),
        "external_links": _merged_external_links(db),
    }
    if not is_mobile_authenticated(request, db):
        return sanitize_briefing_for_unauthenticated_visitor(payload_out)
    return payload_out


@app.get("/api/v1/system/health")
def system_health_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return get_system_health(db)


@app.post("/api/v1/system/backup")
def system_backup_api(payload: SystemBackupRequest) -> dict[str, Any]:
    return create_db_backup(payload.tag)


@app.post("/api/v1/system/repair")
def system_repair_api(
    payload: SystemHealRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return run_system_self_heal(
            db,
            remove_offtopic_sources=payload.remove_offtopic_sources,
            resync_errored=payload.resync_errored,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/system/restore")
def system_restore_api(payload: SystemRestoreRequest) -> dict[str, Any]:
    try:
        return restore_db_backup(payload.filename)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/system/reset")
def system_reset_api(
    payload: SystemResetRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return safe_system_reset(
            db,
            scope=payload.scope,
            preserve_secrets=payload.preserve_secrets,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/sources/{slug}/repair")
def repair_source_api(
    slug: str, payload: SourceRepairRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return repair_single_source(db, slug, fallback_to_external=payload.fallback_to_external)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/applications")
def applications(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    """Keep personal applications independent of discovery ranking and source filters."""
    if not is_mobile_authenticated(request, db):
        raise HTTPException(status_code=403, detail="请先解锁")
    labels = {c["key"]: c["label"] for c in get_effective_categories(db)}
    rows = db.scalars(
        select(Opportunity)
        .join(Opportunity.source)
        .options(contains_eager(Opportunity.source))
        .where(Opportunity.user_status.in_(["saved", "preparing", "applied"]))
        .order_by(Opportunity.id.desc())
    ).all()
    items = []
    overrides = radar_scope.choices(db)
    translations = translation.cached(db, [row.id for row in rows])
    for row in rows:
        item = _opportunity_item(row, row.source.slug, labels, overrides=overrides, translation_pair=translations.get(row.id))
        item["paused"] = not (row.active and row.source.enabled and
                              row.source.lifecycle_status in ("ACTIVE", "PROBATION"))
        items.append(item)
    return {"items": items}


@app.get("/api/v1/opportunities")
def opportunities(
    request: Request,
    category: str | None = None,
    platform: str | None = None,
    limit: int = Query(default=250, ge=1, le=500),
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    items = _list_opportunities(db, category=category, platform=platform, limit=limit)
    if not is_mobile_authenticated(request, db):
        items = sanitize_briefing_for_unauthenticated_visitor({"opportunities": items})["opportunities"]
    return {"total": len(items), "items": items}




@app.get("/api/v1/opportunities/advisor")
def get_advisor_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return get_or_generate_advisor(db, force=False, allow_llm=False)


@app.post("/api/v1/opportunities/advisor/refresh")
def refresh_advisor_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return get_or_generate_advisor(db, force=True, allow_llm=True)


@app.post("/api/v1/opportunities/enrich")
def enrich_opportunities_api(
    payload: EnrichRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return enrich_opportunities(
        db, limit=payload.limit, force=payload.force, target_ids=payload.target_ids
    )


@app.post("/api/v1/opportunities/deep-enrich")
def deep_enrich_batch_api(
    payload: DeepEnrichBatchRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return deep_enrich_top_opportunities(db, limit=payload.limit, force=payload.force)


@app.post("/api/v1/opportunities/heat/recompute")
def recompute_heat_api(
    payload: HeatRecomputeRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return recompute_heat_tiers(
        db,
        auto_deep_crawl_hot=payload.auto_deep_crawl_hot,
        deep_crawl_limit=payload.deep_crawl_limit,
    )


@app.post("/api/v1/opportunities/{oid}/deep-enrich")
def deep_enrich_one_api(
    oid: int, force: bool = True, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return deep_enrich_single_opportunity(db, oid, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/memory")
def get_memory_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return get_memory(db)


@app.put("/api/v1/memory")
def put_memory_api(
    payload: MemoryUpdateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return update_memory(db, payload.model_dump(exclude_none=True))


@app.post("/api/v1/memory/rebuild")
def rebuild_memory_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return rebuild_preference_memory(db)


@app.post("/api/v1/memory/archive-expired")
def archive_expired_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return archive_expired_opportunities(db)


@app.get("/api/v1/assistant/history")
def get_assistant_history_api(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    if not is_mobile_authenticated(request, db):
        return {"messages": []}
    return {"messages": get_assistant_history(db)}


@app.delete("/api/v1/assistant/history")
def clear_assistant_history_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return clear_assistant_history(db)


@app.post("/api/v1/assistant/chat")
def assistant_chat_api(
    payload: AssistantChatRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return chat_with_assistant(
            db,
            message=payload.message,
            focused_opportunity_id=payload.focused_opportunity_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI 助理调用失败：{exc}") from exc


@app.post("/api/v1/assistant/briefing-script")
def assistant_briefing_script_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return generate_voice_briefing_script(db)


@app.post("/api/v1/search/local")
def local_search_api(payload: LocalSearchRequest, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    """Filter before ranking to prevent other boards from consuming the result limit."""
    result = hybrid_search_opportunities(
        db, query=payload.query, pool_ids=payload.pool_ids,
        limit=len(payload.pool_ids), respect_region_policy=False,
    )
    return {
        "matched_ids": [row["opp"].id for row in result["results"]],
        "exact": result["exact_mode"],
        "engine": result["engine"],
        "semantic": result["semantic"],
        "semantic_ids": result["semantic_ids"],
        "missing": {
            str(row["opp"].id): [
                clause["label"] for clause in result["parsed"]["clauses"]
                if clause["label"] not in row["highlights"]
            ]
            for row in result["results"] if not row["exact"]
        },
    }


@app.post("/api/v1/search/smart")
def smart_search_api(
    payload: SmartSearchRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return smart_search_opportunities(
        db,
        query=payload.query,
        use_llm=payload.use_llm,
        pool_ids=payload.pool_ids,
        limit=payload.limit,
    )


@app.post("/api/v1/opportunities/dedupe")
def dedupe_api(db: Session = Depends(get_db)) -> dict[str, int]:  # noqa: B008
    return {"merged": dedupe_existing_opportunities(db)}


_REFRESH_LOCK = threading.Lock()


def _run_background_refresh(failed_only=False) -> None:
    """Background worker: sync all sources, then auto-enrich. Uses its own DB session."""
    try:
        with SessionLocal() as job_db:
            try:
                summary = run_sync(job_db,failed_only=True) if failed_only else run_sync(job_db)
            except SyncInProgressError:
                finish_progress("refresh", label="已有同步任务进行中，请稍后再试")
                return
            update_progress(
                "refresh",
                done=1,
                total=2,
                label=f"同步完成（新增 {summary.inserted} 条），准备提炼…",
            )
            llm_cfg = get_llm_raw(job_db)
            enriched = 0
            if not failed_only and llm_cfg["has_api_key"] and llm_cfg.get("auto_enrich_on_sync", True):
                enrich_res = enrich_opportunities(job_db)
                enriched = int(enrich_res.get("enriched") or 0)
            finish_progress(
                "refresh",
                label=f"新增 {summary.inserted} 条 · 更新 {summary.updated} 条 · 提炼 {enriched} 条 · 失败 {summary.failed} 个来源",
            )
    except Exception:  # noqa: BLE001
        finish_progress("refresh", label="刷新中断，已保留本地资料，请检查网络后重试")
    finally:
        _REFRESH_LOCK.release()


@app.post("/api/v1/opportunities/refresh")
def refresh_opportunities(
    background: bool = False,
    failed_only: bool = False,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    if background or failed_only:
        if not _REFRESH_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="刷新任务正在进行中，请稍候")
        try:
            start_progress("refresh", total=2, label="正在后台刷新…")
            threading.Thread(
                target=_run_background_refresh,
                args=(failed_only,),
                name="or-refresh",
                daemon=True,
            ).start()
        except Exception:
            _REFRESH_LOCK.release()
            raise
        return {"status": "started", "started": True, "message": "已开始后台刷新"}
    try:
        summary = run_sync(db)
    except SyncInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    llm_cfg = get_llm_raw(db)
    enrich_res: dict[str, Any] | None = None
    if llm_cfg["has_api_key"] and llm_cfg.get("auto_enrich_on_sync", True):
        enrich_res = enrich_opportunities(db)
    return {
        "fetched": summary.fetched,
        "inserted": summary.inserted,
        "updated": summary.updated,
        "deduped": summary.deduped,
        "failed": summary.failed,
        "enriched": enrich_res["enriched"] if enrich_res else 0,
        "enrich_status": enrich_res["status"] if enrich_res else "skipped_no_key",
    }


@app.post("/api/v1/events")
def record_event(payload: EventRequest, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    try:
        oid = int(payload.target_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="target_id 必须为数字") from exc
    opp = db.get(Opportunity, oid)
    if opp is None:
        raise HTTPException(status_code=404, detail=f"Opportunity not found: {oid}")
    if payload.event_type == "noise":
        opp.active = False
        opp.user_status = "hidden"
    elif payload.event_type == "pin_evergreen":
        opp.user_status = "saved"
        opp.fit_score = max(float(opp.fit_score or 7.5), 9.6)
        tags = list(opp.tags or [])
        if "pinned" not in tags:
            tags.append("pinned")
            opp.tags = tags
    db.commit()
    return {"ok": True, "id": opp.id, "active": opp.active}




@app.patch("/api/v1/opportunities/{oid}/status")
def update_opportunity_status(
    oid: int, payload: OpportunityStatusRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    opp = db.get(Opportunity, oid)
    if opp is None:
        raise HTTPException(status_code=404, detail=f"Opportunity not found: {oid}")
    if payload.user_status is not None:
        opp.user_status = payload.user_status
        opp.active = payload.user_status != "hidden"
    if payload.user_note is not None:
        opp.user_note = payload.user_note.strip()
    db.commit()
    rebuild_preference_memory(db)
    return {
        "ok": True,
        "id": opp.id,
        "user_status": opp.user_status,
        "user_note": opp.user_note,
        "active": opp.active,
    }


@app.get("/api/v1/calendar.ics")
def download_calendar_ics(
    scope: Literal["tracked", "all"] = "tracked",
    include_notes: bool = False,
    opportunity_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),  # noqa: B008
) -> Response:
    content, count = build_opportunities_ics(db, scope=scope, opportunity_id=opportunity_id, include_notes=include_notes)
    fname = (
        f"opportunity-{opportunity_id}-deadline.ics"
        if opportunity_id is not None
        else "opportunity-radar-deadlines.ics"
    )
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Exported-Events": str(count),
        },
    )


@app.post("/api/v1/sync/check-auto")
def check_auto_sync(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    """Lightweight idempotent catch-up sync when the app opens after auto_sync_hours."""
    profile = get_profile(db)
    from ..scheduler import paused
    if paused():
        return {"ran": False, "reason": "paused"}
    hours = int(profile.get("auto_sync_hours", 24))
    if hours <= 0:
        return {"ran": False, "reason": "auto_sync_disabled"}
    last_run = db.execute(select(SyncRun).order_by(SyncRun.id.desc()).limit(1)).scalar_one_or_none()
    now = datetime.now(UTC)
    if last_run and last_run.started_at and last_run.status != "failed":
        ts = last_run.started_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        age_hours = (now - ts).total_seconds() / 3600.0
        if age_hours < hours:
            return {"ran": False, "reason": "fresh", "age_hours": round(age_hours, 1)}
    try:
        summary = run_sync(db)
    except SyncInProgressError:
        return {"ran": False, "reason": "busy"}
    llm_cfg = get_llm_raw(db)
    enriched = 0
    if llm_cfg["has_api_key"] and llm_cfg.get("auto_enrich_on_sync", True):
        enriched = int(enrich_opportunities(db).get("enriched") or 0)
    return {
        "ran": True,
        "fetched": summary.fetched,
        "inserted": summary.inserted,
        "updated": summary.updated,
        "enriched": enriched,
    }


@app.get("/api/v1/sources")
def list_sources(db: Session = Depends(get_db)) -> list[dict[str, Any]]:  # noqa: B008
    opps = db.execute(
        select(
            Opportunity.source_id,
            Opportunity.fit_label,
            Opportunity.red_flags,
            Opportunity.user_status,
        ).where(Opportunity.active.is_(True), Opportunity.user_status != "hidden")
    ).all()
    stats: dict[int, dict[str, int]] = {}
    for sid, fit_label, red_flags, _ust in opps:
        st = stats.setdefault(int(sid), {"total": 0, "valid": 0, "high": 0, "flags": 0, "irrelevant": 0})
        st["total"] += 1
        if fit_label == "irrelevant":
            st["irrelevant"] += 1
        else:
            st["valid"] += 1
            if fit_label == "high":
                st["high"] += 1
            if isinstance(red_flags, list) and len(red_flags) > 0:
                st["flags"] += 1

    rows = db.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
    out: list[dict[str, Any]] = []
    for src in rows:
        st = stats.get(src.id, {"total": 0, "valid": 0, "high": 0, "flags": 0, "irrelevant": 0})
        d = _source_dict(src, st["valid"])
        if src.last_error:
            health, note = "error", "上次同步出错，请检查网址或网络"
        elif src.source_type == "manual_clip":
            health, note = "good", f"手动剪藏 {st['valid']} 条"
        elif st["total"] == 0:
            health, note = "empty", "暂未抓到有效机会，可点同步测试"
        elif st["high"] >= 2 or (st["high"] > 0 and st["irrelevant"] == 0):
            health, note = "excellent", f"高匹配 {st['high']} 条，信噪比优秀"
        elif st["total"] >= 6 and (st["irrelevant"] >= st["total"] * 0.5 or (st["high"] == 0 and st["flags"] >= max(1, st["valid"]) * 0.75)):
            health, note = "noisy", "低相关或红旗占比较高，建议收窄关键词或暂停"
        else:
            health, note = "good", f"运行稳定，有效 {st['valid']} 条"
        d["high_fit_count"] = st["high"]
        d["red_flag_count"] = st["flags"]
        d["signal_health"] = health
        d["health_note"] = note
        out.append(d)
    return out


@app.post("/api/v1/sources")
def create_source(payload: SourceCreate, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    existing = db.execute(select(Source).where(Source.slug == payload.slug)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Source already exists: {payload.slug}")
    src = Source(
        slug=payload.slug,
        name=payload.name,
        platform=payload.platform.strip() or payload.name.strip(),
        source_type=payload.source_type,
        url=payload.url,
        topic_tags=[t.strip().lower() for t in payload.topic_tags if t.strip()],
        config=payload.config,
        lifecycle_status=payload.lifecycle_status,
        enabled=payload.lifecycle_status in {"ACTIVE", "PROBATION"},
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    return _source_dict(src, 0)


@app.patch("/api/v1/sources/{slug}")
def update_source(slug: str, payload: SourceUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    src = db.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail=f"Source not found: {slug}")
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="name 不能为空")
        src.name = name
    if payload.platform is not None:
        src.platform = payload.platform.strip() or src.name
    if payload.url is not None:
        try:
            src.url = validate_url_syntax_and_host(payload.url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.config is not None:
        src.config = payload.config
    if payload.enabled is not None:
        src.enabled = payload.enabled
        if payload.lifecycle_status is None:
            if not payload.enabled and src.lifecycle_status in {"ACTIVE", "PROBATION"}:
                src.lifecycle_status = "PAUSED"
            elif payload.enabled and src.lifecycle_status not in {"ACTIVE", "PROBATION"}:
                src.lifecycle_status = "ACTIVE"
    if payload.lifecycle_status is not None:
        src.lifecycle_status = payload.lifecycle_status
        src.enabled = payload.lifecycle_status in {"ACTIVE", "PROBATION"}
    db.commit()
    db.refresh(src)
    count = int(
        db.scalar(
            select(func.count(Opportunity.id)).where(
                Opportunity.source_id == src.id,
                Opportunity.active.is_(True),
                Opportunity.user_status != "hidden",
                Opportunity.fit_label != "irrelevant",
            )
        )
        or 0
    )
    return _source_dict(src, count)


@app.delete("/api/v1/sources/{slug}")
def delete_source(slug: str, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    src = db.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail=f"Source not found: {slug}")
    try:
        backup_before_removing_sources(db, [src])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.delete(src)
    db.commit()
    return {"deleted": slug}


@app.post("/api/v1/sources/bulk")
def bulk_sources(payload: BulkSourcesRequest, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    rows = db.execute(select(Source)).scalars().all()
    wanted_tracks = {t.strip().lower() for t in payload.tracks if t.strip()}
    wanted_slugs = {s.strip() for s in payload.slugs if s.strip()}
    targets: list[Source] = []
    for src in rows:
        if wanted_slugs and src.slug not in wanted_slugs:
            continue
        if wanted_tracks and not (set(source_tracks_for(src)) & wanted_tracks):
            continue
        targets.append(src)
    if not targets:
        return {
            "ok": True,
            "action": payload.action,
            "affected": 0,
            "deleted": [],
            "backup": None,
            "message": "没有匹配的信源",
        }
    if payload.action == "pause":
        affected = 0
        for src in targets:
            if src.lifecycle_status == "ARCHIVED":
                continue
            if src.lifecycle_status != "PAUSED" or src.enabled:
                src.lifecycle_status = "PAUSED"
                src.enabled = False
                affected += 1
        db.commit()
        return {
            "ok": True,
            "action": "pause",
            "affected": affected,
            "deleted": [],
            "backup": None,
            "message": f"已停用 {affected} 个信源",
        }
    if payload.action == "enable":
        affected = 0
        for src in targets:
            if src.lifecycle_status == "PAUSED":
                src.lifecycle_status = "ACTIVE"
                src.enabled = True
                affected += 1
        db.commit()
        return {
            "ok": True,
            "action": "enable",
            "affected": affected,
            "deleted": [],
            "backup": None,
            "message": f"已重新启用 {affected} 个已暂停信源",
        }
    backup = create_db_backup("pre-bulk-uninstall", db=db)
    if not backup.get("ok") or not backup.get("filename"):
        raise HTTPException(status_code=422, detail="备份失败，未执行批量卸载。请检查数据目录权限与剩余空间。")
    deleted = [src.slug for src in targets]
    for src in targets:
        db.delete(src)
    db.commit()
    return {
        "ok": True,
        "action": "uninstall",
        "affected": len(deleted),
        "deleted": deleted,
        "backup": backup.get("filename"),
        "message": f"已卸载 {len(deleted)} 个信源（卸载前已自动备份）",
    }


@app.post("/api/v1/sources/probe")
def probe(payload: ProbeRequest) -> dict[str, Any]:
    return probe_source_url(payload.url, prefer_mode=payload.prefer_mode).to_dict()


@app.post("/api/v1/sources/discover")
def discover_sources_api(
    payload: DiscoverRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return discover_sources(db, goal=payload.goal, region_mode=payload.region_mode)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            message = "模型服务拒绝访问，请检查密钥和模型权限。"
        elif status == 429:
            message = "模型调用受限，请检查额度或稍后再试。"
        else:
            message = f"模型服务返回 HTTP {status}，请检查服务地址和模型名称。"
        raise HTTPException(status_code=502, detail=message) from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="无法连接模型服务，请检查网络或确认本地模型已启动，再试一次。") from exc
    except (ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
        raise HTTPException(status_code=422, detail="未能解析模型返回的信源，请检查模型配置和搜索方向。") from exc


@app.post("/api/v1/sources/batch")
def create_sources_batch_api(
    payload: BatchSourcesRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    created = updated = 0
    for item in payload.items:
        slug = re.sub(r"[^a-z0-9_-]+", "-", item.slug.strip().lower()).strip("-")[:120]
        if not slug:
            continue
        existing = db.execute(select(Source).where(Source.slug == slug)).scalar_one_or_none()
        if existing is None:
            db.add(
                Source(
                    slug=slug,
                    name=item.name.strip(),
                    platform=item.platform.strip() or item.name.strip(),
                    source_type=item.source_type,
                    url=item.url.strip(),
                    topic_tags=[t.strip().lower() for t in item.topic_tags if t.strip()],
                    config=item.config,
                    lifecycle_status="ACTIVE",
                    enabled=True,
                )
            )
            created += 1
        else:
            existing.name = item.name.strip()
            existing.platform = item.platform.strip() or item.name.strip()
            existing.source_type = item.source_type
            existing.url = item.url.strip()
            existing.config = item.config
            existing.lifecycle_status = "ACTIVE"
            existing.enabled = True
            updated += 1
    db.commit()
    return {"created": created, "updated": updated, "total": created + updated}


@app.post("/api/v1/opportunities/clip")
def clip_opportunity_api(
    payload: ClipRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return clip_opportunity(
            db,
            url=payload.url,
            raw_text=payload.raw_text,
            category_hint=payload.category_hint,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/recipe/export")
def export_recipe_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return {"yaml": export_recipe_yaml(db)}


@app.post("/api/v1/recipe/import")
def import_recipe_api(
    payload: RecipeImportRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return import_recipe_yaml(
            db,
            payload.yaml_text,
            apply_profile=payload.apply_profile,
            replace_sources=payload.replace_sources,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/sources/{slug}/sync")
def sync_source(slug: str, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    try:
        summary = run_sync(db, source_slug=slug)
    except SyncInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return asdict(summary.results[0])


@app.post("/api/v1/sync")
def sync_all(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    try:
        summary = run_sync(db)
    except SyncInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "fetched": summary.fetched,
        "inserted": summary.inserted,
        "updated": summary.updated,
        "deduped": summary.deduped,
        "failed": summary.failed,
        "results": [asdict(r) for r in summary.results],
    }


@app.get("/api/v1/starter-bundles")
def starter_bundles_api(db: Session = Depends(get_db)) -> list[dict[str, Any]]:  # noqa: B008
    return list_starter_bundles(session=db)


@app.get("/api/v1/starter-bundles/matrix")
def starter_bundles_matrix_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    matrix = get_bundle_matrix(session=db)
    matrix.update(build_bundle_workspace(db))
    return matrix


@app.post("/api/v1/starter-bundles/apply-selection")
def apply_bundle_selection_api(
    payload: ApplySelectionRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return apply_bundle_selection(
            db,
            source_slugs=payload.source_slugs,
            regions=payload.regions,
            topics=payload.topics,
            apply_profile=payload.apply_profile,
            replace_existing=payload.replace_existing,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/starter-bundles/regions")
def create_bundle_region_api(
    payload: BundleRegionCreateRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return create_bundle_region(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/v1/starter-bundles/regions/{region_id}")
def update_bundle_region_api(
    region_id: str,
    payload: BundleRegionUpdateRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    try:
        return update_bundle_region(db, region_id, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/v1/starter-bundles/regions/{region_id}")
def delete_bundle_region_api(
    region_id: str, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return delete_bundle_region(db, region_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/starter-bundles/customizations/reset")
def reset_bundle_customizations_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return reset_bundle_customizations(db)


@app.post("/api/v1/starter-bundles/compose")
def compose_starter_bundle_api(
    payload: ComposeBundleRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return compose_starter_bundle(
            db,
            regions=payload.regions,
            tracks=payload.tracks,
            selected_slugs=payload.selected_slugs,
            include_global_hubs=payload.include_global_hubs,
            apply_profile=payload.apply_profile,
            replace_existing=payload.replace_existing,
            dry_run=payload.dry_run,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/starter-bundles/{bundle_id}/apply")
def apply_starter_bundle_api(
    bundle_id: str,
    payload: ApplyBundleRequest | None = None,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    req = payload or ApplyBundleRequest()
    try:
        return apply_starter_bundle(
            db,
            bundle_id,
            tracks=req.tracks,
            include_global_hubs=req.include_global_hubs,
            apply_profile=req.apply_profile,
            replace_existing=req.replace_existing,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/source-packs")
def source_packs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:  # noqa: B008
    return list_source_packs(session=db)


@app.post("/api/v1/source-packs")
def create_pack_api(
    payload: CreatePackRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    initial_sources: list[dict[str, Any]] = []
    if payload.include_active_sources:
        rows = (
            db.execute(
                select(Source).where(
                    Source.enabled.is_(True),
                    Source.source_type != "manual_clip",
                )
            )
            .scalars()
            .all()
        )
        initial_sources = [
            {
                "slug": s.slug,
                "name": s.name,
                "platform": s.platform or s.name,
                "source_type": s.source_type,
                "url": s.url,
                "topic_tags": list(s.topic_tags or []),
                "config": dict(s.config or {}),
            }
            for s in rows
        ]
    try:
        return create_custom_source_pack(
            name=payload.name,
            title=payload.title,
            description=payload.description,
            sources=initial_sources,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/source-packs/{pack_name}/apply")
def apply_pack(
    pack_name: str, payload: ApplyPackRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, int]:
    try:
        return apply_source_pack(db, pack_name, lifecycle_status=payload.lifecycle_status)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/source-packs/{pack_name}/uninstall")
def uninstall_pack_api(
    pack_name: str, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    return uninstall_source_pack(db, pack_name)


@app.delete("/api/v1/source-packs/{pack_name}")
def delete_pack_api(
    pack_name: str, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return delete_custom_source_pack(db, pack_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/source-packs/{pack_name}/sources")
def add_pack_source_api(
    pack_name: str, payload: PackSourceAddRequest, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return add_source_to_pack(pack_name, payload.model_dump(), session=db)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/v1/source-packs/{pack_name}/sources/{slug}")
def remove_pack_source_api(
    pack_name: str, slug: str, db: Session = Depends(get_db)  # noqa: B008
) -> dict[str, Any]:
    try:
        return remove_source_from_pack(pack_name, slug, session=db)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/sync-runs")
def sync_runs(
    limit: int = Query(default=10, ge=1, le=50), db: Session = Depends(get_db)  # noqa: B008
) -> list[dict[str, Any]]:
    rows = db.execute(select(SyncRun).order_by(SyncRun.id.desc()).limit(limit)).scalars().all()
    return [
        {
            "id": r.id,
            "status": r.status,
            "fetched": r.fetched,
            "inserted": r.inserted,
            "updated": r.updated,
            "failed_sources": r.failed_sources,
            "errors": r.errors,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in rows
    ]




class MobileSettingsUpdateRequest(BaseModel):
    remote_mode: Literal["readonly", "pin_required", "local_only"] | None = None
    pin: str | None = Field(default=None, max_length=64)
    clear_pin: bool = False
    allow_remote_admin: bool | None = None
    auto_export_snapshot: bool | None = None
    snapshot_include_status: bool | None = None
    custom_public_url: str | None = Field(default=None, max_length=512)


class MobileUnlockRequest(BaseModel):
    pin: str = Field(default="", max_length=64)
    ticket: str = Field(default="", max_length=256)


@app.get("/api/v1/mobile/session")
def mobile_session_api(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    local = is_local_console_request(request)
    authed = is_mobile_authenticated(request, db)
    pub = get_mobile_settings_public(db)
    prof = get_profile(db)
    return {
        "is_remote": not local,
        "authenticated": authed,
        "remote_mode": pub["remote_mode"],
        "has_pin": pub["has_pin"],
        "allow_remote_admin": pub["allow_remote_admin"],
        "radar_name": prof.get("radar_name") or "机会雷达",
    }


@app.post("/api/v1/mobile/unlock")
def mobile_unlock_api(
    payload: MobileUnlockRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    ok, msg = verify_pin_or_ticket(
        db,
        client_key=client_rate_key(request),
        pin=payload.pin,
        ticket=payload.ticket,
    )
    if not ok:
        status_code = 429 if "次数过多" in msg else 401
        raise HTTPException(status_code=status_code, detail=msg)
    cookie_val = issue_mobile_session_cookie(db)
    is_https = (request.url.scheme == "https") or (request.headers.get("x-forwarded-proto") == "https")
    response.set_cookie(
        key=MOBILE_COOKIE_NAME,
        value=cookie_val,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )
    return {"ok": True, "message": msg, "authenticated": True}


@app.post("/api/v1/mobile/logout")
def mobile_logout_api(response: Response) -> dict[str, Any]:
    response.delete_cookie(key=MOBILE_COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/v1/mobile/network")
def mobile_network_api(
    request: Request,
    pair: bool = False,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    port = request.url.port or 8010
    return get_mobile_network_bundle(db, port=port, issue_ticket=pair)


@app.put("/api/v1/mobile/settings")
def update_mobile_settings_api(
    payload: MobileSettingsUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    try:
        update_mobile_settings(db, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    port = request.url.port or 8010
    return get_mobile_network_bundle(db, port=port, issue_ticket=False)


@app.get("/api/v1/mobile/snapshot.json")
def mobile_snapshot_json_api(
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    return build_sanitized_mobile_snapshot(db, limit=limit)


@app.get("/api/v1/mobile/reader.html", response_class=HTMLResponse)
def mobile_reader_html_api(
    download: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),  # noqa: B008
) -> HTMLResponse:
    snap = build_sanitized_mobile_snapshot(db, limit=limit)
    html_doc = render_standalone_mobile_html(snap)
    headers: dict[str, str] = {}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="opportunity-radar-mobile.html"'
    return HTMLResponse(content=html_doc, headers=headers)


@app.post("/api/v1/mobile/export-site")
def mobile_export_site_api(db: Session = Depends(get_db)) -> dict[str, Any]:  # noqa: B008
    return export_mobile_static_site(db)


_FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


@app.get("/", include_in_schema=False)
def index():
    target = _FRONTEND_DIST / "index.html"
    if target.exists():
        return FileResponse(target)
    return {"name": "opportunity-radar", "docs": "/docs", "api": "/api/v1/opportunities"}


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    target = _FRONTEND_DIST / "favicon.svg"
    if not target.is_file():
        target = PROJECT_ROOT / "frontend" / "public" / "favicon.svg"
    if target.exists():
        return FileResponse(target)
    raise HTTPException(status_code=404, detail="favicon not built")


if (_FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="assets")


@app.get("/manifest.webmanifest", include_in_schema=False)
def pwa_manifest():
    target = _FRONTEND_DIST / "manifest.webmanifest"
    if not target.is_file():
        target = PROJECT_ROOT / "frontend" / "public" / "manifest.webmanifest"
    if target.exists():
        return FileResponse(target, media_type="application/manifest+json")
    raise HTTPException(status_code=404, detail="manifest not built")


@app.get("/apple-touch-icon.png", include_in_schema=False)
def pwa_apple_icon():
    target = _FRONTEND_DIST / "apple-touch-icon.png"
    if not target.is_file():
        target = PROJECT_ROOT / "frontend" / "public" / "apple-touch-icon.png"
    if target.exists():
        return FileResponse(target, media_type="image/png")
    raise HTTPException(status_code=404, detail="icon not built")


@app.get("/icon-192.png", include_in_schema=False)
def pwa_icon_192():
    target = _FRONTEND_DIST / "icon-192.png"
    if not target.is_file():
        target = PROJECT_ROOT / "frontend" / "public" / "icon-192.png"
    if target.exists():
        return FileResponse(target, media_type="image/png")
    raise HTTPException(status_code=404, detail="icon not built")


@app.get("/icon-512.png", include_in_schema=False)
def pwa_icon_512():
    target = _FRONTEND_DIST / "icon-512.png"
    if not target.is_file():
        target = PROJECT_ROOT / "frontend" / "public" / "icon-512.png"
    if target.exists():
        return FileResponse(target, media_type="image/png")
    raise HTTPException(status_code=404, detail="icon not built")
