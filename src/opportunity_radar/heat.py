from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from .advisor import _deadline_days, compute_profile_match
from .memory import get_memory
from .models import Opportunity, Source
from .normalization import infer_funding_tier
from .settings import get_profile


def compute_opportunity_heat(
    opp: Opportunity,
    *,
    match_score: int,
) -> tuple[int, str, int, list[str]]:
    """Compute true multi-signal heat score (0..100), tier (L1_cold/L2_warm/L3_hot) & transparent reasons."""
    reasons: list[str] = []
    also = list(opp.also_platforms or [])
    signal_count = max(1, 1 + len(also))
    tags = {str(t).lower() for t in (opp.tags or [])}

    score = 44.0

    # 1. Cross-source resonance (strongest multi-source heat signal)
    if signal_count >= 3:
        score += 30
        reasons.append(f"{signal_count} 个平台发布")
    elif signal_count == 2:
        score += 18
        reasons.append("2 个平台发布")

    # 2. PI / Lab semantic recruitment update or webpage delta
    if "page_updated" in tags and "pi_openings" in tags:
        score += 24
        reasons.append("课题组招募页有更新")
    elif "page_updated" in tags:
        score += 16
        reasons.append("官网有更新")
    elif "pi_openings" in tags:
        score += 14
        reasons.append("主页提到招募")

    # 3. Profile match + high funding synergy
    if match_score >= 88:
        score += 16
        reasons.append(f"匹配 {match_score} 分")
    elif match_score >= 78:
        score += 10
        reasons.append(f"匹配 {match_score} 分")
    elif match_score < 50:
        score -= 12

    ft = opp.funding_tier if opp.funding_tier and opp.funding_tier != "unknown" else infer_funding_tier(opp.funding)
    if ft == "full":
        score += 8
        reasons.append("全额资助")
    elif ft == "salary":
        score += 5

    # 4. Deadline urgency window
    days = _deadline_days(opp.deadline)
    if days is not None:
        if days < 0:
            score -= 26
            reasons.append("已过截止")
        elif days <= 14:
            score += 14
            reasons.append("今天截止" if days == 0 else f"还剩 {days} 天")
        elif days <= 30:
            score += 8
            reasons.append("30 天内截止")

    # 5. User explicit engagement boost
    if opp.user_status in {"saved", "preparing"}:
        score += 10
        reasons.append("你已重点关注")

    # 6. Red-flag cooling
    if opp.red_flags:
        score -= min(14, len(opp.red_flags) * 5)

    final_score = max(15, min(99, round(score)))
    if final_score >= 74 or signal_count >= 3:
        tier = "L3_hot"
    elif final_score >= 58 or signal_count >= 2:
        tier = "L2_warm"
    else:
        tier = "L1_cold"
    return final_score, tier, signal_count, reasons[:4]


def recompute_heat_tiers(
    db: Session,
    *,
    auto_deep_crawl_hot: bool = False,
    deep_crawl_limit: int = 4,
) -> dict[str, Any]:
    """Recompute heat scores & tiers across active opportunities; optionally escalate L3_hot to deep crawl."""
    profile = get_profile(db)
    memory = get_memory(db)
    rows = (
        db.execute(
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
        .scalars()
        .all()
    )

    counts = {"L3_hot": 0, "L2_warm": 0, "L1_cold": 0}
    hot_candidates: list[Opportunity] = []

    for opp in rows:
        ms, _ = compute_profile_match(opp, profile, memory=memory)
        h_score, h_tier, sig_cnt, h_reasons = compute_opportunity_heat(opp, match_score=ms)
        opp.heat_score = h_score
        opp.heat_tier = h_tier
        opp.signal_count = sig_cnt
        opp.heat_reasons = h_reasons
        counts[h_tier] += 1
        if h_tier == "L3_hot" and not (opp.detail_text and len(opp.detail_text) >= 80):
            hot_candidates.append(opp)

    db.commit()

    deep_crawled = 0
    if auto_deep_crawl_hot and hot_candidates:
        from .deep_crawl import deep_enrich_single_opportunity

        hot_candidates.sort(key=lambda o: (o.heat_score, float(o.fit_score or 0.0)), reverse=True)
        for opp in hot_candidates[: max(1, min(deep_crawl_limit, 6))]:
            try:
                res = deep_enrich_single_opportunity(db, opp.id, force=False)
                if res.get("detail_fetched"):
                    deep_crawled += 1
            except Exception as exc:  # noqa: BLE001
                logger.debug("hot deep crawl skip opp=%s: %s", opp.id, exc)
                continue

    return {
        "ok": True,
        "total": len(rows),
        "hot_count": counts["L3_hot"],
        "warm_count": counts["L2_warm"],
        "cold_count": counts["L1_cold"],
        "escalated_deep_crawled": deep_crawled,
        "message": (
            f"热度梯度重算完成：🔥 高热核信号 {counts['L3_hot']} 条、⚡ 升温共振 {counts['L2_warm']} 条、"
            f"常规 {counts['L1_cold']} 条"
            + (f"（已自动深抓高热详情 {deep_crawled} 条）" if deep_crawled else "")
        ),
    }
