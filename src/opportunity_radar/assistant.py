from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .advisor import _deadline_days, compute_profile_match
from .enrichment import STAGE_LABELS
from .heat import compute_opportunity_heat
from .ingestion.packs import list_source_packs
from .llm import LLMClient
from .memory import get_memory
from .models import AppSetting, Opportunity, Source
from .normalization import infer_funding_tier, matches_region_policy
from .settings import (
    get_effective_categories,
    get_effective_external_links,
    get_llm_raw,
    model_profile,
)

logger = logging.getLogger(__name__)
_CITE_ID_RE = re.compile(r"#(\d+)")
_MEMORY_TAG_RE = re.compile(r"\[\[MEMORY:\s*(.+?)\]\]", re.IGNORECASE)
_QUERY_TOK_RE = re.compile(r"[a-zA-Z0-9+#-]{2,20}|[\u4e00-\u9fff]{2,6}")

# Bilingual query intent expansion so Chinese questions hit English titles/locations and vice versa
_SYNONYMS: dict[str, list[str]] = {
    "日本": ["japan", "tokyo", "oist", "naoj", "ipmu", "utrip", "mext", "kyoto", "osaka"],
    "韩国": ["korea", "kaist", "kasi", "ibs", "seoul", "gks", "daejeon"],
    "澳洲": ["australia", "australian", "anu", "csiro", "ozgrav", "sydney", "melbourne", "swinburne", "macquarie"],
    "澳大利亚": ["australia", "australian", "anu", "csiro", "ozgrav", "sydney", "melbourne", "swinburne"],
    "中东": ["abu dhabi", "nyuad", "kaust", "uae", "saudi", "qatar", "middle east", "阿布扎比", "沙特"],
    "阿布扎比": ["abu dhabi", "nyuad", "uae", "阿联酋"],
    "沙特": ["saudi", "kaust", "vsrp"],
    "智利": ["chile", "alma", "eso", "noirlab", "santiago", "paranal", "gemini"],
    "欧洲": ["europe", "germany", "uk", "switzerland", "france", "netherlands", "sweden", "spain", "italy", "eso", "德国", "英国", "瑞士", "荷兰", "法国"],
    "英国": ["uk", "united kingdom", "england", "scotland", "edinburgh", "oxford", "cambridge", "london"],
    "德国": ["germany", "german", "munich", "garching", "heidelberg", "mpia", "max planck", "bonn"],
    "美国": ["usa", "us", "united states", "cfa", "harvard", "mit", "stsci", "caltech", "nsf", "reu"],
    "北美": ["usa", "us", "canada", "toronto", "harvard", "mit", "stsci", "美国", "加拿大"],
    "全奖": ["full", "fellowship", "scholarship", "tuition", "stipend", "funded", "全额", "奖学金"],
    "暑研": ["summer", "intern", "internship", "reu", "vsrp", "utrip", "sasp", "ospp", "gsoc", "实习"],
    "实习": ["intern", "internship", "summer", "ospp", "gsoc", "lfx", "暑研"],
    "博士": ["phd", "ph.d", "doctoral", "studentship"],
    "硕士": ["master", "msc", "m.sc"],
    "会议": ["conference", "workshop", "symposium", "school", "summit", "neurips", "iclr", "icml"],
    "套磁": ["email", "professor", "supervisor", "pi", "apply", "contact"],
    "低gpa": ["gap", "postbac", "holistic", "gpa", "background"],
    "gap": ["gap", "postbac", "post-baccalaureate", "spark", "graduate"],
}


def strip_markdown_for_speech(text: str) -> str:
    """Turn any Markdown text into pure, natural, symbol-free spoken Chinese/English prose for TTS."""
    s = _MEMORY_TAG_RE.sub("", text or "")
    s = re.sub(r"```[\s\S]*?```", " ", s)  # drop fenced code blocks
    s = re.sub(r"^\s*\|?[\s:\-|]+---[\s:\-|]*\|?\s*$", "", s, flags=re.MULTILINE)  # drop table dividers
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)  # [label](url) -> label
    s = re.sub(r"https?://\S+", "", s)  # drop raw URLs
    s = re.sub(r"\[?#\d+\]?", "", s)  # drop [#123] citations
    s = re.sub(r"^[\s>#*\-|+]+", "", s, flags=re.MULTILINE)  # line-leading md bullets/headings
    s = re.sub(r"\s*\|\s*", "，", s)  # table columns -> spoken comma pause
    s = re.sub(r"[#*_`~|]+", "", s)  # inline bold/italic/code/table pipes
    s = re.sub(r"\n{2,}", "。", s)
    s = re.sub(r"\n+", "，", s)
    s = re.sub(r"[，。]{2,}", "。", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def get_assistant_history(db: Session) -> list[dict[str, Any]]:
    row = db.get(AppSetting, "assistant_history")
    if row is None or not isinstance(row.value, dict):
        return []
    items = row.value.get("messages")
    return list(items)[-24:] if isinstance(items, list) else []


def _save_assistant_history(db: Session, messages: list[dict[str, Any]]) -> None:
    trimmed = messages[-24:]
    payload = {"messages": trimmed, "updated_at": datetime.now(UTC).isoformat()}
    row = db.get(AppSetting, "assistant_history")
    if row is None:
        db.add(AppSetting(key="assistant_history", value=payload, updated_at=datetime.now(UTC)))
    else:
        row.value = payload
        row.updated_at = datetime.now(UTC)
    db.commit()


def clear_assistant_history(db: Session) -> dict[str, Any]:
    _save_assistant_history(db, [])
    return {"ok": True, "cleared": True}


def _expand_query_tokens(query: str) -> list[str]:
    low_q = (query or "").lower()
    raw_toks = [t.lower() for t in _QUERY_TOK_RE.findall(low_q)]
    expanded: list[str] = list(raw_toks)
    for key, syns in _SYNONYMS.items():
        if key in low_q:
            expanded.extend(syns)
    return list(dict.fromkeys(expanded))


def _load_workspace_context(
    db: Session,
    *,
    query: str,
    focused_id: int | None = None,
    detail_limit: int = 22,
) -> dict[str, Any]:
    """Assemble full-site intelligence snapshot + intent-expanded top opportunities + complete index."""
    profile = model_profile(db)
    memory = get_memory(db)
    cats = {c["key"]: c["label"] for c in get_effective_categories(db)}
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

    # 1. All active visible opportunities in current region policy
    all_rows = (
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

    q_tokens = _expand_query_tokens(query)
    visible: list[tuple[Opportunity, int, int, str, list[str], float]] = []
    focused_row: tuple[Opportunity, int, int, str, list[str]] | None = None

    cat_counter: Counter[str] = Counter()
    sf_counter: Counter[str] = Counter()
    loc_counter: Counter[str] = Counter()
    fund_counter: Counter[str] = Counter()
    heat_counter: Counter[str] = Counter()
    tracked_items: list[tuple[Opportunity, int]] = []

    for opp in all_rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {(opp.summary or '')[:300]}"
        if opp.id != focused_id and not matches_region_policy(
            text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions
        ):
            continue
        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _sc, hr = compute_opportunity_heat(opp, match_score=ms)
        cat_counter[cats.get(opp.category, opp.category)] += 1
        if opp.subfield_label:
            sf_counter[f"{opp.subfield_label}({opp.subfield})"] += 1
        loc_head = re.split(r"[·,/，]", opp.location or "待确认")[0].strip() or "待确认"
        loc_counter[loc_head] += 1
        ft = opp.funding_tier if opp.funding_tier and opp.funding_tier != "unknown" else infer_funding_tier(opp.funding)
        fund_counter[ft] += 1
        heat_counter[ht] += 1

        if opp.user_status in {"saved", "preparing", "applied"}:
            tracked_items.append((opp, ms))

        if opp.id == focused_id:
            focused_row = (opp, ms, hs, ht, hr)
            continue

        hay = (
            f"{blob} {opp.subfield} {opp.subfield_label} {opp.funding} {opp.eligibility} {opp.zh_oneliner} {opp.user_note} "
            f"{(opp.detail_text or '')[:800]} {' '.join(opp.tags or [])} {opp.platform}"
        ).lower()
        hits = sum(1 for tok in q_tokens if tok in hay)
        rank_val = hits * 20.0 + ms * 0.7 + hs * 0.25 + (10.0 if opp.user_status in {"saved", "preparing"} else 0.0)
        visible.append((opp, ms, hs, ht, hr, rank_val))

    visible.sort(key=lambda x: (x[5], x[1], x[2], x[0].id), reverse=True)
    detailed: list[tuple[Opportunity, int, int, str, list[str]]] = [
        (o, ms, hs, ht, hr) for o, ms, hs, ht, hr, _ in visible[:detail_limit]
    ]
    if focused_row is not None:
        detailed = [focused_row, *detailed[: detail_limit - 1]]
    rest_index = [(o, ms, hs, ht) for o, ms, hs, ht, _, _ in visible[detail_limit:120]]

    # 2. All sources & packs & external links snapshot (so assistant can answer ANY question about the app!)
    sources = db.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
    packs = list_source_packs(session=db)
    ext_links = get_effective_external_links(db)

    return {
        "profile": profile,
        "memory": memory,
        "total_visible": len(visible) + (1 if focused_row else 0),
        "cat_counts": dict(cat_counter.most_common(10)),
        "subfield_counts": dict(sf_counter.most_common(12)),
        "loc_counts": dict(loc_counter.most_common(12)),
        "fund_counts": dict(fund_counter),
        "heat_counts": dict(heat_counter),
        "tracked": tracked_items,
        "detailed": detailed,
        "rest_index": rest_index,
        "sources": sources,
        "packs": packs,
        "external_links": ext_links,
    }


def chat_with_assistant(
    db: Session,
    *,
    message: str,
    focused_opportunity_id: int | None = None,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Full-workspace grounded RAG Q&A over all opportunities, sources, packs, links, profile & memory."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("请输入你想问机会助理的问题")

    ctx = _load_workspace_context(db, query=clean_msg, focused_id=focused_opportunity_id, detail_limit=22)
    profile = ctx["profile"]
    share = profile["share_personal_context"]
    memory = ctx["memory"] if share else {}

    by_id: dict[int, tuple[Opportunity, int]] = {}
    for o, ms, *_ in ctx["detailed"]:
        by_id[o.id] = (o, ms)
    for o, ms, *_ in ctx["rest_index"]:
        by_id[o.id] = (o, ms)

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    history = get_assistant_history(db)
    now_iso = datetime.now(UTC).isoformat()

    if client is None:
        top3 = ctx["detailed"][:3]
        lines = [
            f"当前尚未配置推理模型 API Key，我先基于本地数据（共 {ctx['total_visible']} 条有效机会）为你列出最相关的条目："
        ]
        for idx, (o, ms, hs, _ht, _hr) in enumerate(top3, 1):
            lines.append(
                f"{idx}. [#{o.id}] **{o.zh_title or o.title}**（{o.location} · 截止 {o.deadline or '见官网'} · 匹配 {ms}% · 热度 {hs}° · {o.funding[:40]}）"
            )
        lines.append("在右上角「填 Key / 设置」接入 DeepSeek / 硅基流动后，即可解锁深度分析、跨项目对比与套磁邮件起草。")
        reply = "\n".join(lines)
        citations = [
            {
                "id": o.id,
                "title": o.zh_title or o.title,
                "institution": o.institution or o.platform,
                "deadline": o.deadline or "见官网",
                "match_score": ms,
            }
            for o, ms, *_ in top3
        ]
        voice_script = strip_markdown_for_speech(reply)[:320]
        history.extend(
            [
                {"role": "user", "content": clean_msg, "at": now_iso},
                {"role": "assistant", "content": reply, "citations": citations, "voice_script": voice_script, "at": now_iso},
            ]
        )
        _save_assistant_history(db, history)
        return {
            "ok": True,
            "mode": "local_fallback",
            "reply": reply,
            "citations": citations,
            "voice_script": voice_script,
            "memory_suggestion": "",
        }

    # Build rich, cleanly structured workspace context (no cramped JSON output!)
    snapshot_lines = [
        f"总有效机会数：{ctx['total_visible']} 条",
        f"机会类型分布：{ctx['cat_counts']}",
        f"研究方向分布(arXiv分类)：{ctx['subfield_counts']}",
        f"地区排行：{ctx['loc_counts']}",
        f"资助分布：{ctx['fund_counts']}",
        f"热度分布：高热核信号(L3_hot)={ctx['heat_counts'].get('L3_hot', 0)}，升温(L2_warm)={ctx['heat_counts'].get('L2_warm', 0)}，常规={ctx['heat_counts'].get('L1_cold', 0)}",
    ]
    if ctx["tracked"]:
        tr_str = "；".join(
            f"[#{o.id}] {o.zh_title or o.title}({o.user_status}, 备忘:{(o.user_note if share else '') or '无'})"
            for o, _ in ctx["tracked"][:15]
        )
        snapshot_lines.append(f"用户已收藏/准备中/已投递：{tr_str}")

    src_summary = "；".join(
        f"{s.name}({s.source_type}, {'启用' if s.enabled else '暂停'}, 错误:{'有' if s.last_error else '无'})"
        for s in ctx["sources"][:25]
    )
    pack_summary = "；".join(
        f"{p['title']}({'已装' if p['is_installed'] else '未装'} {p['installed_count']}/{p['sources_count']})"
        for p in ctx["packs"]
    )
    ext_summary = "、".join(e["name"] for e in ctx["external_links"][:12])
    snapshot_lines.append(f"当前信源列表({len(ctx['sources'])}个)：{src_summary or '暂无'}")
    snapshot_lines.append(f"预置信源包：{pack_summary}")
    snapshot_lines.append(f"快捷外链墙：{ext_summary or '暂无'}")

    detailed_lines: list[str] = []
    for o, ms, hs, ht, hr in ctx["detailed"]:
        detail_snip = (
            (o.detail_text or "")[:1600]
            if o.id == focused_opportunity_id
            else (o.detail_text or "")[:360]
        )
        detailed_lines.append(
            f"[#{o.id}] match={ms}% heat={hs}°({ht}) status={o.user_status} subfield={o.subfield_label or o.subfield or '综合'} | "
            f"title={o.zh_title or o.title} | orig={o.title[:80]} | inst={o.institution} | "
            f"loc={o.location} | dl={o.deadline or '见官网'} | funding={o.funding[:100]} | "
            f"elig={o.eligibility[:130]} | flags={o.red_flags} | heat_why={hr} | "
            f"evidence={o.evidence_quote[:120]} | note={o.user_note[:80] if share else ''} | "
            f"body={(detail_snip or o.zh_oneliner or o.summary or '')[:460]}"
        )

    index_lines = [
        f"[#{o.id}] {o.zh_title or o.title} | {o.location} | 截止:{o.deadline or '见官网'} | {o.funding[:32]} | 匹配:{ms}%"
        for o, ms, _hs, _ht in ctx["rest_index"]
    ]

    stage_lbl = STAGE_LABELS.get(str(profile.get("user_stage") or "any"), "不限")
    sys_prompt = (
        "根据给出的项目资料回答。先给结论，再列关键条件和出处。资料不足时明确说出需要核实的内容。\n"
        f"- 用户关注方向：{profile.get('focus_topic') or '通用机会'}\n"
        f"- 申请阶段：{stage_lbl} | 地域策略：{profile.get('region_mode')} | 资助要求：{profile.get('target_funding')}\n"
        f"- 个人背景：{profile.get('background_brief') or profile.get('preferences_note') or '未填写'}\n"
        f"- 优先关键词：{', '.join(profile.get('must_keywords') or []) or '无'} | 降低优先级：{', '.join(profile.get('exclude_keywords') or []) or '无'}\n"
        f"- 行为记忆：收藏偏好 {', '.join(memory.get('liked_keywords') or []) or '暂无'}；"
        f"排斥 {', '.join(memory.get('disliked_keywords') or []) or '暂无'}；"
        f"已记住个人条件：{'；'.join(memory.get('assistant_notes') or []) or '无'}\n\n"
        "回答原则：\n"
        "1. 仅使用资料中出现的项目、链接和日期，区分公告内容和建议。\n"
        "2. 在项目名后标注 [#ID]，例如 [#116]。\n"
        "3. 用简短中文段落或列表回答，避免宣传语和重复背景。\n"
        "4. 如果用户在对话里新透露了值得长期记住的个人硬条件或偏好（如雅思分数、GPA、排斥某地区），请在整段回答的**最后单独一行**写 `[[MEMORY: ≤24字精炼偏好]]`，否则不要写这一行。"
    )

    chat_msgs: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
    for prev in (history[-6:] if share else []):
        r = str(prev.get("role") or "")
        c = str(prev.get("content") or "")
        if r in {"user", "assistant"} and c:
            chat_msgs.append({"role": r, "content": c[:900]})

    user_context = (
        "<workspace_snapshot>\n" + "\n".join(snapshot_lines) + "\n</workspace_snapshot>\n\n"
        "<top_opportunities>\n" + "\n".join(detailed_lines) + "\n</top_opportunities>\n"
    )
    if index_lines:
        user_context += "\n<all_other_opportunities>\n" + "\n".join(index_lines) + "\n</all_other_opportunities>\n"
    if focused_opportunity_id:
        user_context += f"\n（用户正在重点聚焦项目 [#{focused_opportunity_id}]）\n"
    user_context += f"\n用户问题：{clean_msg}"

    chat_msgs.append({"role": "user", "content": user_context})

    resp = client.chat(chat_msgs, json_mode=False, temperature=0.3, max_tokens=3072)
    raw_reply = (resp.content or "").strip()

    # Backwards-compatibility if a mocked/custom model still wrapped JSON
    mem_sug = ""
    if raw_reply.startswith("{") and '"reply"' in raw_reply:
        try:
            from .llm import extract_json_object

            obj = extract_json_object(raw_reply)
            reply = str(obj.get("reply") or raw_reply).strip()
            mem_sug = str(obj.get("memory_suggestion") or "").strip()[:120]
        except Exception:  # noqa: BLE001
            reply = raw_reply
    else:
        mem_match = _MEMORY_TAG_RE.search(raw_reply)
        if mem_match:
            mem_sug = mem_match.group(1).strip()[:120]
            reply = _MEMORY_TAG_RE.sub("", raw_reply).strip()
        else:
            reply = raw_reply

    cited_ids: list[int] = []
    for m in _CITE_ID_RE.findall(reply):
        n = int(m)
        if n in by_id and n not in cited_ids:
            cited_ids.append(n)

    citations = [
        {
            "id": by_id[cid][0].id,
            "title": by_id[cid][0].zh_title or by_id[cid][0].title,
            "institution": by_id[cid][0].institution or by_id[cid][0].platform,
            "deadline": by_id[cid][0].deadline or "见官网",
            "match_score": by_id[cid][1],
        }
        for cid in cited_ids[:6]
    ]
    voice_script = strip_markdown_for_speech(reply)[:380]

    history.extend(
        [
            {"role": "user", "content": clean_msg, "at": now_iso},
            {
                "role": "assistant",
                "content": reply,
                "citations": citations,
                "voice_script": voice_script,
                "memory_suggestion": mem_sug,
                "at": now_iso,
            },
        ]
    )
    _save_assistant_history(db, history)

    return {
        "ok": True,
        "mode": "ai",
        "reply": reply,
        "citations": citations,
        "voice_script": voice_script,
        "memory_suggestion": mem_sug,
    }


def generate_voice_briefing_script(
    db: Session,
    *,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Generate a pure, natural 60-second spoken Chinese audio briefing (zero Markdown symbols!)."""
    ctx = _load_workspace_context(db, query="", detail_limit=12)
    profile = ctx["profile"]
    top5 = ctx["detailed"][:5]
    urgent = [
        (o, ms, d)
        for o, ms, *_ in ctx["detailed"]
        if (d := _deadline_days(o.deadline)) is not None and 0 <= d <= 14
    ]

    if not top5:
        return {
            "ok": True,
            "mode": "heuristic",
            "script": "你好，你的机会雷达目前还没有收录有效机会。可以先到信源管理一键安装信源包，或粘贴任意官网网址开始追踪。",
            "top_ids": [],
        }

    parts = [
        f"你好，这里是你的{profile['radar_name']} 60 秒语音早报。",
        f"当前共有 {ctx['total_visible']} 条有效机会，其中高热核信号 {ctx['heat_counts'].get('L3_hot', 0)} 条。",
    ]
    if urgent:
        u0, _, ud = urgent[0]
        parts.append(
            f"先提醒最紧迫的一条：{u0.zh_title or u0.title} 距离截止只剩 {ud} 天，建议优先核对材料。"
        )
    parts.append("按你的画像，今天最值得优先关注的前三项是：")
    for idx, (o, ms, *_rest) in enumerate(top5[:3], 1):
        parts.append(
            f"第{idx}个，{o.zh_title or o.title}，位于{o.location}，匹配度{ms}分，{o.zh_oneliner or o.funding[:30]}。"
        )
    parts.append("想深入了解哪一条，或者让我帮你写套磁邮件，直接开口问我就好。")
    fallback_script = strip_markdown_for_speech("".join(parts))

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    if client is None:
        return {
            "ok": True,
            "mode": "heuristic",
            "script": fallback_script,
            "top_ids": [o.id for o, *_ in top5],
        }

    lines = [
        f"- {o.zh_title or o.title} | 地区:{o.location} | 截止:{o.deadline or '见官网'} | 匹配:{ms}% | 热度:{hs}° | 待遇:{o.funding[:50]} | 亮点:{o.zh_oneliner[:60]}"
        for o, ms, hs, _ht, _hr in top5
    ]
    try:
        resp = client.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是用户的私人语音早报主播。请把下面 Top 5 机会改写成一段 200 到 280 字的 60 秒中文口语播报稿。"
                        "要求：像贴心朋友早上口头汇报一样自然流畅，先点出最紧迫截止提醒，再挑出最值得冲的前 3 个说明原因和下一步建议；"
                        "严禁使用任何 Markdown 符号（不要星号、井号、横杠、序号列表或网址），只输出纯中文口语段落。"
                    ),
                },
                {"role": "user", "content": "\n".join(lines)},
            ],
            json_mode=False,
            temperature=0.35,
            max_tokens=800,
        )
        script = strip_markdown_for_speech(resp.content)
        if len(script) >= 40:
            return {
                "ok": True,
                "mode": "ai",
                "script": script[:600],
                "top_ids": [o.id for o, *_ in top5],
            }
    except Exception as exc:  # noqa: BLE001
        logger.debug("voice briefing llm fallback: %s", exc)

    return {
        "ok": True,
        "mode": "heuristic",
        "script": fallback_script,
        "top_ids": [o.id for o, *_ in top5],
    }
