from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .advisor import compute_profile_match
from .heat import compute_opportunity_heat
from .ingestion.packs import list_source_packs
from .llm import LLMClient
from .memory import get_memory
from .models import AppSetting, Opportunity, Source
from .normalization import matches_region_policy
from .notify import send_custom_markdown
from .settings import get_llm_raw, get_profile


def list_daily_reports(db: Session) -> list[dict[str, Any]]:
    row = db.get(AppSetting, "daily_reports")
    if row is None or not isinstance(row.value, dict):
        return []
    items = row.value.get("items")
    return list(items) if isinstance(items, list) else []


def get_latest_daily_report(db: Session) -> dict[str, Any] | None:
    items = list_daily_reports(db)
    return items[0] if items else None


def _save_daily_report(db: Session, report: dict[str, Any]) -> None:
    items = [r for r in list_daily_reports(db) if r.get("id") != report.get("id")]
    items.insert(0, report)
    payload = {"items": items[:14], "updated_at": datetime.now(UTC).isoformat()}
    row = db.get(AppSetting, "daily_reports")
    if row is None:
        db.add(AppSetting(key="daily_reports", value=payload, updated_at=datetime.now(UTC)))
    else:
        row.value = payload
        row.updated_at = datetime.now(UTC)
    db.commit()


def _audit_sources_and_recommend(db: Session, profile: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sources = db.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
    opps = db.execute(
        select(Opportunity.source_id, Opportunity.fit_label, Opportunity.heat_tier)
        .where(Opportunity.active.is_(True), Opportunity.user_status != "hidden")
    ).all()

    by_sid: dict[int, dict[str, int]] = {}
    for sid, fl, ht in opps:
        st = by_sid.setdefault(int(sid), {"valid": 0, "high": 0, "hot": 0})
        if fl != "irrelevant":
            st["valid"] += 1
            if fl == "high":
                st["high"] += 1
            if ht == "L3_hot":
                st["hot"] += 1

    healthy_cnt = errored_cnt = empty_cnt = 0
    top_performers: list[dict[str, Any]] = []
    needs_attention: list[dict[str, Any]] = []
    installed_slugs = {s.slug for s in sources}

    for s in sources:
        if not s.enabled:
            continue
        st = by_sid.get(s.id, {"valid": 0, "high": 0, "hot": 0})
        if s.last_error:
            errored_cnt += 1
            needs_attention.append({"slug": s.slug, "name": s.name, "issue": f"抓取报错：{s.last_error[:70]}"})
        elif st["valid"] == 0 and s.source_type != "manual_clip":
            empty_cnt += 1
            needs_attention.append({"slug": s.slug, "name": s.name, "issue": "暂未抓到有效机会，建议检查或净化修复"})
        else:
            healthy_cnt += 1
            top_performers.append(
                {
                    "slug": s.slug,
                    "name": s.name,
                    "platform": s.platform or s.name,
                    "valid": st["valid"],
                    "high_fit": st["high"],
                    "hot": st["hot"],
                }
            )

    top_performers.sort(key=lambda x: (x["high_fit"] * 3 + x["hot"] * 2 + x["valid"]), reverse=True)

    # Smart gap-driven source recommendations from verified built-in packs
    focus = f"{profile.get('radar_name', '')} {profile.get('focus_topic', '')}".lower()
    region_mode = str(profile.get("region_mode") or "global")
    is_astro = any(k in focus for k in ("天文", "天体", "astro", "cosmos"))
    is_phys = any(k in focus for k in ("物理", "physics", "量子", "凝聚态", "高能"))
    is_ai = any(k in focus for k in ("ai", "大模型", "算法", "计算机", "开源", "cs", "实习", "就业", "校招"))
    allowed_packs: set[str] = set()
    if is_astro:
        if region_mode != "china_only":
            allowed_packs.update(
                {
                    "astronomy-opportunities",
                    "astronomy-apac-mena-south",
                    "ai-astro-pi-labs-watch",
                    "europe-four-regions-pack",
                    "uk-ireland-anz-pack",
                    "americas-mena-expand-pack",
                    "tech-science-social-media",
                }
            )
        if region_mode != "overseas_only":
            allowed_packs.update({"china-astro-physics-research", "hk-mo-tw-research-careers"})
    if is_phys:
        if region_mode != "china_only":
            allowed_packs.update(
                {
                    "physics-global-research",
                    "europe-four-regions-pack",
                    "uk-ireland-anz-pack",
                    "russia-sg-eastasia-pack",
                    "americas-mena-expand-pack",
                    "tech-science-social-media",
                }
            )
        if region_mode != "overseas_only":
            allowed_packs.update({"china-astro-physics-research", "hk-mo-tw-research-careers"})
    if is_ai:
        if region_mode != "china_only":
            allowed_packs.update(
                {
                    "ai-tech-opportunities",
                    "top-ai-companies-ats",
                    "europe-four-regions-pack",
                    "uk-ireland-anz-pack",
                    "russia-sg-eastasia-pack",
                    "americas-mena-expand-pack",
                    "tech-science-social-media",
                }
            )
        if region_mode != "overseas_only":
            allowed_packs.update({"china-ai-tech-careers", "hk-mo-tw-research-careers", "ai-tech-opportunities"})

    recs: list[dict[str, Any]] = []
    for pack in list_source_packs(session=db):
        pname = pack["name"]
        if allowed_packs and pname not in allowed_packs:
            continue
        if region_mode == "overseas_only" and pname.startswith("china-"):
            continue
        for src in pack.get("sources") or []:
            sl = str(src.get("slug") or "")
            if not sl or sl in installed_slugs:
                continue
            stags = {str(t).lower() for t in (src.get("topic_tags") or [])}
            if (is_astro or is_phys) and not is_ai and pname == "tech-science-social-media" and not (stags & {"science", "astronomy", "physics", "phd"}):
                continue
            recs.append(
                {
                    "slug": sl,
                    "name": str(src.get("name") or sl),
                    "platform": str(src.get("platform") or src.get("name") or sl),
                    "source_type": str(src.get("source_type") or "web_list"),
                    "url": str(src.get("url") or ""),
                    "pack_name": pname,
                    "pack_title": pack["title"],
                    "config": dict(src.get("config") or {}),
                    "reason": f"来自「{pack['title'][:26]}」，补齐尚未覆盖的优质官方渠道",
                }
            )
            if len(recs) >= 4:
                break
        if len(recs) >= 4:
            break

    audit = {
        "total_active": healthy_cnt + errored_cnt + empty_cnt,
        "healthy": healthy_cnt,
        "errored": errored_cnt,
        "empty": empty_cnt,
        "top_performers": top_performers[:5],
        "needs_attention": needs_attention[:5],
    }
    return audit, recs


def generate_daily_report(
    db: Session,
    *,
    use_llm: bool = True,
    push: bool = False,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Generate an executive AI Daily Intelligence Report including opportunity picks, source health audit & source recommendations."""
    profile = get_profile(db)
    memory = get_memory(db)
    now = datetime.now(UTC)
    today_str = now.date().isoformat()

    rows = db.execute(
        select(Opportunity)
        .join(Source, Source.id == Opportunity.source_id)
        .where(
            Opportunity.active.is_(True),
            Opportunity.user_status != "hidden",
            Opportunity.fit_label != "irrelevant",
            Source.enabled.is_(True),
            Source.lifecycle_status.in_(["ACTIVE", "PROBATION"]),
        )
    ).scalars().all()

    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    scored: list[dict[str, Any]] = []
    urgent_items: list[dict[str, Any]] = []
    sf_counter: Counter[str] = Counter()
    hot_count = full_count = 0

    for opp in rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''}"
        if not matches_region_policy(text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions):
            continue
        ms, reasons = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _sc, hr = compute_opportunity_heat(opp, match_score=ms)
        if ht == "L3_hot":
            hot_count += 1
        if opp.funding_tier == "full":
            full_count += 1
        if opp.subfield_label:
            sf_counter[opp.subfield_label] += 1

        days_left: int | None = None
        if opp.deadline and len(opp.deadline) >= 10:
            try:
                days_left = (datetime.strptime(opp.deadline[:10], "%Y-%m-%d").date() - now.date()).days
            except ValueError:
                days_left = None

        item = {
            "id": opp.id,
            "title": (opp.zh_title or opp.title or "")[:120],
            "institution": opp.institution or "官方机构",
            "location": opp.location or "待确认",
            "subfield": opp.subfield or "",
            "subfield_label": opp.subfield_label or "综合方向",
            "funding": (opp.funding or "见官网")[:80],
            "deadline": opp.deadline or "见官网",
            "days_left": days_left,
            "match_score": ms,
            "heat_score": hs,
            "heat_tier": ht,
            "heat_reasons": hr[:3],
            "why": reasons[0] if reasons else (opp.zh_oneliner or "")[:80],
            "url": opp.apply_url or opp.url,
        }
        scored.append(item)
        if days_left is not None and 0 <= days_left <= 14:
            urgent_items.append(item)

    scored.sort(key=lambda x: (x["match_score"], x["heat_score"]), reverse=True)
    urgent_items.sort(key=lambda x: (x["days_left"] if x["days_left"] is not None else 999, -x["match_score"]))
    top_picks = scored[:5]

    source_audit, recommended_sources = _audit_sources_and_recommend(db, profile)
    radar_name = profile.get("radar_name") or "机会雷达"
    headline = f"{today_str} · {radar_name}每日情报与信源洞察"

    # Default clean heuristic summary
    summary = (
        f"今日共追踪 {len(scored)} 条符合你地域策略的有效机会（其中明确全奖 {full_count} 条、高热核信号 {hot_count} 条、14 天内紧迫截止 {len(urgent_items)} 条）。"
        f"信源体检：{source_audit['healthy']}/{source_audit['total_active']} 个信源健康运行"
        + (f"，有 {source_audit['errored']} 个报错源建议前往「数据与备份」自检修复。" if source_audit["errored"] else "，0 报错。")
    )
    mode = "heuristic"

    # Optional AI executive synthesis when API key is configured
    llm_cfg = get_llm_raw(db)
    client = client_override
    if use_llm and client is None and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    if use_llm and client is not None and top_picks:
        picks_txt = "\n".join(
            f"- [#{p['id']}] {p['title']} | {p['subfield_label']} | {p['location']} | 截止:{p['deadline']} | 资助:{p['funding']} | 匹配:{p['match_score']}%"
            for p in top_picks
        )
        rec_txt = "；".join(f"{r['name']}({r['reason']})" for r in recommended_sources) or "当前覆盖较完整"
        try:
            resp = client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是私人机会情报官。请用 120–180 字写出今日中文晨间执行摘要：点出今天最该优先冲的 1–2 个机会与窗口期，"
                            "并给出一句关于当前信源结构或补源的务实建议。风格干练直接，不要套话，不要输出 Markdown 标题。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"雷达：{radar_name} | 关注：{profile.get('focus_topic')}\n"
                            f"统计：有效 {len(scored)} 条，全奖 {full_count} 条，高热 {hot_count} 条，14天内截止 {len(urgent_items)} 条\n"
                            f"Top 5：\n{picks_txt}\n"
                            f"信源体检：健康 {source_audit['healthy']} / 报错 {source_audit['errored']} | 建议补充：{rec_txt}"
                        ),
                    },
                ],
                json_mode=False,
                temperature=0.3,
                max_tokens=500,
            )
            ai_sum = (resp.content or "").strip()
            if len(ai_sum) >= 35:
                summary = ai_sum[:420]
                mode = "ai"
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).debug("daily report llm fallback: %s", exc)

    md_lines = [
        f"## {headline}",
        "",
        summary,
        "",
        f"### 一、今日精选 Top {len(top_picks)}",
    ]
    for idx, p in enumerate(top_picks, 1):
        hot_mark = "🔥 " if p["heat_tier"] == "L3_hot" else ""
        md_lines.append(
            f"{idx}. {hot_mark}**{p['title']}**（{p['subfield_label']} · {p['location']} · 匹配 {p['match_score']}% · 截止 {p['deadline']} · 资助：{p['funding']}）— [官网]({p['url']})"
        )
    if urgent_items:
        md_lines.extend(["", "### 二、14 天内紧迫截止提醒"])
        for u in urgent_items[:5]:
            md_lines.append(
                f"- **剩 {u['days_left']} 天**｜{u['title']}（{u['institution']}）— [官网]({u['url']})"
            )
    md_lines.extend(
        [
            "",
            "### 三、信源健康评估与新源推荐",
            f"- 活跃信源健康度：**{source_audit['healthy']} / {source_audit['total_active']} 正常**"
            + (f"，异常报错 {source_audit['errored']} 个" if source_audit["errored"] else "，0 报错"),
        ]
    )
    if recommended_sources:
        for r in recommended_sources[:3]:
            md_lines.append(f"- 推荐补充：**{r['name']}** — {r['reason']}")

    report = {
        "id": f"daily-{today_str}",
        "date": today_str,
        "mode": mode,
        "headline": headline,
        "summary": summary,
        "stats": {
            "total": len(scored),
            "full_funded": full_count,
            "hot": hot_count,
            "urgent": len(urgent_items),
            "by_subfield": dict(sf_counter.most_common(6)),
        },
        "top_picks": top_picks,
        "urgent_items": urgent_items[:5],
        "source_audit": source_audit,
        "recommended_sources": recommended_sources,
        "markdown": "\n".join(md_lines),
        "generated_at": now.isoformat(),
    }
    _save_daily_report(db, report)

    push_result: dict[str, Any] | None = None
    if push:
        try:
            push_result = send_custom_markdown(
                db,
                title=headline,
                markdown=report["markdown"],
                extra_json={"report": {k: v for k, v in report.items() if k != "markdown"}},
            )
        except Exception as exc:  # noqa: BLE001
            push_result = {"ok": False, "message": str(exc)}

    return {**report, "push_result": push_result}
