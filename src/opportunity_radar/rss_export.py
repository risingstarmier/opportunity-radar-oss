from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .advisor import compute_profile_match
from .daily_report import list_daily_reports
from .heat import compute_opportunity_heat
from .memory import get_memory
from .models import Opportunity, Source
from .normalization import matches_region_policy
from .settings import get_profile


def _rfc822(dt: datetime | str | None) -> str:
    if isinstance(dt, str) and dt:
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            dt = None
    if dt is None:
        dt = datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return format_datetime(dt)


def build_opportunities_rss(
    db: Session,
    *,
    base_url: str = "http://127.0.0.1:8010",
    category: str | None = None,
    subfield: str | None = None,
    min_match: int = 0,
    hot_only: bool = False,
    limit: int = 40,
) -> str:
    """Publish curated, AI-translated, deduplicated opportunities as a standard RSS 2.0 feed."""
    profile = get_profile(db)
    memory = get_memory(db)
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    stmt = (
        select(Opportunity)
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
    if subfield:
        stmt = stmt.where(Opportunity.subfield == subfield)

    rows = db.execute(stmt).scalars().all()
    scored: list[tuple[Opportunity, int, int, str]] = []
    for opp in rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''}"
        if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
            continue
        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _, _ = compute_opportunity_heat(opp, match_score=ms)
        if ms < min_match:
            continue
        if hot_only and ht != "L3_hot":
            continue
        scored.append((opp, ms, hs, ht))

    scored.sort(key=lambda x: (x[1], x[2], x[0].id), reverse=True)

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    radar_name = profile.get("radar_name") or "Opportunity Radar"
    ET.SubElement(channel, "title").text = f"{radar_name} · 精选机会订阅流"
    ET.SubElement(channel, "link").text = base_url.rstrip("/")
    ET.SubElement(channel, "description").text = (
        "由本地 Opportunity Radar 清洗、去重、arXiv 方向分类与 AI 提炼的高信噪比机会流"
        + (f"（筛选：{category or ''} {subfield or ''}）" if (category or subfield) else "")
    )
    ET.SubElement(channel, "language").text = "zh-cn"
    ET.SubElement(channel, "lastBuildDate").text = _rfc822(datetime.now(UTC))

    for opp, ms, hs, ht in scored[: max(1, min(100, limit))]:
        item = ET.SubElement(channel, "item")
        hot_tag = "🔥 " if ht == "L3_hot" else ""
        title_txt = f"{hot_tag}[匹配 {ms}%] {opp.zh_title or opp.title}"
        link = opp.apply_url or opp.url
        ET.SubElement(item, "title").text = title_txt
        ET.SubElement(item, "link").text = link
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = f"opportunity-radar-opp-{opp.id}"
        ET.SubElement(item, "pubDate").text = _rfc822(opp.published_at or opp.first_seen_at)
        if opp.subfield_label:
            ET.SubElement(item, "category").text = f"{opp.subfield} {opp.subfield_label}".strip()
        desc_parts = [
            f"机构：{opp.institution or '官方机构'} | 地区：{opp.location or '待确认'}",
            f"资助：{opp.funding or '详见官网'} | 截止：{opp.deadline or '见官网'}",
            f"研究方向：{opp.subfield_label or '综合'} | 适用门槛：{opp.eligibility or '见官网'}",
        ]
        if opp.zh_oneliner:
            desc_parts.append(f"摘要：{opp.zh_oneliner}")
        if opp.red_flags:
            desc_parts.append(f"注意事项：{'、'.join(opp.red_flags)}")
        if opp.evidence_quote:
            desc_parts.append(f"原文证据：“{opp.evidence_quote}”")
        ET.SubElement(item, "description").text = "\n".join(desc_parts)

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


def build_daily_reports_rss(db: Session, *, base_url: str = "http://127.0.0.1:8010") -> str:
    """Publish generated AI Daily Intelligence Reports & Source Audits as an RSS 2.0 feed."""
    profile = get_profile(db)
    reports = list_daily_reports(db)

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    radar_name = profile.get("radar_name") or "Opportunity Radar"
    ET.SubElement(channel, "title").text = f"{radar_name} · 每日简报"
    ET.SubElement(channel, "link").text = base_url.rstrip("/")
    ET.SubElement(channel, "description").text = "每日自动生成的机会精选、紧迫截止提醒、信源健康评估与新源推荐"
    ET.SubElement(channel, "language").text = "zh-cn"
    ET.SubElement(channel, "lastBuildDate").text = _rfc822(datetime.now(UTC))

    for rep in reports[:14]:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = str(rep.get("headline") or "机会雷达日报")
        ET.SubElement(item, "link").text = f"{base_url.rstrip('/')}/#daily-{rep.get('date', '')}"
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = f"opportunity-radar-{rep.get('id', '')}"
        ET.SubElement(item, "pubDate").text = _rfc822(rep.get("generated_at"))
        ET.SubElement(item, "description").text = str(rep.get("markdown") or rep.get("summary") or "")

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


def build_integrations_info(*, base_url: str = "http://127.0.0.1:8010", project_root: str = "") -> dict[str, Any]:
    """Return ready-to-copy MCP JSON, RSS URLs, Agent Skill paths, REST docs & AI 1-click deploy prompt."""
    clean_base = base_url.rstrip("/")
    mcp_config = {
        "mcpServers": {
            "opportunity-radar": {
                "command": "uv",
                "args": ["--directory", project_root or "/path/to/opportunity-radar", "run", "opp-radar", "mcp"],
            }
        }
    }
    ai_deploy_prompt = (
        "请阅读 https://github.com/risingstarmier/opportunity-radar-oss 中的 INSTALL_FOR_AI.md 与 skills/opportunity-radar/SKILL.md，"
        "检查已有安装，按说明启动本地服务并核验首页。"
    )
    return {
        "base_url": clean_base,
        "rss": {
            "opportunities_url": f"{clean_base}/feed.xml",
            "opportunities_filtered_example": f"{clean_base}/feed.xml?min_match=80&limit=30",
            "daily_reports_url": f"{clean_base}/reports/daily.xml",
            "calendar_ics_url": f"{clean_base}/api/v1/calendar.ics",
        },
        "rest_api": {
            "openapi_docs_url": f"{clean_base}/docs",
            "briefing_url": f"{clean_base}/api/v1/briefing",
            "daily_report_url": f"{clean_base}/api/v1/reports/daily",
            "health_url": f"{clean_base}/api/v1/system/health",
        },
        "mcp": {
            "command": f"uv --directory {project_root or '.'} run opp-radar mcp",
            "config_json": mcp_config,
            "tools": [
                "search_opportunities",
                "get_opportunity_detail",
                "get_daily_report",
                "list_sources",
                "discover_sources",
                "clip_opportunity",
                "sync_and_refresh",
                "get_system_health",
                "send_push_digest",
            ],
        },
        "agent_skill": {
            "skill_path": "skills/opportunity-radar/SKILL.md",
            "ai_install_guide": "INSTALL_FOR_AI.md",
            "ai_deploy_prompt": ai_deploy_prompt,
        },
        "cli_examples": [
            "uv run opp-radar bundles",
            "uv run opp-radar setup --bundle overseas-astro-physics --sync",
            "uv run opp-radar setup --bundle global-china-ai-cs --sync",
            "uv run opp-radar search cosmology --subfield astro-ph.CO --limit 10",
            "uv run opp-radar daily-report --generate --push",
            "uv run opp-radar doctor --repair",
            "uv run opp-radar export-mobile --out ./mobile-site",
            "uv run opp-radar mobile --mode readonly",
            "uv run opp-radar mcp",
        ],
    }
