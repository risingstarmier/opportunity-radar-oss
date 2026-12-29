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
from .search_engine import normalize_spoken_query, score_opportunity_against_parsed
from .settings import (
    get_effective_categories,
    get_effective_external_links,
    get_llm_raw,
    get_profile,
    model_profile,
)

logger = logging.getLogger(__name__)
_CITE_ID_RE = re.compile(r"#(\d+)")
_MEMORY_TAG_RE = re.compile(r"\[\[MEMORY:\s*(.+?)\]\]", re.IGNORECASE)
_VOICE_TAG_RE = re.compile(r"\[\[VOICE:\s*([\s\S]+?)\]\]", re.IGNORECASE)


def strip_markdown_for_speech(text: str) -> str:
    """Turn any Markdown text into pure, natural, symbol-free spoken Chinese/English prose for TTS."""
    s = _MEMORY_TAG_RE.sub("", text or "")
    s = _VOICE_TAG_RE.sub("", s)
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
    """Backwards-compatible helper powered by the lexicon-aware bilingual query parser."""
    parsed = normalize_spoken_query(query)
    return parsed["flat_tokens"]


def _load_workspace_context(
    db: Session,
    *,
    query: str,
    focused_id: int | None = None,
    recent_cited_ids: list[int] | None = None,
    fallback_context_query: str = "",
    detail_limit: int = 24,
) -> dict[str, Any]:
    """Assemble full-site intelligence snapshot + intent-scored top opportunities + complete index."""
    profile = model_profile(db)
    memory = get_memory(db)
    cats = {c["key"]: c["label"] for c in get_effective_categories(db)}
    region_mode = str(profile.get("region_mode") or "global")
    exclude_regions = list(profile.get("exclude_regions") or [])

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

    parsed_q = normalize_spoken_query(query)
    # If current turn is an anaphoric follow-up ("第一个怎么申？", "帮我写套磁邮件") with 0 domain clauses,
    # inherit clauses from the previous user turn so relevant items stay ranked near the top!
    effective_parsed = parsed_q
    if not parsed_q["clauses"] and fallback_context_query:
        prev_parsed = normalize_spoken_query(fallback_context_query)
        if prev_parsed["clauses"]:
            effective_parsed = prev_parsed

    recent_pin_set = set(recent_cited_ids or [])

    visible: list[tuple[Opportunity, int, int, str, list[str], float, float]] = []
    cross_region_matches: list[tuple[Opportunity, int, float]] = []
    focused_row: tuple[Opportunity, int, int, str, list[str]] | None = None

    cat_counter: Counter[str] = Counter()
    sf_counter: Counter[str] = Counter()
    loc_counter: Counter[str] = Counter()
    fund_counter: Counter[str] = Counter()
    heat_counter: Counter[str] = Counter()
    tracked_items: list[tuple[Opportunity, int]] = []
    direct_hit_ids: list[int] = []

    for opp in all_rows:
        blob = f"{opp.zh_title or ''} {opp.title or ''} {opp.institution or ''} {opp.location or ''} {(opp.summary or '')[:300]}"
        in_region = matches_region_policy(
            text_blob=blob, region_mode=region_mode, exclude_regions=exclude_regions
        )
        cat_lbl = cats.get(opp.category, opp.category)
        lex_score, coverage, _ = score_opportunity_against_parsed(
            opp, effective_parsed, category_label=cat_lbl
        )

        if opp.id != focused_id and not in_region:
            if parsed_q["clauses"] and lex_score > 0 and (coverage >= 0.999 or len(parsed_q["clauses"]) <= 1):
                ms_cr, _ = compute_profile_match(opp, profile, memory=memory)
                cross_region_matches.append((opp, ms_cr, lex_score))
            continue

        ms, _ = compute_profile_match(opp, profile, memory=memory)
        hs, ht, _sc, hr = compute_opportunity_heat(opp, match_score=ms)
        cat_counter[cat_lbl] += 1
        if opp.subfield_label:
            sf_counter[f"{opp.subfield_label}({opp.subfield})"] += 1
        loc_head = re.split(r"[·,/，]", opp.location or "待确认")[0].strip() or "待确认"
        loc_counter[loc_head] += 1
        ft = opp.funding_tier if opp.funding_tier and opp.funding_tier != "unknown" else infer_funding_tier(opp.funding)
        fund_counter[ft] += 1
        heat_counter[ht] += 1

        if opp.user_status in {"saved", "preparing", "applied"}:
            tracked_items.append((opp, ms))

        if parsed_q["clauses"] and lex_score > 0 and (coverage >= 0.999 or len(parsed_q["clauses"]) <= 1):
            direct_hit_ids.append(opp.id)

        if opp.id == focused_id:
            focused_row = (opp, ms, hs, ht, hr)
            continue

        recent_pin_bonus = 95.0 if opp.id in recent_pin_set else 0.0
        saved_bonus = 10.0 if opp.user_status in {"saved", "preparing"} else 0.0
        rank_val = lex_score * 3.2 + recent_pin_bonus + ms * 0.7 + hs * 0.25 + saved_bonus
        visible.append((opp, ms, hs, ht, hr, rank_val, lex_score))

    visible.sort(key=lambda x: (x[5], x[1], x[2], x[0].id), reverse=True)
    cross_region_matches.sort(key=lambda x: (x[2], x[1], x[0].id), reverse=True)

    # Ensure ALL direct query hits (up to 30) are included in `detailed` so the model never misses any matched item!
    effective_detail_limit = max(detail_limit, min(30, len(direct_hit_ids)))
    detailed: list[tuple[Opportunity, int, int, str, list[str]]] = [
        (o, ms, hs, ht, hr) for o, ms, hs, ht, hr, _, _ in visible[:effective_detail_limit]
    ]
    if focused_row is not None:
        detailed = [focused_row, *detailed[: max(detail_limit - 1, len(detailed))]]
    rest_index = [(o, ms, hs, ht) for o, ms, hs, ht, _, _, _ in visible[effective_detail_limit:250]]

    sources = db.execute(select(Source).order_by(Source.platform, Source.slug)).scalars().all()
    packs = list_source_packs(session=db)
    ext_links = get_effective_external_links(db)

    return {
        "profile": profile,
        "memory": memory,
        "parsed_query": parsed_q,
        "direct_hit_ids": direct_hit_ids,
        "cross_region_matches": cross_region_matches[:8],
        "total_visible": len(visible) + (1 if focused_row else 0),
        "cat_counts": dict(cat_counter.most_common(10)),
        "subfield_counts": dict(sf_counter.most_common(12)),
        "loc_counts": dict(loc_counter.most_common(15)),
        "fund_counts": dict(fund_counter),
        "heat_counts": dict(heat_counter),
        "tracked": tracked_items,
        "detailed": detailed,
        "rest_index": rest_index,
        "sources": sources,
        "packs": packs,
        "external_links": ext_links,
    }


def _build_assistant_actions(
    parsed_q: dict[str, Any],
    direct_hit_ids: list[int],
    citations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    cleaned_q = str(parsed_q.get("cleaned") or "").strip()
    clauses = parsed_q.get("clauses") or []
    clause_label = " ".join(str(c["label"]) for c in clauses[:3]).strip() or cleaned_q[:18]
    hit_count = len(direct_hit_ids) or len(citations)

    if clauses and hit_count >= 2 and clause_label:
        actions.append(
            {
                "type": "filter_board",
                "label": f"在看板筛选「{clause_label[:14]}」({len(direct_hit_ids) or hit_count} 条)",
                "query": clause_label,
            }
        )
    if clauses and len(direct_hit_ids) < 3 and clause_label:
        actions.append(
            {
                "type": "discover_sources",
                "label": f"联网发现「{clause_label[:14]}」新来源",
                "goal": clause_label,
            }
        )
    return actions


def chat_with_assistant(
    db: Session,
    *,
    message: str,
    focused_opportunity_id: int | None = None,
    client_override: LLMClient | None = None,
) -> dict[str, Any]:
    """Full-workspace grounded multi-turn Q&A over all opportunities, sources, packs, links, profile & memory."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("请输入你想问机会助理的问题")

    history = get_assistant_history(db)
    raw_profile = get_profile(db)
    share = bool(raw_profile.get("share_personal_context"))

    # Extract last assistant citations & last user query for seamless multi-turn anaphora ("第一个怎么申请？", "那瑞士呢？")
    recent_cited_ids: list[int] = []
    fallback_context_query = ""
    for prev in reversed(history[-6:]):
        if prev.get("role") == "assistant" and not recent_cited_ids:
            for c in prev.get("citations") or []:
                if isinstance(c, dict) and isinstance(c.get("id"), int):
                    recent_cited_ids.append(int(c["id"]))
        elif (
            prev.get("role") == "user"
            and not fallback_context_query
            and (share or not prev.get("shared_private", False))
        ):
            fallback_context_query = str(prev.get("content") or "")

    ctx = _load_workspace_context(
        db,
        query=clean_msg,
        focused_id=focused_opportunity_id,
        recent_cited_ids=recent_cited_ids,
        fallback_context_query=fallback_context_query,
        detail_limit=24,
    )
    profile = ctx["profile"]
    memory = ctx["memory"] if share else {}
    parsed_q = ctx["parsed_query"]
    direct_hit_ids: list[int] = ctx["direct_hit_ids"]

    by_id: dict[int, tuple[Opportunity, int]] = {}
    for o, ms, *_ in ctx["detailed"]:
        by_id[o.id] = (o, ms)
    for o, ms, *_ in ctx["rest_index"]:
        by_id[o.id] = (o, ms)
    for o, ms, _ in ctx["cross_region_matches"]:
        by_id[o.id] = (o, ms)

    llm_cfg = get_llm_raw(db)
    client = client_override
    if client is None and llm_cfg["has_api_key"]:
        client = LLMClient(
            base_url=llm_cfg["base_url"],
            api_key=llm_cfg["effective_api_key"],
            model=llm_cfg["model"],
        )

    now_iso = datetime.now(UTC).isoformat()

    if client is None:
        top_items = ctx["detailed"][:5] if direct_hit_ids else ctx["detailed"][:3]
        if parsed_q["clauses"] and not direct_hit_ids:
            lines = [
                f"当前本地库（共 {ctx['total_visible']} 条机会）暂未检索到直接匹配「{' + '.join(c['label'] for c in parsed_q['clauses'])}」的项目。"
            ]
            if ctx["cross_region_matches"]:
                lines.append(
                    f"（提示：另有 {len(ctx['cross_region_matches'])} 条匹配项目因当前偏好设为「{profile.get('region_mode')}」被隐藏，可在设置切回全球范围。）"
                )
            lines.append("以下是当前库内综合匹配度最高的参考机会：")
        else:
            hit_note = f"，其中直接命中你的提问共 {len(direct_hit_ids)} 条" if direct_hit_ids else ""
            lines = [
                f"当前尚未配置推理模型 API Key，我先基于本地混合检索引擎（共 {ctx['total_visible']} 条有效机会{hit_note}）为你列出最匹配的结果："
            ]
        for idx, (o, ms, _hs, _ht, _hr) in enumerate(top_items, 1):
            lines.append(
                f"{idx}. [#{o.id}] **{o.zh_title or o.title}**（{o.location} · 截止 {o.deadline or '见官网'} · 匹配 {ms}% · {(o.funding or '详见官网')[:40]}）"
            )
        lines.append("在右上角「设置 → 模型」接入 DeepSeek / 硅基流动 / 本地 Ollama 后，即可启用深度对比、资格核查与套磁信起草。")
        reply = "\n".join(lines)
        citations = [
            {
                "id": o.id,
                "title": o.zh_title or o.title,
                "institution": o.institution or o.platform,
                "deadline": o.deadline or "见官网",
                "match_score": ms,
            }
            for o, ms, *_ in top_items
        ]
        actions = _build_assistant_actions(parsed_q, direct_hit_ids, citations)
        voice_script = strip_markdown_for_speech(reply)[:300]
        history.extend(
            [
                {"role": "user", "content": clean_msg, "shared_private": share, "at": now_iso},
                {
                    "role": "assistant",
                    "content": reply,
                    "citations": citations,
                    "actions": actions,
                    "voice_script": voice_script,
                    "shared_private": share,
                    "at": now_iso,
                },
            ]
        )
        _save_assistant_history(db, history)
        return {
            "ok": True,
            "mode": "local_fallback",
            "reply": reply,
            "citations": citations,
            "actions": actions,
            "voice_script": voice_script,
            "memory_suggestion": "",
        }

    # Build rich, cleanly structured workspace context
    clause_summary = " + ".join(c["label"] for c in parsed_q["clauses"]) if parsed_q["clauses"] else "综合提问"
    snapshot_lines = [
        f"总有效机会数：{ctx['total_visible']} 条",
        f"本次提问意图拆解：{clause_summary}（直接命中 {len(direct_hit_ids)} 条，命中项已全部置顶放入下方 <top_opportunities>）",
        f"机会类型分布：{ctx['cat_counts']}",
        f"研究方向分布(arXiv分类)：{ctx['subfield_counts']}",
        f"地区排行：{ctx['loc_counts']}",
        f"资助分布：{ctx['fund_counts']}",
        f"热度分布：高热(L3_hot)={ctx['heat_counts'].get('L3_hot', 0)}，升温(L2_warm)={ctx['heat_counts'].get('L2_warm', 0)}，常规={ctx['heat_counts'].get('L1_cold', 0)}",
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
    direct_set = set(direct_hit_ids)
    for o, ms, hs, ht, hr in ctx["detailed"]:
        detail_snip = (
            (o.detail_text or "")[:1800]
            if o.id == focused_opportunity_id
            else (o.detail_text or "")[:400]
        )
        hit_flag = "DIRECT_HIT=YES | " if o.id in direct_set else ""
        detailed_lines.append(
            f"[#{o.id}] {hit_flag}cat={o.category} match={ms}% heat={hs}°({ht}) status={o.user_status} subfield={o.subfield_label or o.subfield or '综合'} | "
            f"title={o.zh_title or o.title} | orig={o.title[:85]} | inst={o.institution} | "
            f"loc={o.location} | dl={o.deadline or '见官网'} | funding={(o.funding or '')[:110]} | "
            f"elig={(o.eligibility or '')[:140]} | flags={o.red_flags} | heat_why={hr} | "
            f"evidence={(o.evidence_quote or '')[:120]} | note={(o.user_note[:80] if (share and o.user_note) else '')} | "
            f"body={(detail_snip or o.zh_oneliner or o.summary or '')[:460]}"
        )

    index_lines = [
        f"[#{o.id}] {o.zh_title or o.title} | {o.institution} | {o.location} | 截止:{o.deadline or '见官网'} | {(o.funding or '')[:32]} | 匹配:{ms}%"
        for o, ms, _hs, _ht in ctx["rest_index"]
    ]

    cross_lines = [
        f"[#{o.id}] {o.zh_title or o.title} | {o.institution} | {o.location} | 截止:{o.deadline or '见官网'} | {(o.funding or '')[:40]}（当前因地区策略 {profile.get('region_mode')} 未在看板展示）"
        for o, _ms, _sc in ctx["cross_region_matches"]
    ]

    stage_lbl = STAGE_LABELS.get(str(profile.get("user_stage") or "any"), "不限")
    sys_prompt = (
        "你是「机会雷达」的资深申请顾问。请严格依据提供的本地项目库、来源列表与对话上下文回答，先给干练结论，再列出关键项目、申请条件与下一步动作。\n"
        f"- 用户关注方向：{profile.get('focus_topic') or '通用机会'}\n"
        f"- 申请阶段：{stage_lbl} | 地域策略：{profile.get('region_mode')} | 资助要求：{profile.get('target_funding')}\n"
        f"- 个人背景：{profile.get('background_brief') or profile.get('preferences_note') or '未填写'}\n"
        f"- 优先关键词：{', '.join(profile.get('must_keywords') or []) or '无'} | 降低优先级：{', '.join(profile.get('exclude_keywords') or []) or '无'}\n"
        f"- 行为记忆：收藏偏好 {', '.join(memory.get('liked_keywords') or []) or '暂无'}；"
        f"排斥 {', '.join(memory.get('disliked_keywords') or []) or '暂无'}；"
        f"已记住个人条件：{'；'.join(memory.get('assistant_notes') or []) or '无'}\n\n"
        "回答原则：\n"
        "1. 仅引用资料中真实存在的项目、机构、资助与日期，绝不编造；`DIRECT_HIT=YES` 的项目是检索引擎已确认命中的条目，请优先完整盘点，不要遗漏。\n"
        "2. 每个提到的项目名后务必标注 `[#ID]`（例如 `[#116]`），方便用户一键点开详情；未明确写出的资助或截止日直接注明「待官网核实」。\n"
        "3. 支持自然口语提问与多轮追问（如用户说「那德国呢」「第一个怎么申」「帮我写套磁邮件」，请结合前序对话精准承接）。若库内相关条目较少，除分析现有条目外，提醒用户可点下方按钮联网发现该方向新官方来源。\n"
        "4. 在回答末尾单独附带一行口语播报摘要：`[[VOICE: 2至3句自然亲切的中文口语核心结论，不带任何井号编号、符号或网址，90字以内]]`。\n"
        "5. 如果用户在对话中新透露了值得长期记住的个人硬条件或偏好（如雅思分数、GPA、排斥某地区），再在最后单独一行写 `[[MEMORY: ≤24字精炼偏好]]`，否则不要写这一行。"
    )

    chat_msgs: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]

    # Multi-turn continuity with strict privacy isolation:
    # Include recent turns, skipping any turn recorded while share_personal_context=True if share is currently False.
    private_secrets = [
        str(raw_profile.get("background_brief") or "").strip(),
        str(raw_profile.get("preferences_note") or "").strip(),
    ]
    for prev in history[-8:]:
        if not share and prev.get("shared_private", False):
            continue
        r = str(prev.get("role") or "")
        c = str(prev.get("content") or "")
        if not share:
            for sec in private_secrets:
                if sec and len(sec) >= 3 and sec in c:
                    c = ""
        if r in {"user", "assistant"} and c:
            chat_msgs.append({"role": r, "content": c[:900]})

    user_context = (
        "<workspace_snapshot>\n" + "\n".join(snapshot_lines) + "\n</workspace_snapshot>\n\n"
        "<top_opportunities>\n" + "\n".join(detailed_lines) + "\n</top_opportunities>\n"
    )
    if cross_lines:
        user_context += (
            "\n<cross_region_opportunities>\n"
            + "\n".join(cross_lines)
            + "\n</cross_region_opportunities>\n"
        )
    if index_lines:
        user_context += "\n<all_other_opportunities>\n" + "\n".join(index_lines) + "\n</all_other_opportunities>\n"
    if focused_opportunity_id:
        user_context += f"\n（用户当前正在详情页重点聚焦项目 [#{focused_opportunity_id}]）\n"
    user_context += f"\n用户问题：{clean_msg}"

    chat_msgs.append({"role": "user", "content": user_context})

    resp = client.chat(chat_msgs, json_mode=False, temperature=0.25, max_tokens=3072)
    raw_reply = (resp.content or "").strip()

    mem_sug = ""
    dedicated_voice = ""
    if raw_reply.startswith("{") and '"reply"' in raw_reply:
        try:
            from .llm import extract_json_object

            obj = extract_json_object(raw_reply)
            reply = str(obj.get("reply") or raw_reply).strip()
            mem_sug = str(obj.get("memory_suggestion") or "").strip()[:120]
            dedicated_voice = str(obj.get("voice_script") or "").strip()
        except Exception:  # noqa: BLE001
            reply = raw_reply
    else:
        reply = raw_reply
        mem_match = _MEMORY_TAG_RE.search(reply)
        if mem_match:
            mem_sug = mem_match.group(1).strip()[:120]
            reply = _MEMORY_TAG_RE.sub("", reply).strip()
        voice_match = _VOICE_TAG_RE.search(reply)
        if voice_match:
            dedicated_voice = voice_match.group(1).strip()
            reply = _VOICE_TAG_RE.sub("", reply).strip()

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
        for cid in cited_ids[:8]
    ]
    actions = _build_assistant_actions(parsed_q, direct_hit_ids, citations)
    voice_script = strip_markdown_for_speech(dedicated_voice or reply)[:360]

    history.extend(
        [
            {"role": "user", "content": clean_msg, "shared_private": share, "at": now_iso},
            {
                "role": "assistant",
                "content": reply,
                "citations": citations,
                "actions": actions,
                "voice_script": voice_script,
                "memory_suggestion": mem_sug,
                "shared_private": share,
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
        "actions": actions,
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
            "script": "你好，你的机会雷达目前还没有收录有效机会。可以先到来源页面添加推荐来源包，或粘贴任意官网网址开始追踪。",
            "top_ids": [],
        }

    parts = [
        f"你好，这里是你的{profile['radar_name']} 60 秒语音简报。",
        f"当前共有 {ctx['total_visible']} 条有效机会，其中热门关注 {ctx['heat_counts'].get('L3_hot', 0)} 条。",
    ]
    if urgent:
        u0, _, ud = urgent[0]
        parts.append(
            f"先提醒最紧迫的一条：{u0.zh_title or u0.title} 距离截止只剩 {ud} 天，建议优先核对材料。"
        )
    parts.append("按你的偏好，今天最值得优先关注的前三项是：")
    for idx, (o, ms, *_rest) in enumerate(top5[:3], 1):
        parts.append(
            f"第{idx}个，{o.zh_title or o.title}，位于{o.location}，匹配度{ms}分，{(o.zh_oneliner or o.funding or '')[:30]}。"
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
        f"- {o.zh_title or o.title} | 地区:{o.location} | 截止:{o.deadline or '见官网'} | 匹配:{ms}% | 待遇:{(o.funding or '')[:50]} | 亮点:{(o.zh_oneliner or '')[:60]}"
        for o, ms, _hs, _ht, _hr in top5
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
