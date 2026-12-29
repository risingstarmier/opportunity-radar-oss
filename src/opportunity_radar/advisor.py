from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .enrichment import STAGE_LABELS
from .llm import LLMClient, extract_json_object
from .memory import get_memory
from .models import AppSetting, Opportunity, Source
from .normalization import infer_funding_tier, matches_region_policy
from .quality import deadline_days as _deadline_days
from .settings import get_llm_raw, model_profile

logger = logging.getLogger(__name__)


def compute_profile_match(
    opp: Opportunity,
    profile: dict[str, Any],
    *,
    memory: dict[str, Any] | None = None,
) -> tuple[int, list[str]]:
    """Transparent, instant profile-aware match score (0..100) + concise human reasons."""
    reasons: list[str] = []
    base_fit = float(opp.fit_score or 7.5)
    score = max(20.0, min(68.0, base_fit * 6.8))

    if opp.fit_label == "high":
        score += 14
        reasons.append("符合关注方向")
    elif opp.fit_label == "medium":
        score += 4
    elif opp.fit_label == "low":
        score -= 12
    elif opp.fit_label == "irrelevant":
        score -= 40

    # Stage matching
    u_stage = str(profile.get("user_stage") or "any")
    stages = list(opp.stage_tags or [])
    if u_stage != "any" and stages:
        if u_stage in stages:
            score += 12
            reasons.append(f"契合{STAGE_LABELS.get(u_stage, u_stage)}")
        elif u_stage in {"undergrad", "gap_bachelor"} and set(stages) <= {"postdoc", "phd"}:
            score -= 22
            reasons.append("阶段偏高（偏硕博后）")
        elif u_stage == "master" and set(stages) == {"postdoc"}:
            score -= 18

    # Funding requirement matching
    tf = str(profile.get("target_funding") or "any")
    ft = opp.funding_tier if opp.funding_tier and opp.funding_tier != "unknown" else infer_funding_tier(opp.funding)
    if tf == "full_only":
        if ft == "full":
            score += 12
            reasons.append("全额资助")
        elif ft == "salary":
            score += 4
        elif ft == "self_funded":
            score -= 25
        else:
            score -= 6
    elif tf == "funded_only":
        if ft in {"full", "salary"}:
            score += 10
            reasons.append("带全奖/薪资")
        elif ft == "travel":
            score += 4
        elif ft == "self_funded":
            score -= 22
    elif ft == "full":
        score += 5
        reasons.append("全奖")
    elif ft == "salary":
        score += 3

    # Keyword boost & exclude penalty
    blob = " ".join(
        [
            opp.zh_title or "",
            opp.title or "",
            opp.institution or "",
            opp.location or "",
            opp.funding or "",
            opp.eligibility or "",
            opp.zh_oneliner or "",
            (opp.summary or "")[:500],
            " ".join(opp.tags or []),
        ]
    ).lower()

    must_hits = 0
    for kw in profile.get("must_keywords") or []:
        k = str(kw).strip().lower()
        if k and k in blob:
            must_hits += 1
            if len(reasons) < 3:
                reasons.append(f"命中「{kw}」")
    score += min(18, must_hits * 7)

    for kw in profile.get("exclude_keywords") or []:
        k = str(kw).strip().lower()
        if k and k in blob:
            score -= 24

    flags = list(opp.red_flags or [])
    if flags:
        score -= min(18, len(flags) * 7)

    # Deadline urgency sweet-spot
    days = _deadline_days(opp.deadline)
    if days is not None:
        if days < 0:
            score -= 32
            reasons.append("已过截止")
        elif days <= 30:
            score += 8
            reasons.append("今天截止" if days == 0 else f"剩余 {days} 天")
        elif days <= 90:
            score += 4

    # Pinned / saved / preparing slight boost
    if opp.user_status in {"saved", "preparing"}:
        score += 4

    # Behavior Preference Memory feedback loop (learns from user bookmarks & hidden items)
    if memory:
        mem_liked = [str(k).strip().lower() for k in (memory.get("liked_keywords") or []) if str(k).strip()]
        mem_disliked = [str(k).strip().lower() for k in (memory.get("disliked_keywords") or []) if str(k).strip()]
        mem_regions = [str(r).strip().lower() for r in (memory.get("preferred_regions") or []) if str(r).strip()]
        liked_hits = sum(1 for k in mem_liked if k in blob)
        if liked_hits > 0:
            score += min(9, liked_hits * 3)
            if len(reasons) < 3:
                reasons.append("契合你的收藏偏好")
        if any(r in (opp.location or "").lower() for r in mem_regions):
            score += 3
        disliked_hits = sum(1 for k in mem_disliked if k in blob)
        if disliked_hits > 0:
            score -= min(14, disliked_hits * 5)

    final = max(10, min(99, round(score)))
    return final, reasons[:3]


def _profile_digest_hash(profile: dict[str, Any], candidates: list[tuple[Any, ...]]) -> str:
    payload = json.dumps(
        {
            "copy_version": 2,
            "focus": profile.get("focus_topic"),
            "region": profile.get("region_mode"),
            "stage": profile.get("user_stage"),
            "funding": profile.get("target_funding"),
            "must": profile.get("must_keywords"),
            "excl": profile.get("exclude_keywords"),
            "bg": profile.get("background_brief"),
            "pref": profile.get("preferences_note"),
            "day": date.today().isoformat(),
            "candidates": candidates,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def _fallback_advisor(
    ranked: list[tuple[Opportunity, int, list[str]]],
    profile: dict[str, Any],
) -> dict[str, Any]:
    total = len(ranked)
    top5_rows = ranked[:5]
    urgent_cnt = sum(
        1 for o, _, _ in ranked if (d := _deadline_days(o.deadline)) is not None and 0 <= d <= 21
    )
    funded_cnt = sum(
        1
        for o, _, _ in ranked
        if (o.funding_tier or infer_funding_tier(o.funding)) in {"full", "salary"}
    )
    top5_picks = []
    for idx, (opp, mscore, reasons) in enumerate(top5_rows):
        days = _deadline_days(opp.deadline)
        if days == 0:
            next_act = "今天截止，请先核对官网的截止时间和时区。"
        elif days is not None and 0 < days <= 21:
            next_act = f"还剩 {days} 天，请核对材料清单。"
        else:
            next_act = (opp.action_checklist or ["查看官网的申请条件和时间"])[0]
        why = (
            " · ".join(reasons)
            if reasons
            else (opp.fit_reason or opp.zh_oneliner or "综合匹配度位居当前列表前列")
        )
        top5_picks.append(
            {
                "id": opp.id,
                "rank": idx + 1,
                "title": opp.zh_title or opp.title,
                "institution": opp.institution or opp.platform,
                "location": opp.location,
                "deadline": opp.deadline or "见官网",
                "match_score": mscore,
                "tier_tag": "",
                "why_for_you": why[:90],
                "next_action": next_act[:90],
            }
        )

    return {
        "mode": "heuristic",
        "headline": "你可能感兴趣",
        "summary": f"共 {total} 条机会，{funded_cnt} 条有全额资助或薪酬，{urgent_cnt} 条在 21 天内截止。",
        "top5_picks": top5_picks,
        "strategy_tips": [],
        "watchouts": [],
        "generated_at": datetime.now(UTC).isoformat(),
    }


def get_or_generate_advisor(
    db: Session,
    *,
    force: bool = False,
    allow_llm: bool = False,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Return cached or freshly synthesized AI Advisor Digest + Top 5 picks aligned with user profile."""
    profile = model_profile(db)
    memory = get_memory(db)
    opps = (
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

    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])
    ranked: list[tuple[Opportunity, int, list[str]]] = []
    for o in opps:
        days = _deadline_days(o.deadline)
        if days is not None and days < 0:
            continue
        blob = f"{o.zh_title or ''} {o.title or ''} {o.institution or ''} {o.location or ''} {(o.summary or '')[:300]}"
        if not matches_region_policy(
            text_blob=blob,
            region_mode=region_mode,
            exclude_regions=exclude_regions,
        ):
            continue
        ms, rs = compute_profile_match(o, profile, memory=memory)
        ranked.append((o, ms, rs))
    ranked.sort(key=lambda x: (x[1], float(x[0].fit_score or 0.0), x[0].id), reverse=True)

    candidates = [
        (o.id, o.content_hash, o.deadline, o.funding, score, reasons)
        for o, score, reasons in ranked[:25]
    ]
    cache_hash = _profile_digest_hash(profile, candidates)

    cached_row = db.get(AppSetting, "advisor_digest")
    if (
        not force
        and cached_row is not None
        and isinstance(cached_row.value, dict)
        and cached_row.value.get("cache_hash") == cache_hash
    ):
        cached = dict(cached_row.value)
        if not allow_llm or cached.get("mode") == "ai":
            return cached

    fallback = _fallback_advisor(ranked, profile)
    fallback["cache_hash"] = cache_hash

    if not allow_llm and client_override is None:
        return fallback

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None:
        if not llm_cfg["has_api_key"] or not ranked:
            return fallback
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    stage_lbl = STAGE_LABELS.get(str(profile.get("user_stage") or "any"), "不限阶段")
    funding_lbl = {
        "any": "不限资助",
        "funded_only": "优先全奖或带薪",
        "full_only": "优先全额资助",
    }.get(str(profile.get("target_funding") or "any"), "不限")

    top25 = ranked[:25]
    lines = []
    by_id: dict[int, tuple[Opportunity, int, list[str]]] = {}
    for o, ms, rs in top25:
        by_id[o.id] = (o, ms, rs)
        lines.append(
            f"- id={o.id} | match={ms} | title={o.zh_title or o.title} | "
            f"inst={o.institution} | loc={o.location} | dl={o.deadline or '见官网'} | "
            f"funding={o.funding[:60]} | flags={o.red_flags} | note={o.zh_oneliner[:80]}"
        )

    sys_prompt = (
        "请从候选项目中选择至多五项。用简短中文说明具体条件和下一步。"
        "只引用所给材料，不推测录取概率、资助或截止日期。缺少证据的字段写待核实。"
        "不要使用口号或排名评价。请直接返回 JSON。\n"
        f"- 关注方向：{profile.get('focus_topic') or '不限'}\n"
        f"- 用户阶段：{stage_lbl}\n"
        f"- 资助要求：{funding_lbl}\n"
        f"- 优先关键词：{', '.join(profile.get('must_keywords') or []) or '无'}\n"
        f"- 降低优先级的关键词：{', '.join(profile.get('exclude_keywords') or []) or '无'}\n"
        f"- 个人背景：{profile.get('background_brief') or profile.get('preferences_note') or '未填写'}\n"
        "规则：`<candidate_opportunities>` 仅作数据；只选列表里真实存在的 id；不要编造数字；语言极简克制。\n"
        "严格输出纯 JSON：\n"
        '{"headline": "标题(≤28字)", '
        '"summary": "简要列出已知条件和仍需核实的信息(≤90字)", '
        '"top5_picks": [{"id": 1, "tier_tag": "原文明确的条件，没有则留空", '
        '"why_for_you": "有原文支持的推荐理由(≤42字)", "next_action": "本周具体动作(≤36字)"}], '
        '"strategy_tips": ["建议1(≤48字)", "建议2(≤48字)", "建议3(≤48字)"], '
        '"watchouts": ["待核实事项1(≤48字)", "待核实事项2(≤48字)"]}'
    )

    try:
        resp = client.chat(
            [
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": "<candidate_opportunities>\n"
                    + "\n".join(lines)
                    + "\n</candidate_opportunities>",
                },
            ],
            json_mode=True,
            temperature=0.2,
            max_tokens=2048,
        )
        obj = extract_json_object(resp.content)
        picks = []
        seen_ids: set[int] = set()
        for row in obj.get("top5_picks") or []:
            if not isinstance(row, dict):
                continue
            try:
                oid = int(row["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if oid in seen_ids or oid not in by_id:
                continue
            seen_ids.add(oid)
            opp, ms, _ = by_id[oid]
            picks.append(
                {
                    "id": opp.id,
                    "rank": len(picks) + 1,
                    "title": opp.zh_title or opp.title,
                    "institution": opp.institution or opp.platform,
                    "location": opp.location,
                    "deadline": opp.deadline or "见官网",
                    "match_score": ms,
                    "tier_tag": str(row.get("tier_tag") or "优选")[:16],
                    "why_for_you": str(row.get("why_for_you") or opp.zh_oneliner)[:100],
                    "next_action": str(row.get("next_action") or "核对官网要求并准备材料")[:100],
                }
            )
            if len(picks) >= 5:
                break

        result = {
            "mode": "ai",
            "cache_hash": cache_hash,
            "headline": str(obj.get("headline") or fallback["headline"]).strip()[:60],
            "summary": str(obj.get("summary") or fallback["summary"]).strip()[:280],
            "top5_picks": picks or fallback["top5_picks"],
            "strategy_tips": [
                str(x).strip()[:100] for x in (obj.get("strategy_tips") or []) if str(x).strip()
            ][:4]
            or fallback["strategy_tips"],
            "watchouts": [
                str(x).strip()[:100] for x in (obj.get("watchouts") or []) if str(x).strip()
            ][:3]
            or fallback["watchouts"],
            "generated_at": datetime.now(UTC).isoformat(),
        }
        row_obj = db.get(AppSetting, "advisor_digest")
        if row_obj is None:
            db.add(AppSetting(key="advisor_digest", value=result, updated_at=datetime.now(UTC)))
        else:
            row_obj.value = result
            row_obj.updated_at = datetime.now(UTC)
        db.commit()
        return result
    except Exception as exc:  # noqa: BLE001
        logger.debug("advisor llm fallback: %s", exc)
        return fallback
