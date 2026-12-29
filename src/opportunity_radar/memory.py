from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AppSetting, Opportunity, Source
from .quality import deadline_days as _days_until

_STOP_WORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "this", "that", "your", "our", "are", "was",
        "position", "positions", "opportunity", "program", "programme", "research", "fellowship",
        "university", "institute", "center", "centre", "department", "school", "college",
        "2025", "2026", "2027", "2028", "见官网", "待确认", "详见官网", "官方机构", "海外", "全球",
    }
)
_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#-]{2,18}|[\u4e00-\u9fff]{2,6}")

DEFAULT_MEMORY: dict[str, Any] = {
    "liked_keywords": [],
    "disliked_keywords": [],
    "preferred_regions": [],
    "preferred_platforms": [],
    "assistant_notes": [],
    "tracked_count": 0,
    "hidden_count": 0,
    "expired_count": 0,
    "updated_at": "",
}


def _extract_tokens(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN_RE.findall(text or ""):
        low = m.lower().strip()
        if low in _STOP_WORDS or len(low) < 2:
            continue
        out.append(m)
    return out


def get_memory(db: Session) -> dict[str, Any]:
    row = db.get(AppSetting, "memory")
    stored = dict(row.value) if (row is not None and isinstance(row.value, dict)) else {}
    merged = {**DEFAULT_MEMORY, **stored}
    for key in ("liked_keywords", "disliked_keywords", "preferred_regions", "preferred_platforms", "assistant_notes"):
        if not isinstance(merged.get(key), list):
            merged[key] = []
    return merged


def _save_memory(db: Session, mem: dict[str, Any]) -> dict[str, Any]:
    mem["updated_at"] = datetime.now(UTC).isoformat()
    row = db.get(AppSetting, "memory")
    if row is None:
        db.add(AppSetting(key="memory", value=dict(mem), updated_at=datetime.now(UTC)))
    else:
        row.value = dict(mem)
        row.updated_at = datetime.now(UTC)
    db.commit()
    return dict(mem)


def rebuild_preference_memory(db: Session) -> dict[str, Any]:
    """0-Token behavior memory engine: learns positive/negative signals from bookmarks, hidden & notes."""
    current = get_memory(db)
    rows = db.execute(select(Opportunity)).scalars().all()

    pos_tokens: Counter[str] = Counter()
    neg_tokens: Counter[str] = Counter()
    pos_regions: Counter[str] = Counter()
    pos_platforms: Counter[str] = Counter()
    tracked_count = 0
    hidden_count = 0
    expired_count = 0

    for opp in rows:
        ust = opp.user_status or "new"
        if opp.active and ust not in {"hidden", "saved", "preparing", "applied"}:
            days = _days_until(opp.deadline)
            if days is not None and days < -7:
                expired_count += 1

        if ust in {"saved", "preparing", "applied"}:
            tracked_count += 1
            blob = f"{opp.zh_title} {opp.title} {opp.funding} {' '.join(opp.tags or [])}"
            for tok in set(_extract_tokens(blob)):
                pos_tokens[tok] += 1
            if opp.location and opp.location not in {"待确认", "海外", "全球"}:
                loc_head = re.split(r"[·,/，]", opp.location)[0].strip()
                if loc_head:
                    pos_regions[loc_head] += 1
            if opp.platform:
                pos_platforms[opp.platform] += 1
        elif ust == "hidden":
            hidden_count += 1
            for flag in opp.red_flags or []:
                if flag.strip():
                    neg_tokens[flag.strip()] += 2
            blob = f"{opp.zh_title} {opp.title} {' '.join(opp.stage_tags or [])}"
            for tok in set(_extract_tokens(blob)):
                neg_tokens[tok] += 1

    liked = [k for k, c in pos_tokens.most_common(12) if c >= 1 and neg_tokens.get(k, 0) < c][:8]
    disliked = [k for k, c in neg_tokens.most_common(12) if c >= 2 and pos_tokens.get(k, 0) == 0][:8]
    pref_regions = [r for r, _ in pos_regions.most_common(5)]
    pref_platforms = [p for p, _ in pos_platforms.most_common(5)]

    updated = {
        **current,
        "liked_keywords": liked,
        "disliked_keywords": disliked,
        "preferred_regions": pref_regions,
        "preferred_platforms": pref_platforms,
        "tracked_count": tracked_count,
        "hidden_count": hidden_count,
        "expired_count": expired_count,
    }
    return _save_memory(db, updated)


def update_memory(db: Session, patch: dict[str, Any]) -> dict[str, Any]:
    mem = get_memory(db)
    if patch.get("reset"):
        mem = dict(DEFAULT_MEMORY)
        return _save_memory(db, mem)
    if "assistant_notes" in patch and isinstance(patch["assistant_notes"], list):
        mem["assistant_notes"] = [
            str(x).strip()[:160] for x in patch["assistant_notes"] if str(x).strip()
        ][:20]
    if "add_note" in patch and str(patch["add_note"] or "").strip():
        note = str(patch["add_note"]).strip()[:160]
        notes = list(mem.get("assistant_notes") or [])
        if note not in notes:
            notes.insert(0, note)
        mem["assistant_notes"] = notes[:20]
    if "liked_keywords" in patch and isinstance(patch["liked_keywords"], list):
        mem["liked_keywords"] = [str(x).strip()[:32] for x in patch["liked_keywords"] if str(x).strip()][:12]
    if "disliked_keywords" in patch and isinstance(patch["disliked_keywords"], list):
        mem["disliked_keywords"] = [str(x).strip()[:32] for x in patch["disliked_keywords"] if str(x).strip()][:12]
    return _save_memory(db, mem)


def archive_expired_opportunities(db: Session, *, grace_days: int = 7) -> dict[str, Any]:
    """Forgetting mechanism: archive untracked opportunities past deadline by > grace_days."""
    rows = (
        db.execute(
            select(Opportunity)
            .join(Source, Source.id == Opportunity.source_id)
            .where(
                Opportunity.active.is_(True),
                Opportunity.user_status == "new",
                Opportunity.deadline.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    archived = 0
    for opp in rows:
        days = _days_until(opp.deadline)
        if days is not None and days < -grace_days:
            opp.active = False
            archived += 1
    if archived:
        db.commit()
    mem = rebuild_preference_memory(db)
    return {
        "ok": True,
        "archived": archived,
        "remaining_expired": mem["expired_count"],
        "message": f"已自动遗忘归档 {archived} 条已过截止日（>{grace_days} 天）的未收藏机会"
        if archived
        else "当前没有超期未处理的过期机会，雷达很清爽",
    }
