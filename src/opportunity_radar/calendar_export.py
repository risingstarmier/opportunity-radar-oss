from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Opportunity, Source
from .quality import deadline_days
from .settings import get_profile

_CTRL_RE = re.compile(r"[\r\n\x00-\x1f\x7f]+")


def _ics_escape(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
    )


def _ics_safe_uri(raw: str | None) -> str:
    first_part = re.split(r"[\r\n\s\x00-\x1f\x7f]", (raw or "").strip(), maxsplit=1)[0]
    if not first_part.startswith(("http://", "https://")):
        return ""
    return first_part


def build_opportunities_ics(
    db: Session,
    *,
    scope: str = "tracked",
    include_notes: bool = False,
    opportunity_id: int | None = None,
) -> tuple[str, int]:
    """Generate RFC 5545 .ics calendar for opportunities with valid YYYY-MM-DD deadlines."""
    profile = get_profile(db)
    stmt = (
        select(Opportunity)
        .join(Source, Source.id == Opportunity.source_id)
        .where(
            Source.slug != "demo-showcase",
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
            Opportunity.deadline.is_not(None),
        )
        .order_by(Opportunity.deadline.asc(), Opportunity.fit_score.desc())
    )
    if opportunity_id is not None:
        stmt = stmt.where(Opportunity.id == opportunity_id)
    elif scope == "tracked":
        stmt = stmt.where(Opportunity.user_status.in_(["saved", "preparing"]))

    rows = db.execute(stmt).scalars().all()
    now_stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    today = datetime.now().date()
    cal_name = _ics_escape(f"{profile['radar_name']} · 申请截止日历")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//OpportunityRadar//DeadlineCalendar//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{cal_name}",
    ]

    exported = 0
    for opp in rows:
        days = deadline_days(opp.deadline, today=today)
        if days is None or days < 0 or days >= (datetime.max.date() - today).days:
            continue
        dt_start = datetime.combine(today + timedelta(days=days), datetime.min.time(), tzinfo=UTC)
        dt_end = dt_start + timedelta(days=1)
        title = opp.zh_title or opp.title
        safe_url = _ics_safe_uri(opp.apply_url or opp.url)
        desc_parts = [
            f"机构：{opp.institution or opp.platform}",
            f"地区：{opp.location}",
            f"资助：{opp.funding}",
            f"说明：{opp.zh_oneliner or (opp.summary or '')[:160]}",
        ]
        if safe_url:
            desc_parts.append(f"官方申请：{safe_url}")
        if include_notes and opp.user_note:
            desc_parts.append(f"我的备忘：{opp.user_note}")
        desc = _ics_escape("\n".join(desc_parts))
        summary = _ics_escape(f"[截止] {title}")
        loc = _ics_escape(opp.location or "")
        uid = f"opp-{opp.id}@opportunity-radar.local"

        event_lines = [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now_stamp}",
            f"DTSTART;VALUE=DATE:{dt_start.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{dt_end.strftime('%Y%m%d')}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{desc}",
            f"LOCATION:{loc}",
        ]
        if safe_url:
            event_lines.append(f"URL:{safe_url}")
        event_lines.extend(
            [
                "BEGIN:VALARM",
                "TRIGGER:-P14D",
                "ACTION:DISPLAY",
                f"DESCRIPTION:距离截止还有 14 天：{summary}",
                "END:VALARM",
                "BEGIN:VALARM",
                "TRIGGER:-P3D",
                "ACTION:DISPLAY",
                f"DESCRIPTION:距离截止仅剩 3 天：{summary}",
                "END:VALARM",
                "END:VEVENT",
            ]
        )
        lines.extend(event_lines)
        exported += 1

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", exported
